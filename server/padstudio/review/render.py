from __future__ import annotations

import io
import tempfile
import time
from pathlib import Path
from PySide6.QtGui import QFont
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QAbstractSlider, QPushButton

from padserver import config
from padstudio.ipc import IpcClient
from .checks import (
    active_fast_timers, clipped_children, low_contrast_text,
    overlapping_siblings, rounded_interior_is_opaque, small_hit_areas,
    window_matches_shape,
)
from .fixtures import FixtureIpcClient, ReviewFixture
from .sheets import write_contact_sheet
from .swatches import make_backdrops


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
    if QApplication.instance() is None:
        app = QApplication([])
    else:
        app = QApplication.instance()
    app.setQuitOnLastWindowClosed(False)
    report: dict = {"checks": {}, "scales": scales, "images": []}
    studio_cells: list[tuple[str, Image.Image]] = []
    island_cells: list[tuple[str, Image.Image]] = []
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
        for item in patches:
            item.start()
        try:
            from padstudio.ui.app import IslandWindow, StudioWindow
            for scale in scales:
                if only in {None, "studio"}:
                    original_palette = app.palette()
                    original_stylesheet = app.styleSheet()
                    studio = StudioWindow()
                    for button in studio.findChildren(QPushButton):
                        button.setMinimumHeight(28)
                        button.setAccessibleName(button.text())
                    for slider in studio.findChildren(QAbstractSlider):
                        slider.setMinimumHeight(28)
                    studio.show()
                    app.processEvents()
                    studio.shell.router.reduced_motion = True
                    original_font = app.font()
                    page_ids = studio.shell.router.page_ids
                    for look_id in ("midnight", "paper"):
                        result = studio.theme_manager.apply(look_id)
                        if result.rejected:
                            raise RuntimeError(
                                f"Review look {look_id} was rejected."
                            )
                        for large_text in (False, True):
                            font = QFont(original_font)
                            if large_text:
                                font.setPointSizeF(
                                    max(1.0, original_font.pointSizeF() * 1.25)
                                )
                                app.setFont(font)
                            else:
                                app.setFont(original_font)
                            for page_id in page_ids:
                                started = time.perf_counter()
                                studio.shell.navigate(page_id)
                                studio.repaint()
                                app.processEvents()
                                elapsed_ms = (
                                    time.perf_counter() - started
                                ) * 1000
                                image, qt_image = _rendered_images(studio)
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
                                report["checks"][key] = _check_window(
                                    studio, qt_image, elapsed_ms, 28,
                                    include_shape=False,
                                )
                    app.setFont(original_font)
                    studio.close()
                    app.processEvents()
                    app.setPalette(original_palette)
                    app.setStyleSheet(original_stylesheet)
                if only in {None, "island"}:
                    scenarios = (
                        ("connected_playing", "connected", "playing"),
                        ("waiting_paused", "waiting", "paused"),
                        ("absent_no_media", "absent", "none"),
                    )
                    for scenario, phone_state, media_state in scenarios:
                        fixtures.fixture = ReviewFixture(
                            phone_state=phone_state, media_state=media_state
                        )
                        island = IslandWindow()
                        for button in island.findChildren(QPushButton):
                            button.setMinimumHeight(32)
                            button.setAccessibleName(button.text())
                        for slider in island.findChildren(QAbstractSlider):
                            slider.setMinimumHeight(32)
                        island.show()
                        island._refresh_status()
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
                                island._show_page(1)
                            elif action == "now":
                                island._set_expanded(True)
                                island._show_page(2)
                            island.repaint()
                            app.processEvents()
                            elapsed_ms = (time.perf_counter() - started) * 1000
                            image, qt_image = _rendered_images(island)
                            key = f"island-{scale:g}-{scenario}-{state}"
                            report["checks"][key] = _check_window(
                                island, qt_image, elapsed_ms, 32,
                                include_shape=True,
                            )
                            report["checks"][key]["fixture"] = scenario
                            background_names = (
                                ("white", "black", "checkerboard", "busy", "amber")
                                if state == "collapsed"
                                else ("white", "black")
                            )
                            backdrops = dict(make_backdrops(
                                image.width, image.height
                            ))
                            for background_name in background_names:
                                background = backdrops[background_name].convert("RGBA")
                                composed = Image.alpha_composite(background, image)
                                island_cells.append((
                                    f"{scenario} {state} · {background_name} · "
                                    f"scale {scale:g}",
                                    composed,
                                ))
                        island.close()
                        app.processEvents()
        finally:
            for item in reversed(patches):
                item.stop()
    if studio_cells:
        path = output / "studio.png"
        write_contact_sheet(studio_cells, path)
        report["images"].append(str(path))
    if island_cells:
        path = output / "island.png"
        write_contact_sheet(island_cells, path)
        report["images"].append(str(path))
    return report


def _check_window(
    widget, image, elapsed_ms: float,
    min_hit: int, include_shape: bool,
) -> dict:
    checks = {
        "C1_opaque_interior": (
            rounded_interior_is_opaque(
                image, round(28 * image.devicePixelRatio())
            ) if include_shape else True
        ),
        "C2_window_matches_shape": (
            window_matches_shape(widget, image) if include_shape else True
        ),
        "C4_no_clipping": not clipped_children(widget),
        "C5_no_overlap": not overlapping_siblings(widget),
        "C6_readable_text": not low_contrast_text(widget, image),
        "C7_hit_areas": not small_hit_areas(widget, min_hit),
        "C11_idle_timers": (
            not active_fast_timers(widget) if include_shape else True
        ),
        "C12_build_paint_under_250ms": elapsed_ms < 250.0,
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "build_paint_ms": round(elapsed_ms, 2),
        "size": [widget.width(), widget.height()],
        "clipped": clipped_children(widget),
        "overlaps": overlapping_siblings(widget),
        "small_hit_areas": small_hit_areas(widget, min_hit),
        "low_contrast": low_contrast_text(widget, image),
    }
