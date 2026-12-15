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
from PySide6.QtCore import QBuffer, QIODevice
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
) -> dict:
    total_started = time.perf_counter()
    startup_started = time.perf_counter()
    if QApplication.instance() is None:
        app = QApplication([])
    else:
        app = QApplication.instance()
    app.setQuitOnLastWindowClosed(False)
    report: dict = {
        "checks": {}, "scales": scales, "images": [], "looks": {},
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
                if only in {None, "studio", "looks", "island"}:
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
                    island = IslandWindow()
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
                pairing_initialized = False
                if island is not None:
                    island._show_page(1)
                    island._show_page(0)
                    island._set_expanded(False)
                    pairing_initialized = True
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
                            for page_id in pages:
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
                                    f"· scale {scale:g}"
                                )
                                studio_cells.append((label, image))
                                key = (
                                    f"studio-{scale:g}-{page_id}-{look_id}-"
                                    f"{'large' if large_text else 'normal'}"
                                )
                                started = time.perf_counter()
                                report["checks"][key] = _check_window(
                                    studio, qt_image, elapsed_ms, 28,
                                    include_shape=False, accent=accent,
                                )
                                phase_seconds["checks"] += (
                                    time.perf_counter() - started
                                )

                    if island is not None:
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
                            island._show_page(0)
                            island._set_expanded(False)
                            island._refresh_status()
                            island._refresh_media()
                            island._refresh_widgets()
                            app.processEvents()
                            states = [("collapsed", None)]
                            if scenario == "connected_playing":
                                states.extend((
                                    ("expanded_status", "expanded"),
                                    ("pairing", "pairing"),
                                    ("now_playing", "now"),
                                ))
                            for state, action in states:
                                started = time.perf_counter()
                                if action == "expanded":
                                    island._set_expanded(True)
                                elif action == "pairing":
                                    island._set_expanded(True)
                                    if not pairing_initialized:
                                        island._show_page(1)
                                        pairing_initialized = True
                                    else:
                                        island.pages.setCurrentIndex(1)
                                        island._sync_polling_timers()
                                elif action == "now":
                                    island._set_expanded(True)
                                    island._show_page(2)
                                    island._refresh_media()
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
                                key = f"island-{scale:g}-{scenario}-{state}-{look_id}"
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
        write_contact_sheet(studio_cells, path, max_width=720)
        report["images"].append(str(path))
        phase_seconds["contact_sheets"] += time.perf_counter() - started
    if island_cells:
        started = time.perf_counter()
        path = output / "island.png"
        write_contact_sheet(island_cells, path, max_width=560)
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
    opaque = (
        rounded_interior_is_opaque(
            image, round(28 * image.devicePixelRatio())
        ) if include_shape else True
    )
    shape_matches = window_matches_shape(widget, image) if include_shape else True
    clipped = clipped_children(widget)
    overlaps = overlapping_siblings(widget)
    contrast_failures = low_contrast_text(widget, image)
    small_targets = small_hit_areas(widget, min_hit)
    fast_timers = active_fast_timers(widget) if include_shape else []
    focus = focus_ring_and_tab_order(
        widget,
        accent if accent is not None
        else widget.palette().color(QPalette.ColorRole.Highlight),
    )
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
