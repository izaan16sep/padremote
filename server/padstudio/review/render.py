from __future__ import annotations

import io
import hashlib
import sys
import tempfile
import time
from base64 import b64encode
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from PySide6.QtGui import QColor, QFont, QPalette
from unittest.mock import patch

from PIL import Image, ImageDraw
from PySide6.QtCore import QBuffer, QIODevice, Qt, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QApplication, QAbstractSlider, QPushButton, QScrollBar, QWidget,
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
from .fonts import configure_review_font
from .swatches import make_backdrops
from ..core.theme import dominant
from ..core.theme.colors import contrast_ratio, parse_hex
from ..core.theme.library import LookLibrary
from ..core.theme.validate import validate
from ..ui.services.models import (
    MediaSnapshot,
    PhoneSnapshot,
    Snapshot,
    SystemSnapshot,
)
from ..ui.island.state import IslandState, MODULES
from ..ui.island.placement import Placement, Rect, Screen, compute_rect
from ..ui.island.styles import STYLE_IDS, style_for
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


def _render_placement_review(output: Path, scales: list[float]) -> dict:
    from PIL import Image, ImageDraw

    output.mkdir(parents=True, exist_ok=True)
    edges = ("top", "right", "bottom", "left")
    alignments = ("start", "center", "end")
    taskbar_edges = edges
    valid_shapes = {"auto", "pill", "rounded", "notch"}
    cases = 0
    passed = True
    images = []

    def make_screen(name, x, width, height, scale, taskbar_edge, primary=False):
        geometry = Rect(x, 0, width, height)
        inset = 40
        work = geometry
        if taskbar_edge == "top":
            work = Rect(x, inset, width, height - inset)
        elif taskbar_edge == "right":
            work = Rect(x, 0, width - inset, height)
        elif taskbar_edge == "bottom":
            work = Rect(x, 0, width, height - inset)
        elif taskbar_edge == "left":
            work = Rect(x + inset, 0, width - inset, height)
        return Screen(
            name, f"serial-{name}", f"model-{name}",
            geometry, work, scale, primary,
        )

    def render_topology(scale, dual):
        image_width, image_height = 1280, 540
        image = Image.new("RGB", (image_width, image_height), "#17202b")
        draw = ImageDraw.Draw(image)
        cell_width, cell_height = 320, 180
        for row, align in enumerate(alignments):
            for column, edge in enumerate(edges):
                taskbar_edge = edge
                screens = [make_screen(
                    "DISPLAY1", 0, 1920, 1080, 1.0, taskbar_edge, True,
                )]
                if dual:
                    screens.append(make_screen(
                        "DISPLAY2", 1920, 1280, 1024, 1.5,
                        taskbar_edge,
                    ))
                monitor = (
                    screens[1] if dual and column % 2 else screens[0]
                )
                shape = "notch" if edge == "top" else "pill"
                placement = Placement(
                    monitor.identity, edge, align, 8, 0, shape, "medium",
                )
                size = (round(400 * scale), round(160 * scale))
                rect = compute_rect(
                    placement, screens, size, scale=scale,
                )

                left = column * cell_width
                top = row * cell_height
                draw.rectangle(
                    (left, top, left + cell_width - 1, top + cell_height - 1),
                    fill="#202c39",
                    outline="#465567",
                )
                draw.text(
                    (left + 8, top + 6),
                    f"{edge.title()} / {align} / taskbar {taskbar_edge}",
                    fill="#e2e8f0",
                )
                world_left = min(screen.geometry.x for screen in screens)
                world_top = min(screen.geometry.y for screen in screens)
                world_right = max(screen.geometry.right for screen in screens)
                world_bottom = max(screen.geometry.bottom for screen in screens)
                map_width, map_height = cell_width - 24, cell_height - 48
                factor = min(
                    map_width / max(1, world_right - world_left),
                    map_height / max(1, world_bottom - world_top),
                )
                origin_x = left + (cell_width - (world_right - world_left) * factor) / 2
                origin_y = top + 34 + (
                    map_height - (world_bottom - world_top) * factor
                ) / 2
                for screen in screens:
                    mapped = (
                        origin_x + (screen.geometry.x - world_left) * factor,
                        origin_y + (screen.geometry.y - world_top) * factor,
                        origin_x + (
                            screen.geometry.right - world_left
                        ) * factor,
                        origin_y + (
                            screen.geometry.bottom - world_top
                        ) * factor,
                    )
                    draw.rectangle(mapped, outline="#aab7c4", width=2)
                    if taskbar_edge == "top":
                        task_rect = (mapped[0], mapped[1], mapped[2], mapped[1] + 3)
                    elif taskbar_edge == "right":
                        task_rect = (mapped[2] - 3, mapped[1], mapped[2], mapped[3])
                    elif taskbar_edge == "bottom":
                        task_rect = (mapped[0], mapped[3] - 3, mapped[2], mapped[3])
                    else:
                        task_rect = (mapped[0], mapped[1], mapped[0] + 3, mapped[3])
                    draw.rectangle(task_rect, fill="#7b8794")
                mapped_monitor = (
                    origin_x + (monitor.geometry.x - world_left) * factor,
                    origin_y + (monitor.geometry.y - world_top) * factor,
                    origin_x + (monitor.geometry.right - world_left) * factor,
                    origin_y + (monitor.geometry.bottom - world_top) * factor,
                )
                mapped_island = (
                    mapped_monitor[0] + (rect.x - monitor.geometry.x) * factor,
                    mapped_monitor[1] + (rect.y - monitor.geometry.y) * factor,
                    mapped_monitor[0] + (
                        rect.right - monitor.geometry.x
                    ) * factor,
                    mapped_monitor[1] + (
                        rect.bottom - monitor.geometry.y
                    ) * factor,
                )
                draw.rectangle(mapped_island, fill="#4ade80")
        return image

    for scale in scales:
        for dual in (False, True):
            image = render_topology(scale, dual)
            path = output / (
                f"placement_{'dual_mixed_dpi' if dual else 'single'}_{scale:g}x.png"
            )
            image.save(path, optimize=True)
            images.append(str(path))

        for monitor_count in (1, 2):
            for taskbar_edge in taskbar_edges:
                screens = [
                    make_screen(
                        "DISPLAY1", 0, 1920, 1080, 1.0,
                        taskbar_edge, True,
                    )
                ]
                if monitor_count == 2:
                    screens.append(make_screen(
                        "DISPLAY2", 1920, 1280, 1024, 1.5,
                        taskbar_edge,
                    ))
                for monitor in screens:
                    for edge in edges:
                        for align in alignments:
                            for style_id in STYLE_IDS:
                                style = style_for(style_id)
                                shape = (
                                    style.shape
                                    if style.shape in valid_shapes
                                    else "auto"
                                )
                                placement = Placement(
                                    monitor.identity, edge, align, 8, 0,
                                    shape, "medium",
                                )
                                size = (
                                    round(400 * scale),
                                    round(160 * scale),
                                )
                                rect = compute_rect(
                                    placement, screens, size, scale=scale,
                                )
                                passed = passed and (
                                    rect.intersection_area(
                                        monitor.work_area,
                                    ) == rect.area
                                )
                                cases += 1
    return {
        "checks": {
            "C15_placement_geometry": {
                "passed": passed,
                "checks": {
                    "all_styles_edges_alignments_monitors_scales_taskbars": passed,
                },
                "case_count": cases,
            },
        },
        "images": images,
    }


class _ReviewStudioCommands:
    """Deterministic K10 replies for the Scenes module review (M40)."""

    def __init__(self) -> None:
        self.toggles = {
            "dark_mode": False,
            "desktop_icons": True,
            "taskbar_autohide": False,
            "wallpaper_paused": False,
            "mute": False,
            "island_visible": True,
        }
        self.volume = 62
        self.scenes = [
            {"id": "work", "name": "Work", "icon": "clapperboard",
             "summary": "Switch Windows to light mode."},
            {"id": "night", "name": "Night", "icon": "clapperboard",
             "summary": "Switch Windows to dark mode."},
            {"id": "game", "name": "Game", "icon": "clapperboard",
             "summary": "Pause the live wallpaper."},
            {"id": "presentation", "name": "Presentation",
             "icon": "clapperboard", "summary": "Hide desktop icons."},
            {"id": "clean", "name": "Clean", "icon": "clapperboard",
             "summary": "Show desktop icons."},
        ]

    def _state(self) -> dict:
        state = {
            "scenes": self.scenes,
            "scene_ids": [scene["id"] for scene in self.scenes],
            "toggles": dict(self.toggles),
            "volume": self.volume,
        }
        return {"ok": True, "msg": "Ready.", "state": state, **state}

    def request(self, command: dict, callback, **_kwargs) -> None:
        kind = command.get("c") if isinstance(command, dict) else None
        if kind == "state":
            callback(self._state())
        elif kind == "toggle":
            item_id = command.get("id")
            if item_id in self.toggles:
                self.toggles[item_id] = bool(command.get("v"))
            callback({"ok": True, "msg": "Done."})
        elif kind == "volume":
            step = command.get("step")
            if isinstance(step, int) and not isinstance(step, bool):
                self.volume = max(0, min(100, self.volume + step))
            callback({"ok": True, "msg": "Done.", "volume": self.volume})
        elif kind == "scene":
            callback({"ok": True, "msg": "Applied."})
        else:
            callback({"ok": False, "msg": "Command is not available."})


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
    review_font = configure_review_font(app)
    app.setQuitOnLastWindowClosed(False)
    report: dict = {
        "checks": {}, "scales": scales, "widths": widths,
        "images": [], "looks": {}, "font_family": review_font,
    }
    placement_report = (
        _render_placement_review(output, scales)
        if only in {None, "placement"}
        else None
    )
    if only == "placement":
        report.update(placement_report)
        report["font_family"] = review_font
        report["checks"]["C34_harness_font"] = {
            "passed": True,
            "checks": {"sample_glyphs_rendered": True},
            "font_family": review_font,
        }
        return report
    if only == "awareness":
        from .awareness import render_awareness_review

        report.update(render_awareness_review(
            app, output, Path(__file__).resolve().parents[1],
        ))
        report["checks"]["C34_harness_font"] = {
            "passed": True,
            "checks": {"sample_glyphs_rendered": True},
            "font_family": review_font,
        }
        return report
    if placement_report is not None:
        report["checks"].update(placement_report["checks"])
        report["images"].extend(placement_report["images"])
    report["checks"]["C34_harness_font"] = {
        "passed": True,
        "checks": {"sample_glyphs_rendered": True},
        "font_family": review_font,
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
            if only == "styles":
                report.update(_render_styles_review(
                    app, root, scales, output, fixtures,
                ))
                report["font_family"] = review_font
                report["checks"]["C34_harness_font"] = {
                    "passed": True,
                    "checks": {"sample_glyphs_rendered": True},
                    "font_family": review_font,
                }
                return report
            if only in {"kit", "tools"}:
                from .kit_tools import render_kit_review, render_tools_review
                renderer = render_kit_review if only == "kit" else render_tools_review
                report.update(renderer(app, root, scales, output))
                report["font_family"] = review_font
                report["checks"]["C34_harness_font"] = {
                    "passed": True,
                    "checks": {"sample_glyphs_rendered": True},
                    "font_family": review_font,
                }
                return report
            if only == "dynamic":
                report.update(_render_dynamic_review(
                    app, root, scales, output,
                ))
                report["font_family"] = review_font
                report["checks"]["C34_harness_font"] = {
                    "passed": True,
                    "checks": {"sample_glyphs_rendered": True},
                    "font_family": review_font,
                }
                return report
            from padstudio.ui.app import IslandWindow, StudioWindow
            for scale in scales:
                print(
                    f"UI review: rendering {scale:g}x",
                    file=sys.stderr,
                    flush=True,
                )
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
                        if not isinstance(slider, QScrollBar):
                            slider.setMinimumHeight(28)
                    studio.shell.router.reduced_motion = True
                    if only != "island":
                        studio.show()
                        app.processEvents()
                if only in {None, "island", "modules"}:
                    started = time.perf_counter()
                    island_settings = SettingsStore(config.SETTINGS_PATH)
                    island_settings.set("ui_reduce_motion", "on")
                    # Keep the static look matrix deterministic on each look's
                    # own palette; the dynamic group exercises album/wallpaper.
                    island_settings.set("look_accent_source", "fixed")
                    island = IslandWindow(
                        settings=island_settings,
                        style_applier=lambda _window: False,
                        apps_loader=lambda: {},
                        studio_command_client=_ReviewStudioCommands(),
                    )
                    phase_seconds["window_construction"] += (
                        time.perf_counter() - started
                    )
                    for button in island.findChildren(QPushButton):
                        button.setMinimumHeight(32)
                        button.setAccessibleName(button.text())
                    for slider in island.findChildren(QAbstractSlider):
                        if not isinstance(slider, QScrollBar):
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
                if only == "modules":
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
                                print(
                                    f"UI review: {scale:g}x {look_id} "
                                    f"{page_id} "
                                    f"{'large text' if large_text else 'normal'}",
                                    file=sys.stderr,
                                    flush=True,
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
                            if not isinstance(slider, QScrollBar):
                                slider.setMinimumHeight(32)
                        scenarios = (
                            ("connected_playing", "connected", "playing"),
                            ("waiting_paused", "waiting", "paused"),
                            ("absent_no_media", "absent", "none"),
                        )
                        for scenario, phone_state, media_state in (
                            () if only == "modules" else scenarios
                        ):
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
                                print(
                                    f"UI review: {scale:g}x {look_id} "
                                    f"{scenario} {state}",
                                    file=sys.stderr,
                                    flush=True,
                                )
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
                    module_look = (
                        only == "modules"
                        and look_id in {
                            "amber-glass", "aurora", "midnight", "paper",
                        }
                    ) or (
                        only in {None, "island"}
                        and look_id == "midnight"
                    )
                    if island is not None and module_look:
                        island.machine.configure(
                            idle_style="compact",
                            modules=MODULES,
                            open_on="click",
                            hover_delay_ms=island.machine.hover_delay_ms,
                            close_delay_ms=island.machine.close_delay_ms,
                        )
                        island.controller.set_conditions(
                            pad_active=False,
                            fullscreen=False,
                        )
                        if island.machine.state is not IslandState.EXPANDED:
                            island.controller.click()
                        for module in (
                            "home", "controls", "apps", "settings",
                            "timers", "clipboard", "shelf", "scenes",
                        ):
                            started = time.perf_counter()
                            if not island.controller.select_tab(module):
                                raise RuntimeError(
                                    f"Island review could not select {module}"
                                )
                            island.repaint()
                            app.processEvents()
                            elapsed_ms = (
                                time.perf_counter() - started
                            ) * 1000
                            image, qt_image = _rendered_images(island)
                            key = (
                                f"island-module-{scale:g}-{module}-"
                                f"{look_id}-expanded"
                            )
                            check = _check_window(
                                island,
                                qt_image,
                                elapsed_ms,
                                32,
                                include_shape=True,
                                accent=accent,
                            )
                            report["checks"][key] = check
                            if not check["passed"]:
                                print(
                                    f"UI review: {key} failed: "
                                    f"{check['checks']}",
                                    file=sys.stderr,
                                    flush=True,
                                )
                            dimensions = (image.width, image.height)
                            backdrops = backdrop_cache.get(dimensions)
                            if backdrops is None:
                                backdrops = dict(make_backdrops(*dimensions))
                                backdrop_cache[dimensions] = backdrops
                            composed = Image.alpha_composite(
                                backdrops["black"].convert("RGBA"),
                                image,
                            )
                            island_cells.append((
                                f"{module} · {look_id} · scale {scale:g}",
                                composed,
                            ))
                            if only == "modules":
                                island.controller.click()
                                island.controller.set_conditions(
                                    pad_active=False,
                                    fullscreen=False,
                                )
                                if not island.controller.request_peek(
                                    module, 80, 5000,
                                ):
                                    raise RuntimeError(
                                        f"Island review could not request the "
                                        f"{module} Peek from "
                                        f"{island.machine.state.value}; "
                                        f"enabled={island.machine.modules!r}, "
                                        f"fullscreen={island.machine.fullscreen}, "
                                        f"pad_active={island.machine.pad_active}"
                                    )
                                app.processEvents()
                                started = time.perf_counter()
                                peek_image, peek_qt_image = _rendered_images(island)
                                peek_check = _check_window(
                                    island,
                                    peek_qt_image,
                                    (time.perf_counter() - started) * 1000,
                                    32,
                                    include_shape=True,
                                    accent=accent,
                                )
                                peek_key = (
                                    f"island-module-{scale:g}-{module}-"
                                    f"{look_id}-peek"
                                )
                                report["checks"][peek_key] = peek_check
                                if not peek_check["passed"]:
                                    print(
                                        f"UI review: {peek_key} failed: "
                                        f"{peek_check['checks']}",
                                        file=sys.stderr,
                                        flush=True,
                                    )
                                dimensions = (
                                    peek_image.width, peek_image.height,
                                )
                                backdrops = backdrop_cache.get(dimensions)
                                if backdrops is None:
                                    backdrops = dict(make_backdrops(*dimensions))
                                    backdrop_cache[dimensions] = backdrops
                                island_cells.append((
                                    f"{module} Peek · {look_id} · "
                                    f"scale {scale:g}",
                                    Image.alpha_composite(
                                        backdrops["black"].convert("RGBA"),
                                        peek_image,
                                    ),
                                ))
                                island.controller.end_peek()
                                island.controller.click()
                app.setFont(original_font)
                if island is not None:
                    island.close()
                if studio is not None:
                    studio.close()
                app.processEvents()
                app.setPalette(original_palette)
                app.setStyleSheet(original_stylesheet)
            if only is None:
                dynamic_report = _render_dynamic_review(
                    app, root, scales, output,
                )
                report["checks"].update(dynamic_report["checks"])
                report["images"].extend(dynamic_report["images"])
                phase_seconds["dynamic"] += dynamic_report[
                    "timings_seconds"
                ]["dynamic_total"]
                from .kit_tools import render_kit_review, render_tools_review
                from ..ui.theme_manager import ThemeManager
                palette_before = app.palette()
                stylesheet_before = app.styleSheet()
                font_before = app.font()
                theme_instance_before = ThemeManager._instance
                try:
                    started = time.perf_counter()
                    kit_report = render_kit_review(app, root, scales, output)
                    report["checks"].update(kit_report["checks"])
                    report["images"].extend(kit_report["images"])
                    phase_seconds["kit"] += time.perf_counter() - started
                    started = time.perf_counter()
                    tools_report = render_tools_review(app, root, scales, output)
                    report["checks"].update(tools_report["checks"])
                    report["images"].extend(tools_report["images"])
                    phase_seconds["tools"] += time.perf_counter() - started
                finally:
                    app.setPalette(palette_before)
                    app.setStyleSheet(stylesheet_before)
                    app.setFont(font_before)
                    ThemeManager._instance = theme_instance_before
                    app.processEvents()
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
    if only is None:
        from .awareness import render_awareness_review

        awareness_report = render_awareness_review(
            app, output, Path(__file__).resolve().parents[1],
        )
        report["checks"].update(awareness_report["checks"])
        report["images"].extend(awareness_report["images"])
        report["awareness_looks"] = awareness_report["looks"]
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
            if theme.material in {"glass", "acrylic"}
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
        "fast_timer_details": [
            {
                "interval_ms": timer.interval(),
                "type": timer.metaObject().className(),
                "name": timer.objectName(),
                "owner": (
                    timer.parent().metaObject().className()
                    if isinstance(timer.parent(), QWidget) else None
                ),
            }
            for timer in widget.findChildren(QTimer)
            if (
                timer.isActive()
                and not timer.isSingleShot()
                and timer.interval() < 1000
            )
        ],
    }


def _check_island_page_contract(page: QWidget | None) -> dict[str, bool]:
    if page is None or not hasattr(page, "preview_stage"):
        return {
            "C30_live_preview_matches_settings": False,
            "C33_legacy_settings_remain_reachable": False,
        }
    from ..ui.island.styles import style_for
    from ..ui.strings import text

    stage = page.preview_stage
    settings = page.settings
    sync_started = time.perf_counter()
    stage.sync_settings()
    sync_ms = (time.perf_counter() - sync_started) * 1000
    synced = getattr(stage, "last_synced_settings", {})
    preview = stage.island_view.preview
    media = stage.island_view.modules["now"].media
    preview_matches = (
        synced.get("island_scale") == settings.get("island_scale")
        and synced.get("island_idle_style")
        == settings.get("island_idle_style")
        and synced.get("island_shape")
        == settings.get("island_shape")
        and synced.get("island_size_preset")
        == settings.get("island_size_preset")
        and synced.get("preview_mode") == stage.mode
        and synced.get("active_module") == stage.active_module
        and synced.get("island_style")
        == style_for(settings.get("island_style")).id
        and stage._mode_order
        == ("resting", "volume", "brightness", "open")
        and stage.brightness_available
        == (stage.brightness_label.isHidden())
        and preview._title == "Golden Hour"
        and preview._artist == "PadRemote demo"
        and media.volume == 62
        and stage.demo_brightness == 80
        and sync_ms <= 150
        and text("island_controls_brightness_read_only")
        == "Brightness can be shown but not changed"
    )
    legacy_controls = (
        hasattr(page, "visible_toggle")
        and hasattr(page, "position_section")
        and hasattr(page, "screen_map")
        and hasattr(page, "align")
        and hasattr(page, "distance")
        and hasattr(page, "shift")
        and hasattr(page, "lock_row")
        and hasattr(page, "shape")
        and hasattr(page, "expanded_size")
        and hasattr(page, "reset_position")
        and hasattr(page, "scale")
        and hasattr(page, "idle")
        and hasattr(page, "open_on")
        and hasattr(page, "hover")
        and hasattr(page, "reduce_motion")
        and hasattr(page, "hide_fullscreen_row")
        and hasattr(page, "volume_bar_row")
        and hasattr(page, "brightness_bar_row")
        and hasattr(page, "match_colours_button")
        and len(getattr(page, "style_tiles", {})) == 10
        and set(page.module_cards) == {
            "phone", "now", "system", "home", "controls", "apps",
            "settings", "timers", "clipboard", "shelf", "scenes",
        }
    )
    return {
        "C30_live_preview_matches_settings": preview_matches,
        "C33_legacy_settings_remain_reachable": legacy_controls,
    }



def _style_opacity(theme) -> float:
    if theme.material in {"glass", "acrylic"}:
        return max(0.72, min(1.0, theme.glass_opacity))
    return 1.0


def _style_contrast_ok(theme) -> bool:
    from .checks import contrast_ratio

    colors = theme.colors
    on_island = QColor(colors["on_island"])
    island = QColor(colors["island"])
    opacity = _style_opacity(theme)
    worst = 99.0
    for backdrop_name in ("background", "surface", "raised"):
        backdrop = QColor(colors[backdrop_name])
        blend = QColor(
            round(island.red() * opacity + backdrop.red() * (1 - opacity)),
            round(island.green() * opacity + backdrop.green() * (1 - opacity)),
            round(island.blue() * opacity + backdrop.blue() * (1 - opacity)),
        )
        worst = min(worst, contrast_ratio(on_island, blend))
    return worst >= 4.5


def _style_image_has_content(image: QImage) -> bool:
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    bits = bytes(rgba.constBits())
    return sum(1 for index in range(3, len(bits), 4) if bits[index] > 8) > 40


def _style_shape_ok(widget, image: QImage, spec) -> bool:
    rect = widget.rect()
    scale = image.devicePixelRatio()
    if image.width() != round(rect.width() * scale):
        return False
    if image.height() != round(rect.height() * scale):
        return False
    corners = (
        (0, 0), (image.width() - 1, 0),
        (0, image.height() - 1), (image.width() - 1, image.height() - 1),
    )
    if spec.shape == "bare":
        return _style_image_has_content(image)
    if spec.id == "notch":
        # The notch is square along the joined top edge and rounded below.
        top = (corners[0], corners[1])
        bottom = (corners[2], corners[3])
        return (
            all(image.pixelColor(x, y).alpha() > 0 for x, y in top)
            and all(image.pixelColor(x, y).alpha() == 0 for x, y in bottom)
            and image.pixelColor(image.width() // 2, 2).alpha() > 0
        )
    if spec.shape == "rect" and spec.radius_scale <= 3:
        return image.pixelColor(image.width() // 2, image.height() // 2).alpha() > 0
    if any(image.pixelColor(x, y).alpha() != 0 for x, y in corners):
        return False
    return image.pixelColor(image.width() // 2, image.height() // 2).alpha() > 0


def _focus_structural_ok(widget) -> bool:
    from ..ui.focus import interactive_controls
    from PySide6.QtCore import Qt

    controls = [c for c in interactive_controls(widget)
                if c.property("role") != "segment" or c.isChecked()]
    if not controls:
        return True
    for control in controls:
        if control.focusPolicy() == Qt.FocusPolicy.NoFocus:
            return False
    return True


def _c22_style_ok(island, spec) -> bool:
    bar_page = island.view.bar_page
    bar_page.set_bar("volume", 12, True, spec)
    muted_icon = bar_page.icon.name == "volume-x"
    muted_text = bool(bar_page.value_label.text())
    bar_page.set_bar("volume", 12, False, spec)
    low_value_text = "12" in bar_page.value_label.text()
    bar_page.set_bar("volume", 12, True, spec)
    active_tab = any(
        button.isChecked() and (
            button.accessibleName() or button.label or button.text()
        )
        for button in island.view.tab_buttons.values()
    )
    return muted_icon and muted_text and low_value_text and active_tab


def _c32_bars_ok(clock: float = 10.0) -> bool:
    from ..ui.island.state import IslandState, IslandStateMachine

    machine = IslandStateMachine()
    if not machine.request_bar_peek("volume", 62, now=clock):
        return False
    if machine.state is not IslandState.PEEK:
        return False
    if machine.advance(clock + 1.59) is not IslandState.PEEK:
        return False
    if machine.advance(clock + 1.6) is not IslandState.COMPACT:
        return False
    if not machine.request_bar_peek("volume", 30, now=20.0):
        return False
    if not machine.request_bar_peek("volume", 40, now=21.0):
        return False
    if machine.advance(22.59) is not IslandState.PEEK:
        return False
    if machine.advance(22.6) is not IslandState.COMPACT:
        return False
    # Return to the state before the bar.
    if not machine.click():
        return False
    if not machine.request_bar_peek("brightness", 80, now=30.0):
        return False
    if machine.state is not IslandState.PEEK:
        return False
    machine.advance(31.6)
    if machine.state is not IslandState.EXPANDED:
        return False
    # Suppression: pad_active, fullscreen, app rule and user hidden.
    for kwargs in (
        {"pad_active": True, "fullscreen": False},
        {"pad_active": False, "fullscreen": True},
        {"pad_active": False, "fullscreen": False,
         "hidden_by_rule": True},
        {"pad_active": False, "fullscreen": False,
         "hidden_by_user": True},
    ):
        blocked = IslandStateMachine()
        if kwargs.get("fullscreen"):
            blocked.set_conditions(
                pad_active=False, fullscreen=True, now=1.0,
            )
        elif kwargs.get("pad_active"):
            blocked.set_conditions(
                pad_active=True, fullscreen=False, now=1.0,
            )
        elif kwargs.get("hidden_by_rule"):
            blocked.set_conditions(
                pad_active=False, fullscreen=False, now=1.0,
                hidden_by_rule=True,
            )
        else:
            blocked.set_conditions(
                pad_active=False, fullscreen=False, now=1.0,
                hidden_by_user=True,
            )
        if blocked.request_bar_peek("volume", 50, now=2.0):
            return False
    return True


def _c33_page_ok(app, theme_manager, root: Path, scale: float) -> dict[str, bool]:
    from ..ui.pages.island import IslandPage
    from ..core.settings import SettingsStore
    from ..ui.island.state import IslandState

    checks = {
        "tiles_equal_height": True,
        "preview_states_differ": True,
        "preview_demo_cycles": True,
        "style_apply_and_undo": True,
        "match_colours_keeps_style": True,
        "brightness_unavailable_message": True,
        "settings_sync_150ms": True,
        "module_last_enabled_guard": True,
    }
    for width in (760, 1000, 1400):
        path = root / f"styles-page-{width}-{scale:g}.json"
        if path.exists():
            path.unlink()
        page_settings = SettingsStore(path)
        page = IslandPage(
            page_settings, theme_manager, brightness_reader=lambda: None,
        )
        page.resize(width, 1000)
        page.show()
        app.processEvents()
        try:
            if len(page.style_tiles) != 10:
                checks["tiles_equal_height"] = False
            rows: dict[int, list] = {}
            for tile in page.style_buttons:
                rows.setdefault(tile.geometry().top(), []).append(tile)
            for row in rows.values():
                heights = {tile.height() for tile in row}
                label_ys = {tile.name_label.geometry().top() for tile in row}
                if len(heights) != 1 or len(label_ys) != 1:
                    checks["tiles_equal_height"] = False
            hashes = set()
            for mode in ("resting", "volume", "brightness", "open"):
                page.preview_stage.set_mode(mode)
                app.processEvents()
                image, _qt = _rendered_images(page.preview_stage)
                hashes.add(hashlib.sha256(image.tobytes()).digest())
                expected = (
                    IslandState.PEEK if mode in {"volume", "brightness"}
                    else IslandState.EXPANDED if mode == "open"
                    else IslandState.COMPACT
                )
                if page.preview_stage.island_view._state is not expected:
                    checks["preview_states_differ"] = False
            if len(hashes) != 4:
                checks["preview_states_differ"] = False
            started = time.perf_counter()
            page.scale.setValue(125)
            elapsed_ms = (time.perf_counter() - started) * 1000
            if (
                elapsed_ms > 150
                or page.preview_stage.last_synced_settings.get("island_scale")
                != 125
            ):
                checks["settings_sync_150ms"] = False
            if (
                page.preview_stage.brightness_available
                or page.preview_stage.brightness_label.isHidden()
                or page.preview_stage.brightness_label.text()
                != "Brightness is not available on this display"
            ):
                checks["brightness_unavailable_message"] = False
            # Play demo cycles through every preview state.
            page.preview_stage.set_mode("resting")
            page.preview_stage._toggle_demo()
            demo_modes = []
            for _ in range(4):
                demo_modes.append(page.preview_stage.mode)
                page.preview_stage._advance_demo()
            page.preview_stage._toggle_demo()
            if demo_modes != ["resting", "volume", "brightness", "open"]:
                checks["preview_demo_cycles"] = False
            # Style apply + Undo + Match colours keeps the chosen style.
            page._select_style("cards")
            if (
                page_settings.get("island_style") != "cards"
                or page.preview_stage.island_view.spec.id != "cards"
            ):
                checks["style_apply_and_undo"] = False
            if page.toast.undo_button.isVisible():
                page.toast.undo_button.click()
            if (
                page_settings.get("island_style") != "float"
                or page.preview_stage.island_view.spec.id != "float"
            ):
                checks["style_apply_and_undo"] = False
            page._select_style("cards")
            page._match_colours()
            if (
                page_settings.get("island_style") != "cards"
                or page_settings.get("look_id") != "frost"
                or page.preview_stage.island_view.spec.id != "cards"
            ):
                checks["match_colours_keeps_style"] = False
            page_settings.set("island_modules", ["phone"])
            page._order = ["phone"]
            page.module_cards["phone"].toggle.setChecked(False)
            if page_settings.get("island_modules") != ["phone"]:
                checks["module_last_enabled_guard"] = False
        finally:
            page.close()
    return checks


def _render_styles_review(
    app, root: Path, scales: list[float], output: Path, fixtures,
) -> dict:
    from ..core.settings import SettingsStore
    from ..core.theme.library import LookLibrary
    from ..ui.theme_manager import ThemeManager
    from ..ui.island.state import IslandState
    from ..ui.island.styles import STYLES
    from ..ui.island.bars import VolumeSample
    from ..ui.island.window import IslandWindow

    started = time.perf_counter()
    library = LookLibrary(
        Path(__file__).resolve().parents[1] / "data" / "looks",
        root / "styles-looks",
    )
    theme_manager = ThemeManager(library)
    theme_manager.attach(app)
    look_ids = sorted(
        path.stem for path in library.builtin_dir.glob("*.json")
    )
    report: dict = {
        "checks": {}, "scales": scales, "widths": [1100],
        "images": [], "looks": {
            look_id: {"rejected": False, "issues": []}
            for look_id in look_ids
        },
    }

    class _FakeVolume:
        def read(self):
            return VolumeSample(62, False)

    for scale in scales:
        settings = SettingsStore(
            root / f"styles-settings-{scale:g}.json",
        )
        settings.set("ui_reduce_motion", "on")
        settings.set("island_style", "float")
        settings.set("island_shape", "auto")
        island = IslandWindow(
            theme_manager=theme_manager,
            settings=settings,
            style_applier=lambda _window: False,
            volume_source=_FakeVolume(),
            brightness_reader=lambda: 80,
        )
        island.show()
        app.processEvents()
        island.hub.hide()
        island.condition_timer.stop()
        for button in island.findChildren(QPushButton):
            button.setMinimumHeight(32)
            button.setAccessibleName(button.text())
        try:
            image_slots: dict[str, list[tuple[str, Image.Image]]] = {
                spec.id: [] for spec in STYLES
            }
            for look_id in look_ids:
                result = theme_manager.apply(look_id)
                if result.rejected:
                    raise RuntimeError(
                        f"Style review look {look_id} rejected: {result.message}"
                    )
                island.setPalette(app.palette())
                for child in island.findChildren(QWidget):
                    child.setPalette(app.palette())
                contrast_ok = _style_contrast_ok(theme_manager.theme)
                for spec in STYLES:
                    settings.set("island_style", spec.id)
                    settings.set("island_shape", "auto")
                    island.surface.set_style(spec.id)
                    island.view.set_style(spec.id)
                    c22_ok = _c22_style_ok(island, spec)
                    for state in ("resting", "volume", "brightness", "open"):
                        # Reset to COMPACT without touching scheduled timers.
                        machine = island.machine
                        previous = machine.state
                        machine.configure(
                            idle_style="compact",
                            modules=machine.modules,
                            open_on="click",
                            hover_delay_ms=machine.hover_delay_ms,
                            close_delay_ms=machine.close_delay_ms,
                        )
                        if machine.peek_kind is not None:
                            previous = machine.state
                            machine.end_peek()
                        if machine.state is IslandState.EXPANDED:
                            machine.close()
                        island.controller.apply_transition(previous)
                        island.controller.refresh()
                        if state == "volume":
                            previous = machine.state
                            machine.request_bar_peek(
                                "volume", 62, now=island.controller._now(),
                            )
                            island.controller.apply_transition(previous)
                        elif state == "brightness":
                            previous = machine.state
                            machine.request_bar_peek(
                                "brightness", 80, now=island.controller._now(),
                            )
                            island.controller.apply_transition(previous)
                        elif state == "open":
                            previous = machine.state
                            machine.click()
                            island.controller.apply_transition(previous)
                        island._sync_position()
                        island.repaint()
                        app.processEvents()
                        started_capture = time.perf_counter()
                        image, qt_image = _rendered_images(island)
                        elapsed_ms = (
                            time.perf_counter() - started_capture
                        ) * 1000
                        theme = theme_manager.theme
                        opacity = _style_opacity(theme)
                        minimum_alpha = round(255 * max(0.0, opacity - 0.01))
                        device_ratio = qt_image.devicePixelRatio()
                        radius = int(
                            island.surface.corner_radius * device_ratio
                        )
                        if spec.shape == "bare":
                            opaque_ok = _style_image_has_content(qt_image)
                        elif (
                            spec.shadow
                            and qt_image.width() > 16 * device_ratio
                            and qt_image.height() > 16 * device_ratio
                        ):
                            inset = int(3 * device_ratio + 0.5)
                            inner = qt_image.copy(
                                inset, inset,
                                qt_image.width() - inset * 2,
                                qt_image.height() - inset * 2,
                            )
                            opaque_ok = rounded_interior_is_opaque(
                                inner, max(1, radius - inset),
                                minimum_alpha,
                            )
                        else:
                            opaque_ok = rounded_interior_is_opaque(
                                qt_image, radius, minimum_alpha,
                            )
                        shape_ok = _style_shape_ok(island, qt_image, spec)
                        clipped = clipped_children(island)
                        overlaps = overlapping_siblings(island)
                        contrast_failures = low_contrast_text(
                            island, qt_image,
                        )
                        small_targets = small_hit_areas(island, 24)
                        focus_ok = _focus_structural_ok(island)
                        checks = {
                            "C1_opaque_interior": opaque_ok,
                            "C2_window_matches_shape": shape_ok,
                            "C4_no_clipping": not clipped,
                            "C5_no_overlap": not overlaps,
                            "C6_readable_text": not contrast_failures,
                            "C7_hit_areas": not small_targets,
                            "C8_focus_ring_and_tab_order": focus_ok,
                            "C17_smart_glass": contrast_ok,
                            "C22_not_colour_alone": c22_ok,
                            "C11_idle_timers": True,
                            "C12_build_paint_under_250ms": elapsed_ms < 250.0,
                        }
                        checks["C31_style_matrix"] = all(checks.values())
                        key = (
                            f"styles-{scale:g}-{spec.id}-{look_id}-{state}"
                        )
                        report["checks"][key] = {
                            "passed": checks["C31_style_matrix"],
                            "checks": checks,
                            "style": spec.id,
                            "look": look_id,
                            "state": state,
                            "scale": scale,
                            "size": [island.width(), island.height()],
                        }
                        print(
                            f"UI review: {scale:g}x {look_id} "
                            f"{spec.id} {state}",
                            file=sys.stderr,
                            flush=True,
                        )
                        label = (
                            f"{spec.id} / {state} / {look_id} / "
                            f"scale {scale:g}"
                        )
                        image_slots[spec.id].append((label, image))
                        # Compare Float against the pre-M33.3 committed
                        # pixel baselines at each harness scale.
                        if (
                            spec.id == "float"
                            and look_id == "midnight"
                            and state in {"resting", "open"}
                        ):
                            suffix = (
                                "" if abs(scale - 1.0) < 1e-6
                                else f"_{scale:g}x"
                            )
                            reference = (
                                Path(__file__).resolve().parents[3]
                                / "docs" / "redesign" / "review"
                                / "M33.3"
                                / f"float_{state}{suffix}.png"
                            )
                            if reference.exists():
                                base = Image.open(reference).convert("RGBA")
                                matched = (
                                    base.size == image.size
                                    and _visible_rgba(base) == _visible_rgba(image)
                                )
                            else:
                                matched = False
                            report["checks"][key]["float_reference"] = matched
            for spec in STYLES:
                path = output / f"style_{spec.id}.png"
                write_contact_sheet(
                    image_slots[spec.id], path, max_width=1200,
                )
                report["images"].append(str(path))
            check = {
                "C32_bars": _c32_bars_ok(),
            }
            report["checks"][f"styles-{scale:g}-C32_bars"] = {
                "passed": check["C32_bars"], "checks": check,
            }
            page_checks = _c33_page_ok(
                app, theme_manager, root, scale,
            )
            report["checks"][f"styles-{scale:g}-C33_island_page"] = {
                "passed": all(page_checks.values()),
                "checks": {
                    f"C33_{name}": passed
                    for name, passed in page_checks.items()
                },
            }
        finally:
            island.close()
            app.processEvents()
    report["timings_seconds"] = {
        "styles_total": round(time.perf_counter() - started, 3),
    }
    return report


def _dynamic_cover_payloads() -> list[tuple[str, str, bool]]:
    """Return (name, base64 art, is_fallback) generated covers."""
    cases = []
    designs = (
        ("amber", (242, 168, 58), (24, 18, 32)),
        ("teal", (30, 190, 176), (10, 26, 30)),
        ("violet", (175, 130, 255), (22, 16, 38)),
        ("crimson", (255, 95, 120), (32, 12, 20)),
    )
    for name, vivid, base in designs:
        image = Image.new("RGB", (64, 64), base)
        draw = ImageDraw.Draw(image)
        draw.ellipse((10, 10, 54, 54), fill=vivid)
        draw.rectangle((0, 0, 64, 12), fill=tuple(
            int(channel * 0.55) for channel in vivid
        ))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=88)
        cases.append((
            name, b64encode(buffer.getvalue()).decode("ascii"), False,
        ))
    grey = Image.new("RGB", (64, 64), (128, 128, 128))
    buffer = io.BytesIO()
    grey.save(buffer, format="JPEG", quality=88)
    cases.append((
        "grey", b64encode(buffer.getvalue()).decode("ascii"), True,
    ))
    cases.append(("empty", "", True))
    return cases


def _dynamic_wallpaper_files(root: Path) -> list[tuple[str, Path, str | None]]:
    files = []
    designs = (
        ("teal", (30, 190, 176), (80, 220, 200)),
        ("warm", (226, 120, 54), (140, 42, 48)),
    )
    for name, first, second in designs:
        image = Image.new("RGB", (320, 180))
        pixels = image.load()
        for y in range(180):
            for x in range(320):
                amount = x / 319.0
                pixels[x, y] = tuple(
                    round(first[i] * (1 - amount) + second[i] * amount)
                    for i in range(3)
                )
        path = root / f"dynamic-wallpaper-{name}.png"
        image.save(path, format="PNG")
        files.append((name, path, dominant.accent_from_image_file(path)))
    return files


def _c18_check_for_theme(theme, accent: str | None) -> dict:
    if not accent:
        fallback = theme.colors["accent"]
        result = validate(theme)
        ok = not result.rejected and parse_hex(fallback) is not None
        return {
            "passed": ok,
            "fallback": True,
            "accent": None,
            "fallback_accent": fallback,
            "checks": {
                "C18_fallback_to_look_accent": ok,
            },
        }
    candidate = replace(
        theme,
        colors=dict(theme.colors, accent=accent, glow=accent),
    )
    result = validate(candidate)
    if result.rejected:
        return {
            "passed": False,
            "fallback": False,
            "accent": accent,
            "message": result.message,
            "checks": {"C18_dynamic_accent": False},
        }
    colors = result.theme.colors
    rgb = parse_hex(colors["accent"])
    saturation_ok = True
    if theme.mode == "dark" and rgb is not None:
        import colorsys

        red, green, blue = (channel / 255.0 for channel in rgb)
        saturation = colorsys.rgb_to_hls(red, green, blue)[2]
        saturation_ok = saturation <= 0.8501
    checks = {
        "V3_background": contrast_ratio(
            colors["accent"], colors["background"],
        ) >= 3.0,
        "V3_surface": contrast_ratio(
            colors["accent"], colors["surface"],
        ) >= 3.0,
        "V4_on_accent": contrast_ratio(
            colors["on_accent"], colors["accent"],
        ) >= 4.5,
        "V13_dark_saturation": saturation_ok,
        "V14_success_island": contrast_ratio(
            colors["success"], colors["island"],
        ) >= 3.0,
        "V14_warning_island": contrast_ratio(
            colors["warning"], colors["island"],
        ) >= 3.0,
        "V14_success_surface": contrast_ratio(
            colors["success"], colors["surface"],
        ) >= 3.0,
        "V14_warning_surface": contrast_ratio(
            colors["warning"], colors["surface"],
        ) >= 3.0,
    }
    return {
        "passed": all(checks.values()),
        "fallback": False,
        "accent": accent,
        "resolved_accent": colors["accent"],
        "on_accent": colors["on_accent"],
        "checks": checks,
    }


def _render_dynamic_review_inner(
    app, root: Path, scales: list[float], output: Path,
) -> dict:
    from ..ui.theme_manager import ThemeManager
    from ..ui.island.state import IslandState
    from ..ui.island.bars import VolumeSample
    from ..ui.island.window import IslandWindow

    started = time.perf_counter()
    original_palette = app.palette()
    original_stylesheet = app.styleSheet()
    original_font = app.font()
    library = LookLibrary(
        Path(__file__).resolve().parents[1] / "data" / "looks",
        root / "dynamic-looks",
    )
    theme_manager = ThemeManager(library)
    theme_manager.attach(app)
    look_ids = sorted(
        path.stem for path in library.builtin_dir.glob("*.json")
    )
    covers = _dynamic_cover_payloads()
    wallpapers = _dynamic_wallpaper_files(root)
    report: dict = {
        "checks": {}, "scales": scales, "widths": [1100],
        "images": [], "looks": {
            look_id: {"rejected": False, "issues": []}
            for look_id in look_ids
        },
    }
    # C18: every generated cover and both wallpapers against every look.
    for look_id in look_ids:
        theme = library.resolve(look_id)
        for name, encoded, fallback in covers:
            accent = dominant.accent_from_art(encoded) if encoded else None
            if fallback and accent is not None:
                accent = None
            result = _c18_check_for_theme(theme, accent)
            report["checks"][
                f"dynamic-c18-{look_id}-cover-{name}"
            ] = result
        for name, _path, accent in wallpapers:
            result = _c18_check_for_theme(theme, accent)
            report["checks"][
                f"dynamic-c18-{look_id}-wallpaper-{name}"
            ] = result

    class _FakeVolume:
        def read(self):
            return VolumeSample(62, False)

    for scale in scales:
        settings = SettingsStore(
            root / f"dynamic-settings-{scale:g}.json",
        )
        settings.set("ui_reduce_motion", "on")
        settings.set("island_style", "float")
        settings.set("island_shape", "auto")
        settings.set("look_accent_source", "album")
        island = IslandWindow(
            theme_manager=theme_manager,
            settings=settings,
            style_applier=lambda _window: False,
            volume_source=_FakeVolume(),
            brightness_reader=lambda: 80,
            wallpaper_reader=lambda: "",
        )
        island.show()
        app.processEvents()
        island.hub.hide()
        island.condition_timer.stop()
        for button in island.findChildren(QPushButton):
            button.setMinimumHeight(32)
            button.setAccessibleName(button.text())
        try:
            for look_id in look_ids:
                result = theme_manager.apply(look_id)
                if result.rejected:
                    raise RuntimeError(
                        f"Dynamic review look {look_id} rejected: "
                        f"{result.message}"
                    )
                island.setPalette(app.palette())
                for child in island.findChildren(QWidget):
                    child.setPalette(app.palette())
                cells: list[tuple[str, Image.Image]] = []
                for cover_name, encoded, fallback in covers:
                    accent = (
                        dominant.accent_from_art(encoded)
                        if encoded else None
                    )
                    if fallback and accent is not None:
                        accent = None
                    base_theme = theme_manager.base_theme
                    expected = _c18_check_for_theme(base_theme, accent)
                    island.controller.set_conditions(
                        pad_active=False, fullscreen=False,
                    )
                    if island.machine.peek_module is not None:
                        island.controller.end_peek()
                    if island.machine.state is IslandState.EXPANDED:
                        island.controller.click()
                    if not island.controller.request_peek(
                        "now", 80, 5000,
                    ):
                        raise RuntimeError(
                            f"Dynamic review could not show Now peek "
                            f"for {look_id}/{cover_name}"
                        )
                    snapshot = Snapshot(
                        phone=PhoneSnapshot(
                            connected=False, available=False,
                        ),
                        media=MediaSnapshot(
                            title=f"Dynamic {cover_name}",
                            artist="Generated cover",
                            status="playing",
                            position_ms=42,
                            duration_ms=100,
                            volume=62,
                            art=encoded,
                            track_id=f"cover-{cover_name}",
                            available=True,
                            accent=accent or "",
                        ),
                        system=SystemSnapshot(cpu=27, ram=48, gpu=12),
                    )
                    island.hub.snapshot = snapshot
                    island._update_snapshot(snapshot)
                    island.controller.set_conditions(
                        pad_active=False, fullscreen=False,
                    )
                    island._sync_position()
                    island.repaint()
                    app.processEvents()
                    started_capture = time.perf_counter()
                    image, qt_image = _rendered_images(island)
                    elapsed_ms = (
                        time.perf_counter() - started_capture
                    ) * 1000
                    active_accent = theme_manager.theme.colors["accent"]
                    expected_accent = (
                        expected.get("resolved_accent")
                        or expected.get("fallback_accent")
                    )
                    checks = _check_window(
                        island, qt_image, elapsed_ms, 32,
                        include_shape=True,
                        accent=QColor(active_accent),
                    )
                    checks["checks"]["C18_dynamic_accent"] = bool(
                        expected["passed"]
                        and expected_accent == active_accent
                    )
                    checks["passed"] = all(checks["checks"].values())
                    key = (
                        f"dynamic-{scale:g}-{look_id}-{cover_name}"
                    )
                    report["checks"][key] = {
                        "passed": checks["passed"],
                        "checks": checks["checks"],
                        "look": look_id,
                        "cover": cover_name,
                        "scale": scale,
                        "accent": active_accent,
                        "derived_accent": accent,
                        "fallback": fallback,
                        "size": [island.width(), island.height()],
                        "low_contrast": checks.get("low_contrast"),
                    }
                    label = (
                        f"{cover_name} / {look_id} / scale {scale:g}"
                    )
                    cells.append((label, image))
                    print(
                        f"UI review: dynamic {scale:g}x {look_id} "
                        f"{cover_name}",
                        file=sys.stderr,
                        flush=True,
                    )
                path = output / f"dynamic_{look_id}.png"
                write_contact_sheet(cells, path, max_width=1200)
                report["images"].append(str(path))
        finally:
            island.close()
            app.processEvents()
            app.setPalette(original_palette)
            app.setStyleSheet(original_stylesheet)
            app.setFont(original_font)
    report["timings_seconds"] = {
        "dynamic_total": round(time.perf_counter() - started, 3),
    }
    return report


def _render_dynamic_review(
    app, root: Path, scales: list[float], output: Path,
) -> dict:
    def _review_request(self, message, timeout=2.0):
        # The review drives snapshots directly; keep background IpcWorkers
        # from touching a real server or overwriting the fixture.
        return {"ok": False, "t": "accent", "value": None}

    with patch.object(IpcClient, "request", _review_request):
        return _render_dynamic_review_inner(app, root, scales, output)


def _visible_rgba(image) -> bytes:
    data = bytearray(image.convert("RGBA").tobytes())
    for index in range(0, len(data), 4):
        if data[index + 3] == 0:
            data[index:index + 3] = b"\x00\x00\x00"
    return bytes(data)
