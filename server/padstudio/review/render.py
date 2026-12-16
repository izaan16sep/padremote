from __future__ import annotations

import io
import hashlib
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from PySide6.QtGui import QColor, QFont, QPalette
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QApplication, QAbstractSlider, QPushButton, QWidget,
)

from padserver import config
from padstudio.ipc import IpcClient
from .checks import (
    active_fast_timers, clipped_children, focus_ring_and_tab_order,
    low_contrast_text, overlapping_siblings, rounded_interior_is_opaque,
    small_hit_areas, window_matches_shape,
)
from .fixtures import FixtureIpcClient, ReviewFixture
from .sheets import write_contact_sheet
from .swatches import make_backdrops
from ..core.theme.library import LookLibrary
from ..ui.services.models import (
    MediaSnapshot,
    PhoneSnapshot,
    Snapshot,
    SystemSnapshot,
)
from ..ui.island.state import IslandState
from ..core.settings import SettingsStore


def _rendered_images(widget) -> tuple[Image.Image, QImage]:
    data = QBuffer()
    data.open(QIODevice.OpenModeFlag.WriteOnly)
    image = widget.grab().toImage()
    if not image.save(data, "PNG"):
        raise RuntimeError("Qt could not render a review image")
    data.close()
    buffer = io.BytesIO(bytes(data.data()))
    return Image.open(buffer).convert("RGBA"), image


def render_review(
    output: Path, scales: list[float], only: str | None = None,
    widths: list[int] | None = None,
) -> dict:
    widths = widths or [1100]
    total_started = time.perf_counter()
    startup_started = time.perf_counter()
    if QApplication.instance() is None:
        app = QApplication([])
    else:
        app = QApplication.instance()
    app.setQuitOnLastWindowClosed(False)
    report: dict = {
        "checks": {}, "scales": scales, "widths": widths,
        "images": [], "looks": {},
    }
    phase_seconds: defaultdict[str, float] = defaultdict(float)
    phase_seconds["startup"] = time.perf_counter() - startup_started
    studio_cells: list[tuple[str, Image.Image]] = []
    island_cells: list[tuple[str, Image.Image]] = []
    island_image_slots: dict[tuple[str, bytes], int] = {}
    fixtures = FixtureIpcClient()
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        patches = (
            patch.object(config, "SETTINGS_PATH", root / "settings.json"),
            patch.object(
                config, "NATIVE_SETTINGS_JOURNAL_PATH",
                root / "settings_journal.json",
            ),
            patch.object(config, "STUDIO_TOKEN_PATH", root / "studio.token"),
            patch.object(config, "ISLAND_NOTES_PATH", root / "island" / "notes.json"),
            patch.object(config, "ISLAND_SHELF_PATH", root / "island" / "shelf.json"),
            patch.object(config, "APPS_PATH", root / "apps.json"),
            patch.object(
                IpcClient, "request",
                lambda _client, message, timeout=2.0: fixtures.request(
                    message, timeout
                ),
            ),
        )
        started = time.perf_counter()
        for item in patches:
            item.start()
        phase_seconds["fixture_setup"] += time.perf_counter() - started
        try:
            from padstudio.ui.app import IslandWindow, StudioWindow
            for scale in scales:
                original_palette = app.palette()
                original_stylesheet = app.styleSheet()
                original_font = app.font()
                studio = None
                island = None
                if only in {
                    None, "studio", "looks", "island", "island_page",
                }:
                    started = time.perf_counter()
                    studio = StudioWindow()
                    phase_seconds["window_construction"] += (
                        time.perf_counter() - started
                    )
                if studio is not None:
                    for button in studio.findChildren(QPushButton):
                        button.setMinimumHeight(28)
                        button.setAccessibleName(button.text())
                    for slider in studio.findChildren(QAbstractSlider):
                        slider.setMinimumHeight(28)
                    studio.shell.router.reduced_motion = True
                    if only != "island":
                        studio.show()
                        app.processEvents()
                if only in {None, "island"}:
                    started = time.perf_counter()
                    island_settings = SettingsStore(config.SETTINGS_PATH)
                    island_settings.set("ui_reduce_motion", "on")
                    island = IslandWindow(
                        settings=island_settings,
                        style_applier=lambda _window: False,
                    )
                    phase_seconds["window_construction"] += (
                        time.perf_counter() - started
                    )
                    for button in island.findChildren(QPushButton):
                        button.setMinimumHeight(32)
                        button.setAccessibleName(button.text())
                    for slider in island.findChildren(QAbstractSlider):
                        slider.setMinimumHeight(32)
                    island.show()
                    app.processEvents()
                    island.hub.hide()
                    island.condition_timer.stop()
                backdrop_cache: dict[tuple[int, int], dict] = {}

                library = (
                    studio.theme_manager.library if studio is not None
                    else LookLibrary(
                        Path(__file__).resolve().parents[1] / "data" / "looks",
                        root / "looks",
                    )
                )
                look_ids = sorted(
                    path.stem for path in library.builtin_dir.glob("*.json")
                )
                report["looks"] = {
                    look_id: {"rejected": False, "issues": []}
                    for look_id in look_ids
                }
                studio_page_ids = (
                    ("looks",) if only == "looks"
                    else studio.shell.router.page_ids if studio is not None
                    else ()
                )
                if only == "island_page":
                    studio_page_ids = ("island",)
                    look_ids = [
                        look_id for look_id in (
                            "amber-glass", "aurora", "midnight", "paper",
                        )
                        if (library.builtin_dir / f"{look_id}.json").exists()
                    ]
                    report["looks"] = {
                        look_id: {"rejected": False, "issues": []}
                        for look_id in look_ids
                    }
                for look_id in look_ids:
                    if studio is not None:
                        started = time.perf_counter()
                        result = studio.theme_manager.apply(look_id)
                        phase_seconds["theme_apply"] += (
                            time.perf_counter() - started
                        )
                        report["looks"][look_id] = {
                            "rejected": result.rejected,
                            "issues": [
                                {
                                    "role": issue.role,
                                    "rule": issue.rule,
                                    "before": issue.before,
                                    "after": issue.after,
                                }
                                for issue in result.issues
                            ],
                        }
                        if result.rejected:
                            raise RuntimeError(
                                f"Review look {look_id} was rejected: "
                                f"{result.message}"
                            )
                        accent = QColor(
                            studio.theme_manager.theme.colors["accent"]
                        )
                    else:
                        started = time.perf_counter()
                        theme = library.resolve(look_id)
                        phase_seconds["theme_validation"] += (
                            time.perf_counter() - started
                        )
                        report["looks"][look_id] = {
                            "rejected": False,
                            "issues": [],
                            "resolved_name": theme.name,
                        }
                        accent = QColor(theme.colors["accent"])

                    if studio is not None:
                        text_sizes = (False, True) if scale == 1.0 else (False,)
                        for large_text in text_sizes:
                            font = QFont(original_font)
                            if large_text:
                                font.setPointSizeF(
                                    max(1.0, original_font.pointSizeF() * 1.25)
                                )
                                app.setFont(font)
                            else:
                                app.setFont(original_font)
                            if only == "island":
                                pages = ()
                            elif only == "looks":
                                pages = ("looks",)
                            elif only == "island_page":
                                pages = ("island",)
                            elif only == "studio":
                                pages = (
                                    studio_page_ids
                                    if look_id in {"midnight", "paper"}
                                    else ("looks",)
                                )
                            else:
                                pages = (
                                    tuple(
                                        page_id for page_id in studio_page_ids
                                        if page_id != "looks"
                                    )
                                    if look_id in {"midnight", "paper"}
                                    else ("looks",)
                                )
                            page_cases = [
                                (page_id, width)
                                for width in widths
                                for page_id in pages
                            ]
                            for page_id, width in page_cases:
                                studio.setMinimumWidth(width)
                                studio.resize(width, max(600, studio.height()))
                                app.processEvents()
                                started = time.perf_counter()
                                studio.shell.navigate(page_id)
                                studio.repaint()
                                app.processEvents()
                                elapsed_ms = (
                                    time.perf_counter() - started
                                ) * 1000
                                phase_seconds["build_paint"] += elapsed_ms / 1000
                                started = time.perf_counter()
                                image, qt_image = _rendered_images(studio)
                                phase_seconds["image_capture"] += (
                                    time.perf_counter() - started
                                )
                                label = (
                                    f"{page_id} · {look_id} · "
                                    f"{'large text' if large_text else 'normal'} "
                                    f"· scale {scale:g} · {width}px"
                                )
                                studio_cells.append((label, image))
                                key = (
                                    f"studio-{scale:g}-{page_id}-{look_id}-"
                                    f"{'large' if large_text else 'normal'}"
                                    f"{f'-w{width}' if len(widths) > 1 or width != 1100 else ''}"
                                )
                                started = time.perf_counter()
                                check = _check_window(
                                    studio, qt_image, elapsed_ms, 28,
                                    include_shape=False, accent=accent,
                                )
                                if page_id == "island":
                                    check["checks"].update(
                                        _check_island_page_contract(
                                            studio.shell.router.page("island"),
                                        )
                                    )
                                    check["passed"] = all(
                                        check["checks"].values()
                                    )
                                report["checks"][key] = check
                                phase_seconds["checks"] += (
                                    time.perf_counter() - started
                                )

                    if island is not None:
                        island.theme_manager.apply(look_id)
                        island.setPalette(app.palette())
                        for child in island.findChildren(QWidget):
                            child.setPalette(app.palette())
                        for button in island.findChildren(QPushButton):
                            button.setMinimumHeight(32)
                            button.setAccessibleName(button.text())
                        for slider in island.findChildren(QAbstractSlider):
                            slider.setMinimumHeight(32)
                        scenarios = (
                            ("connected_playing", "connected", "playing"),
                            ("waiting_paused", "waiting", "paused"),
                            ("absent_no_media", "absent", "none"),
                        )
                        for scenario, phone_state, media_state in scenarios:
                            fixtures.fixture = ReviewFixture(
                                phone_state=phone_state,
                                media_state=media_state,
                            )
                            status = fixtures.request({"t": "status"})
                            now = fixtures.request({"t": "now"})
                            widgets = fixtures.request({"t": "widgets"})
                            island._update_snapshot(Snapshot(
                                phone=PhoneSnapshot(
                                    connected=status["phone_connected"],
                                    pairing=status["pairing_active"],
                                    available=True,
                                ),
                                media=MediaSnapshot(
                                    title=now["title"],
                                    artist=now["artist"],
                                    status=now["status"],
                                    position_ms=now["pos"],
                                    duration_ms=now["dur"],
                                    volume=now["vol"],
                                    art=now["art"],
                                    track_id=now["track_id"],
                                    available=True,
                                ),
                                system=SystemSnapshot(
                                    cpu=widgets["cpu"],
                                    ram=widgets["ram"],
                                    gpu=widgets["gpu"],
                                    battery=widgets["battery"],
                                    network=widgets["network"],
                                ),
                                pairing_open=status["pairing_active"],
                            ))
                            if island.machine.state is IslandState.EXPANDED:
                                island.controller.click()
                            if island.machine.peek_module is not None:
                                island.controller.end_peek()
                            if island.machine.state is not IslandState.COMPACT:
                                island.machine.close()
                            island.machine.configure(
                                idle_style="compact",
                                modules=island.machine.modules,
                                open_on="click",
                                hover_delay_ms=island.machine.hover_delay_ms,
                                close_delay_ms=island.machine.close_delay_ms,
                            )
                            island.controller.refresh()
                            app.processEvents()
                            states = [("collapsed", "compact", None)]
                            states.extend((
                                ("minimal", "minimal", None),
                                ("phone_peek", "peek", "phone"),
                                ("now_peek", "peek", "now"),
                                ("expanded_phone", "expanded", "phone"),
                                ("expanded_now", "expanded", "now"),
                                ("expanded_system", "expanded", "system"),
                            ))
                            for state, target_state, module in states:
                                started = time.perf_counter()
                                island.controller.set_conditions(
                                    pad_active=False,
                                    fullscreen=False,
                                )
                                if target_state in {"compact", "minimal"}:
                                    if island.machine.peek_module is not None:
                                        island.controller.end_peek()
                                    island.machine.configure(
                                        idle_style=target_state,
                                        modules=island.machine.modules,
                                        open_on="click",
                                        hover_delay_ms=island.machine.hover_delay_ms,
                                        close_delay_ms=island.machine.close_delay_ms,
                                    )
                                    island.controller.refresh()
                                elif target_state == "peek":
                                    accepted = island.controller.request_peek(
                                        module, 80, 5000,
                                    )
                                    if not accepted:
                                        raise RuntimeError(
                                            f"Island review fixture could not "
                                            f"request the {module} Peek"
                                        )
                                else:
                                    if island.machine.state is not IslandState.EXPANDED:
                                        island.controller.click()
                                    island.controller.select_tab(module)
                                if (
                                    target_state == "compact"
                                    and island.machine.state is not IslandState.COMPACT
                                ):
                                    island.machine.close()
                                    island.controller.refresh()
                                if island.machine.state.value != target_state:
                                    raise RuntimeError(
                                        f"Island review requested {target_state} "
                                        f"but reached {island.machine.state.value}"
                                    )
                                island._sync_position()
                                island.repaint()
                                app.processEvents()
                                elapsed_ms = (
                                    time.perf_counter() - started
                                ) * 1000
                                phase_seconds["build_paint"] += elapsed_ms / 1000
                                started = time.perf_counter()
                                image, qt_image = _rendered_images(island)
                                phase_seconds["image_capture"] += (
                                    time.perf_counter() - started
                                )
                                key =                                 f"island-{scale:g}-{scenario}-{state}-{look_id}"
                                report["checks"][key] = _check_window(
                                    island, qt_image, elapsed_ms, 32,
                                    include_shape=True, accent=accent,
                                )
                                report["checks"][key]["fixture"] = scenario
                                started = time.perf_counter()
                                background_names = (
                                    ("white", "black", "checkerboard", "busy", "amber")
                                    if state == "collapsed"
                                    else ("white", "black")
                                )
                                dimensions = (image.width, image.height)
                                backdrops = backdrop_cache.get(dimensions)
                                if backdrops is None:
                                    backdrops = dict(make_backdrops(*dimensions))
                                    backdrop_cache[dimensions] = backdrops
                                image_backgrounds = (
                                    background_names
                                    if look_id == "midnight"
                                    else background_names[:1]
                                )
                                for background_name in image_backgrounds:
                                    background = backdrops[
                                        background_name
                                    ].convert("RGBA")
                                    composed = Image.alpha_composite(
                                        background, image
                                    )
                                    image_hash = hashlib.sha256(
                                        composed.tobytes()
                                    ).digest()
                                    slot = (
                                        f"{scale:g}:{scenario}:{state}:"
                                        f"{background_name}",
                                        image_hash,
                                    )
                                    label = (
                                        f"{scenario} {state} · {look_id} · "
                                        f"{background_name} · scale {scale:g}"
                                    )
                                    if slot in island_image_slots:
                                        index = island_image_slots[slot]
                                        previous, saved_image = island_cells[index]
                                        island_cells[index] = (
                                            f"{previous}, {look_id}",
                                            saved_image,
                                        )
                                    else:
                                        island_image_slots[slot] = len(island_cells)
                                        island_cells.append((label, composed))
                                phase_seconds["backdrop_composition"] += (
                                    time.perf_counter() - started
                                )
                app.setFont(original_font)
                if island is not None:
                    island.close()
                if studio is not None:
                    studio.close()
                app.processEvents()
                app.setPalette(original_palette)
                app.setStyleSheet(original_stylesheet)
        finally:
            for item in reversed(patches):
                item.stop()
    if studio_cells:
        started = time.perf_counter()
        path = output / "studio.png"
        write_contact_sheet(studio_cells, path, max_width=640)
        report["images"].append(str(path))
        phase_seconds["contact_sheets"] += time.perf_counter() - started
    if island_cells:
        started = time.perf_counter()
        path = output / "island.png"
        write_contact_sheet(island_cells, path, max_width=480)
        report["images"].append(str(path))
        phase_seconds["contact_sheets"] += time.perf_counter() - started
    phase_seconds["total"] = time.perf_counter() - total_started
    report["timings_seconds"] = {
        phase: round(seconds, 3) for phase, seconds in phase_seconds.items()
    }
    return report


def _check_window(
    widget, image, elapsed_ms: float,
    min_hit: int, include_shape: bool, accent: QColor | None = None,
) -> dict:
    surface = getattr(widget, "surface", None)
    if include_shape and surface is not None:
        radius = int(surface.corner_radius * image.devicePixelRatio())
        theme = widget.theme_manager.theme
        opacity = (
            max(0.72, min(1.0, theme.glass_opacity))
            if theme.material == "glass"
            else 1.0
        )
        minimum_alpha = round(255 * max(0.0, opacity - 0.01))
    else:
        radius = round(28 * image.devicePixelRatio())
        minimum_alpha = 255
    opaque = (
        rounded_interior_is_opaque(
            image, radius, minimum_alpha,
        ) if include_shape else True
    )
    shape_matches = window_matches_shape(widget, image) if include_shape else True
    clipped = clipped_children(widget)
    overlaps = overlapping_siblings(widget)
    contrast_failures = low_contrast_text(widget, image)
    small_targets = small_hit_areas(widget, min_hit)
    fast_timers = active_fast_timers(widget) if include_shape else []
    focus_accept_flag = Qt.WindowType.WindowDoesNotAcceptFocus
    override_focus = (
        include_shape
        and bool(widget.windowFlags() & focus_accept_flag)
    )
    if override_focus:
        widget.setWindowFlag(focus_accept_flag, False)
        widget.show()
        QApplication.processEvents()
    try:
        focus = focus_ring_and_tab_order(
            widget,
            accent if accent is not None
            else widget.palette().color(QPalette.ColorRole.Highlight),
        )
    finally:
        if override_focus:
            widget.setWindowFlag(focus_accept_flag, True)
            widget.show()
            QApplication.processEvents()
    checks = {
        "C1_opaque_interior": opaque,
        "C2_window_matches_shape": shape_matches,
        "C4_no_clipping": not clipped,
        "C5_no_overlap": not overlaps,
        "C6_readable_text": not contrast_failures,
        "C7_hit_areas": not small_targets,
        "C8_focus_ring_and_tab_order": focus["passed"],
        "C11_idle_timers": not fast_timers,
        "C12_build_paint_under_250ms": elapsed_ms < 250.0,
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "build_paint_ms": round(elapsed_ms, 2),
        "size": [widget.width(), widget.height()],
        "clipped": clipped,
        "overlaps": overlaps,
        "small_hit_areas": small_targets,
        "focus_ring_and_tab_order": focus,
        "low_contrast": contrast_failures,
        "fast_timers_ms": fast_timers,
    }


def _check_island_page_contract(page: QWidget | None) -> dict[str, bool]:
    if page is None or not hasattr(page, "preview_stage"):
        return {
            "C30_live_preview_matches_settings": False,
            "C33_legacy_settings_remain_reachable": False,
        }
    stage = page.preview_stage
    settings = page.settings
    synced = getattr(stage, "last_synced_settings", {})
    preview = stage.island_view.preview
    media = stage.island_view.modules["now"].media
    preview_matches = (
        synced.get("island_scale") == settings.get("island_scale")
        and synced.get("island_horizontal_offset_dp")
        == settings.get("island_horizontal_offset_dp")
        and synced.get("island_idle_style")
        == settings.get("island_idle_style")
        and synced.get("preview_mode") == stage.mode
        and synced.get("active_module") == stage.active_module
        and preview._title == "Golden Hour"
        and preview._artist == "PadRemote demo"
        and media.volume == 62
        and stage.demo_brightness == 80
    )
    legacy_controls = (
        hasattr(page, "visible_toggle")
        and hasattr(page, "position_label")
        and hasattr(page, "horizontal")
        and hasattr(page, "scale")
        and hasattr(page, "idle")
        and hasattr(page, "open_on")
        and hasattr(page, "hover")
        and hasattr(page, "reduce_motion")
        and hasattr(page, "hide_fullscreen_row")
        and set(page.module_cards) == {"phone", "now", "system"}
    )
    return {
        "C30_live_preview_matches_settings": preview_matches,
        "C33_legacy_settings_remain_reachable": legacy_controls,
    }
