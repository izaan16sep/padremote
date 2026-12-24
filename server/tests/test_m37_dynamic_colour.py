import base64
import io
import os
import random
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw

try:
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication
except ImportError:  # pragma: no cover - optional dependency
    QObject = None
    Signal = None
    QColor = None
    QApplication = None

from padstudio.core.settings import DEFAULTS, SettingsStore, migrate_settings
from padstudio.core.theme import dominant
from padstudio.core.theme.colors import contrast_ratio, parse_hex
from padstudio.core.theme.generate import generate_from_accent
from padstudio.core.theme.library import LookLibrary
from padstudio.core.theme.validate import validate
from padstudio.ui.services.models import (
    MediaSnapshot, PhoneSnapshot, Snapshot, SystemSnapshot,
)


def _png_bytes(
    color: tuple[int, int, int], size: tuple[int, int] = (48, 48),
) -> bytes:
    image = Image.new("RGB", size, color)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _png_base64(
    color: tuple[int, int, int], size: tuple[int, int] = (48, 48),
) -> str:
    return base64.b64encode(_png_bytes(color, size)).decode("ascii")


def _looks_root() -> Path:
    return Path(__file__).resolve().parents[1] / "padstudio" / "data" / "looks"


class DominantColourTests(unittest.TestCase):
    def test_solid_image_returns_its_colour(self):
        red, green, blue = 200, 60, 40
        expected = "#c83c28"
        image = Image.new("RGB", (40, 40), (red, green, blue))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        data = buffer.getvalue()

        self.assertEqual(dominant.accent_from_image_bytes(data), expected)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "solid.png"
            path.write_bytes(data)
            self.assertEqual(
                dominant.accent_from_image_file(path), expected,
            )
        self.assertEqual(
            dominant.accent_from_art(base64.b64encode(data).decode("ascii")),
            expected,
        )
        self.assertEqual(
            dominant.dominant_color([(red, green, blue)] * 4), expected,
        )

    def test_two_colours_rank_by_weight_and_return_alternates(self):
        vivid = [(220, 40, 40)] * 70 + [(40, 80, 220)] * 30
        colours = dominant.dominant_colors(vivid)
        self.assertEqual(colours[0], "#dc2828")
        self.assertIn("#2850dc", colours)
        self.assertEqual(
            colours, dominant.dominant_colors(list(reversed(vivid))),
        )
        self.assertEqual(len(colours), 2)
        self.assertEqual(
            dominant.dominant_colors(vivid, limit=1), ["#dc2828"],
        )
        self.assertEqual(dominant.dominant_colors(vivid, limit=0), [])

        # Equal bins are broken deterministically by the bin key.
        tied = [(220, 40, 40)] * 10 + [(40, 80, 220)] * 10
        first = dominant.dominant_colors(tied)
        self.assertEqual(first, dominant.dominant_colors(tied))
        self.assertEqual(len(first), 2)

    def test_grey_black_white_and_muted_images_have_no_accent(self):
        for color in (
            (128, 128, 128), (0, 0, 0), (255, 255, 255),
            (16, 16, 16), (245, 245, 245), (120, 110, 100),
        ):
            with self.subTest(color=color):
                encoded = _png_base64(color)
                self.assertIsNone(dominant.accent_from_art(encoded))
                self.assertIsNone(dominant.accent_from_image_bytes(
                    _png_bytes(color),
                ))
                self.assertIsNone(dominant.dominant_color([color] * 10))

    def test_noise_image_is_deterministic(self):
        rng = random.Random(424242)
        image = Image.new("RGB", (48, 48))
        image.putdata([
            (
                rng.randrange(25, 240),
                rng.randrange(25, 240),
                rng.randrange(25, 240),
            )
            for _ in range(48 * 48)
        ])
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        data = buffer.getvalue()
        first = dominant.accent_from_image_bytes(data)
        self.assertIsNotNone(first)
        self.assertIsNotNone(parse_hex(first))
        self.assertEqual(first, dominant.accent_from_image_bytes(data))
        self.assertEqual(
            first,
            dominant.accent_from_art(base64.b64encode(data).decode("ascii")),
        )

    def test_malformed_and_oversized_inputs_return_none(self):
        self.assertIsNone(dominant.accent_from_art(""))
        self.assertIsNone(dominant.accent_from_art("not-base64"))
        self.assertIsNone(dominant.accent_from_art("A" * (
            ((dominant.MAX_ACCENT_IMAGE_BYTES + 2) // 3) * 4 + 4
        )))
        self.assertIsNone(dominant.accent_from_image_bytes(b"not-an-image"))
        self.assertIsNone(dominant.accent_from_image_bytes(
            b"x" * (dominant.MAX_ACCENT_IMAGE_BYTES + 1),
        ))
        self.assertIsNone(dominant.accent_from_image_file("/no/such/file.png"))
        self.assertEqual(
            dominant.dominant_colors([(999, 0, 0), (0, 0), "bad"]), [],
        )


class DynamicAccentSettingsTests(unittest.TestCase):
    def test_look_accent_source_default_migration_and_validation(self):
        self.assertIsNone(DEFAULTS["look_accent_source"])
        self.assertIsNone(migrate_settings({})["look_accent_source"])
        for value in (None, "fixed", "album", "wallpaper"):
            migrated = migrate_settings({"look_accent_source": value})
            self.assertEqual(migrated["look_accent_source"], value)
        for bad in ("bogus", "", 3, True):
            migrated = migrate_settings({"look_accent_source": bad})
            self.assertIsNone(migrated["look_accent_source"])


class DynamicAccentValidationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.library = LookLibrary(_looks_root(), root / "custom")
        self.look_ids = sorted(
            path.stem for path in _looks_root().glob("*.json")
        )
        rng = random.Random(3700)
        self.accents = []
        for _ in range(100):
            base = tuple(rng.randrange(15, 70) for _ in range(3))
            vivid = tuple(rng.randrange(40, 240) for _ in range(3))
            low = min(vivid)
            vivid = tuple(
                value if value == low else min(255, value + 70)
                for value in vivid
            )
            image = Image.new("RGB", (64, 64), base)
            draw = ImageDraw.Draw(image)
            draw.ellipse((
                8 + rng.randrange(12),
                8 + rng.randrange(12),
                48 + rng.randrange(12),
                48 + rng.randrange(12),
            ), fill=vivid)
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=88)
            accent = dominant.accent_from_image_bytes(buffer.getvalue())
            if accent is not None:
                self.accents.append(accent)
        self.assertEqual(len(self.accents), 100)

    def tearDown(self):
        self.temporary.cleanup()

    def test_validation_of_100_generated_accents_on_every_look(self):
        self.assertEqual(len(self.look_ids), 8)
        for look_id in self.look_ids:
            look = self.library.resolve(look_id)
            accepted = 0
            rejected = 0
            for accent in self.accents:
                with self.subTest(look=look_id, accent=accent):
                    candidate = replace(
                        look,
                        colors=dict(
                            look.colors, accent=accent, glow=accent,
                        ),
                    )
                    result = validate(candidate)
                    if result.rejected:
                        rejected += 1
                        continue
                    accepted += 1
                    colors = result.theme.colors
                    self.assertGreaterEqual(
                        contrast_ratio(
                            colors["accent"], colors["background"],
                        ),
                        3.0,
                    )
                    self.assertGreaterEqual(
                        contrast_ratio(colors["accent"], colors["surface"]),
                        3.0,
                    )
                    self.assertGreaterEqual(
                        contrast_ratio(colors["on_accent"], colors["accent"]),
                        4.5,
                    )
                    if look.mode == "dark":
                        import colorsys

                        red, green, blue = (
                            channel / 255.0
                            for channel in parse_hex(colors["accent"])
                        )
                        saturation = colorsys.rgb_to_hls(
                            red, green, blue,
                        )[2]
                        # V13 clamps saturation in floating point before the
                        # 8-bit hex round-trip, which may add ~0.005.
                        self.assertLessEqual(saturation, 0.86)
                    for role in ("success", "warning"):
                        self.assertGreaterEqual(
                            contrast_ratio(colors[role], colors["surface"]),
                            3.0,
                        )
                        self.assertGreaterEqual(
                            contrast_ratio(colors[role], colors["island"]),
                            3.0,
                        )
            self.assertGreater(accepted, 0)
            self.assertEqual(accepted + rejected, 100)


if QApplication is not None:
    class _FakeHubWorker(QObject):
        result = Signal(object)

        def __init__(self, jobs=()):
            super().__init__()
            self.jobs = set(jobs)
            self.requests = []

        def has_job(self, kind: str) -> bool:
            return kind in self.jobs

        def request(self, message: dict) -> None:
            self.requests.append(message)


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class ThemeManagerDynamicAccentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.library = LookLibrary(_looks_root(), root / "custom")
        self.previous_palette = self.app.palette()
        self.previous_stylesheet = self.app.styleSheet()
        from padstudio.ui.theme_manager import ThemeManager

        self.manager = ThemeManager(self.library)
        self.manager.attach(self.app)

    def tearDown(self):
        self.manager.set_reduced_motion(False)
        self.manager._cancel_dynamic()
        self.app.setPalette(self.previous_palette)
        self.app.setStyleSheet(self.previous_stylesheet)
        self.temporary.cleanup()

    def test_fades_over_400ms_and_applies_instantly_with_reduced_motion(self):
        from padstudio.ui.theme_manager import DYNAMIC_FADE_MS

        base = self.manager.theme
        base_accent = base.colors["accent"]
        self.manager.set_reduced_motion(True)
        changed = []
        self.manager.theme_changed.connect(changed.append)
        result = self.manager.apply_dynamic_accent("#3366cc")
        self.assertFalse(result.rejected)
        self.assertNotEqual(result.theme.colors["accent"], base_accent)
        self.assertEqual(
            self.manager.theme.colors["accent"],
            result.theme.colors["accent"],
        )
        self.assertEqual(
            self.manager.theme.colors["glow"],
            self.manager.theme.colors["accent"],
        )
        self.assertIsNone(self.manager._fade_animation)
        self.assertTrue(changed)
        self.assertFalse(self.manager.can_undo)
        self.assertIn(
            self.manager.theme.colors["accent"], self.app.styleSheet(),
        )

        # A valid accent on a light look still fades normally.
        self.manager.set_reduced_motion(False)
        self.assertFalse(self.manager.apply("paper").rejected)
        first = self.manager.theme.colors["accent"]
        fade_result = self.manager.apply_dynamic_accent("#3366cc")
        self.assertFalse(fade_result.rejected)
        self.assertIsNotNone(self.manager._fade_animation)
        self.assertEqual(
            self.manager._fade_animation.duration(), DYNAMIC_FADE_MS,
        )
        self.assertEqual(DYNAMIC_FADE_MS, 400)
        self.manager._fade_step(0.5)
        blended = self.manager.theme.colors["accent"]
        self.assertNotEqual(blended, first)
        self.assertNotEqual(blended, fade_result.theme.colors["accent"])
        self.manager._finish_fade()
        self.assertIsNone(self.manager._fade_animation)
        self.assertEqual(
            self.manager.theme.colors["accent"],
            fade_result.theme.colors["accent"],
        )
        self.assertEqual(
            self.app.palette().color(
                self.app.palette().ColorRole.Highlight,
            ),
            QColor(fade_result.theme.colors["accent"]),
        )
        self.assertTrue(self.manager.can_undo)
        self.assertEqual(self.manager.look_id, "paper")
        self.assertTrue(self.manager.undo())
        self.assertEqual(self.manager.look_id, "midnight")
        self.assertEqual(
            self.manager.theme.colors["accent"],
            self.library.resolve("midnight").colors["accent"],
        )

    def test_rejected_colour_changes_nothing(self):
        self.manager.set_reduced_motion(True)
        before = self.manager.theme
        changed = []
        self.manager.theme_changed.connect(changed.append)
        rejected = self.manager.apply_dynamic_accent("#040443")
        self.assertTrue(rejected.rejected)
        self.assertEqual(self.manager.theme, before)
        self.assertEqual(changed, [])
        self.assertIsNone(self.manager._fade_animation)
        invalid = self.manager.apply_dynamic_accent("not-a-colour")
        self.assertTrue(invalid.rejected)
        self.assertEqual(self.manager.theme, before)
        self.assertEqual(changed, [])

        ok = self.manager.apply_dynamic_accent("#3366cc")
        self.assertFalse(ok.rejected)
        dynamic_theme = self.manager.theme
        rejected_again = self.manager.apply_dynamic_accent("#040443")
        self.assertTrue(rejected_again.rejected)
        self.assertEqual(self.manager.theme, dynamic_theme)
        restored = self.manager.apply_dynamic_accent(None)
        self.assertFalse(restored.rejected)
        self.assertEqual(
            self.manager.theme.colors["accent"], before.colors["accent"],
        )

    def test_dynamic_accent_skipped_while_pad_active_then_applied(self):
        from padstudio.ui.theme_manager import _UNSET

        self.manager.set_reduced_motion(True)
        base_accent = self.manager.theme.colors["accent"]
        self.manager.set_pad_active(True)
        result = self.manager.apply_dynamic_accent("#3366cc")
        self.assertFalse(result.rejected)
        self.assertEqual(self.manager.theme.colors["accent"], base_accent)
        self.assertIsNone(self.manager._fade_animation)
        self.assertEqual(self.manager._pending_dynamic_accent, "#3366cc")
        result = self.manager.apply_dynamic_accent("#ff5f78")
        self.assertFalse(result.rejected)
        self.assertEqual(self.manager._pending_dynamic_accent, "#ff5f78")
        self.assertEqual(self.manager.theme.colors["accent"], base_accent)
        self.manager.set_pad_active(False)
        self.assertIs(self.manager._pending_dynamic_accent, _UNSET)
        self.assertEqual(
            self.manager.theme.colors["accent"],
            result.theme.colors["accent"],
        )

    def test_dynamic_accent_never_enters_undo_stack(self):
        self.manager.set_reduced_motion(True)
        self.assertFalse(self.manager.apply("paper").rejected)
        self.assertTrue(self.manager.can_undo)
        before_dynamic = self.manager.theme
        self.assertFalse(
            self.manager.apply_dynamic_accent("#3366cc").rejected,
        )
        self.assertNotEqual(self.manager.theme, before_dynamic)
        self.assertTrue(self.manager.undo())
        self.assertEqual(self.manager.look_id, "midnight")
        self.assertEqual(
            self.manager.theme.colors["accent"],
            self.library.resolve("midnight").colors["accent"],
        )
        self.assertFalse(self.manager.can_undo)
        self.assertFalse(
            self.manager.apply_dynamic_accent("#3366cc").rejected,
        )
        self.assertFalse(self.manager.can_undo)


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class HubDynamicAccentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_hub_decodes_album_art_through_accent_job(self):
        from padstudio.ui.services.hub import Hub

        art = _png_base64((40, 140, 220))
        expected = dominant.accent_from_art(art)
        self.assertIsNotNone(expected)
        worker = _FakeHubWorker(jobs=("accent",))
        hub = Hub(worker)
        changed = []
        hub.snapshot_changed.connect(changed.append)
        hub.set_dynamic_source("album")
        hub._pending.append("now")
        hub._handle({
            "ok": True, "t": "now", "title": "Song", "artist": "Artist",
            "status": "playing", "pos": 1000, "dur": 3000, "vol": 50,
            "art": art, "track_id": "t1",
        })
        self.assertEqual(worker.requests, [{"t": "accent"}])
        self.assertEqual(hub._accent_payload, art)
        self.assertEqual(hub._accent_inflight_art, art)
        self.assertEqual(hub.snapshot.media.art, art)
        self.assertEqual(hub.snapshot.media.accent, "")

        hub._handle({
            "ok": True, "t": "accent", "value": {
                "art": art, "accent": expected,
            },
        })
        self.assertEqual(hub.snapshot.media.accent, expected)
        self.assertIsNone(hub._accent_inflight_art)
        self.assertEqual(hub._accent_decoded_art, art)
        self.assertTrue(changed)
        self.assertEqual(len(worker.requests), 1)

        # Same art keeps the decoded accent and does not request again.
        hub._pending.append("now")
        hub._handle({
            "ok": True, "t": "now", "title": "Song", "artist": "Artist",
            "status": "playing", "pos": 1100, "dur": 3000, "vol": 50,
            "art": art, "track_id": "t1",
        })
        self.assertEqual(hub.snapshot.media.accent, expected)
        self.assertEqual(len(worker.requests), 1)

        new_art = _png_base64((200, 60, 40))
        hub._pending.append("now")
        hub._handle({
            "ok": True, "t": "now", "title": "Next", "artist": "Artist",
            "status": "playing", "pos": 0, "dur": 3000, "vol": 50,
            "art": new_art, "track_id": "t2",
        })
        self.assertEqual(hub.snapshot.media.accent, "")
        self.assertEqual(worker.requests[-1], {"t": "accent"})
        self.assertEqual(len(worker.requests), 2)

    def test_fixed_source_does_no_accent_work(self):
        from padstudio.ui.services.hub import Hub

        art = _png_base64((40, 140, 220))
        worker = _FakeHubWorker(jobs=("accent",))
        hub = Hub(worker)
        hub.set_dynamic_source("fixed")
        hub._pending.append("now")
        hub._handle({
            "ok": True, "t": "now", "title": "Song", "artist": "Artist",
            "status": "playing", "pos": 0, "dur": 3000, "vol": 50,
            "art": art, "track_id": "t1",
        })
        self.assertEqual(worker.requests, [])
        self.assertEqual(hub.snapshot.media.accent, "")
        self.assertIsNone(hub._accent_inflight_art)

        hub.set_dynamic_source("album")
        self.assertEqual(worker.requests, [{"t": "accent"}])
        hub.set_dynamic_source("fixed")
        hub._handle({
            "ok": True, "t": "accent", "value": {
                "art": art, "accent": "#3366cc",
            },
        })
        self.assertEqual(hub.snapshot.media.accent, "")
        self.assertIsNone(hub._accent_inflight_art)
        self.assertEqual(len(worker.requests), 1)

    def test_invalid_art_payload_is_ignored(self):
        from padstudio.ui.services.hub import Hub

        worker = _FakeHubWorker(jobs=("accent",))
        hub = Hub(worker)
        hub.set_dynamic_source("album")
        hub._pending.append("now")
        hub._handle({
            "ok": True, "t": "now", "title": "Song", "artist": "Artist",
            "status": "playing", "pos": 0, "dur": 3000, "vol": 50,
            "art": "not-an-image", "track_id": "t1",
        })
        self.assertEqual(worker.requests, [{"t": "accent"}])
        hub._handle({
            "ok": True, "t": "accent", "value": {
                "art": "not-an-image", "accent": None,
            },
        })
        self.assertEqual(hub.snapshot.media.accent, "")
        self.assertEqual(hub._accent_decoded_art, "not-an-image")
        hub._pending.append("now")
        hub._handle({
            "ok": True, "t": "now", "title": "Song", "artist": "Artist",
            "status": "playing", "pos": 1, "dur": 3000, "vol": 50,
            "art": "not-an-image", "track_id": "t1",
        })
        self.assertEqual(len(worker.requests), 1)


if QApplication is not None:
    class _FakeVolume:
        def read(self):
            from padstudio.ui.island.bars import VolumeSample

            return VolumeSample(62, False)


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class IslandDynamicColourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.library = LookLibrary(_looks_root(), self.root / "custom")
        from padstudio.ui.theme_manager import ThemeManager

        self.manager = ThemeManager(self.library)
        self.manager.set_reduced_motion(True)
        self.settings = SettingsStore(self.root / "settings.json")
        self.settings.set("ui_reduce_motion", "on")
        self.settings.set("island_style", "float")
        self.settings.set("island_shape", "auto")
        self.settings.save()
        self.requests = []
        self.request_patch = patch(
            "padstudio.ui.services.ipc_worker.IpcWorker.request",
            self._record_request,
        )
        self.request_patch.start()

    def tearDown(self):
        self.request_patch.stop()
        self.manager._cancel_dynamic()
        self.temporary.cleanup()

    def _record_request(self, message):
        self.requests.append(message)

    def _make_window(self, *, wallpaper_reader=lambda: ""):
        from padstudio.ui.island.window import IslandWindow

        window = IslandWindow(
            theme_manager=self.manager,
            settings=self.settings,
            style_applier=lambda _window: False,
            volume_source=_FakeVolume(),
            brightness_reader=lambda: 80,
            wallpaper_reader=wallpaper_reader,
        )
        window._request_backdrop_capture = lambda: None
        return window

    @staticmethod
    def _snapshot(
        *, accent: str = "", art: str = "", pad_active: bool = False,
    ):
        return Snapshot(
            phone=PhoneSnapshot(connected=False, available=False),
            media=MediaSnapshot(
                title="Song", artist="Artist", status="playing",
                position_ms=42, duration_ms=100, volume=62,
                art=art, track_id="track-1", available=True,
                accent=accent,
            ),
            system=SystemSnapshot(cpu=27, ram=48, gpu=12),
            pad_active=pad_active,
        )

    def test_fixed_source_ignores_album_accent_and_wallpaper(self):
        reads = []
        window = self._make_window(
            wallpaper_reader=lambda: reads.append("read") or "",
        )
        try:
            art = _png_base64((40, 140, 220))
            snapshot = self._snapshot(accent="#3366cc", art=art)
            window.hub.snapshot = snapshot
            window._update_snapshot(snapshot)
            self.assertEqual(window._dynamic_source, "fixed")
            self.assertEqual(
                self.manager.theme.colors["accent"],
                self.library.resolve("midnight").colors["accent"],
            )
            self.assertEqual(reads, [])
            self.assertFalse(window.wallpaper_timer.isActive())
            self.assertNotIn({"t": "accent"}, self.requests)
            self.assertNotIn({"t": "wallpaper"}, self.requests)
        finally:
            window.close()
            self.app.processEvents()

    def test_album_source_applies_snapshot_accent_without_settings_writes(self):
        self.settings.set("look_accent_source", "album")
        self.settings.save()
        settings_before = dict(self.settings.data)
        file_before = self.settings.path.read_bytes()
        window = self._make_window()
        try:
            art = _png_base64((40, 140, 220))
            window.hub._accent_payload = art
            job = window._accent_job()
            self.assertEqual(job, {
                "art": art, "accent": dominant.accent_from_art(art),
            })
            snapshot = self._snapshot(accent="#3366cc", art=art)
            window.hub.snapshot = snapshot
            window._update_snapshot(snapshot)
            self.assertEqual(window._dynamic_source, "album")
            expected = validate(replace(
                self.library.resolve("midnight"),
                colors=dict(
                    self.library.resolve("midnight").colors,
                    accent="#3366cc", glow="#3366cc",
                ),
            ))
            self.assertFalse(expected.rejected)
            self.assertEqual(
                self.manager.theme.colors["accent"],
                expected.theme.colors["accent"],
            )
            self.assertEqual(dict(self.settings.data), settings_before)
            self.assertEqual(self.settings.path.read_bytes(), file_before)
            self.assertFalse(self.manager.can_undo)

            # A rejected accent changes nothing.
            rejected = self._snapshot(accent="#040443", art=art)
            window.hub.snapshot = rejected
            window._update_snapshot(rejected)
            self.assertEqual(
                self.manager.theme.colors["accent"],
                expected.theme.colors["accent"],
            )
            # An empty accent restores the look's own accent.
            cleared = self._snapshot(accent="", art=art)
            window.hub.snapshot = cleared
            window._update_snapshot(cleared)
            self.assertEqual(
                self.manager.theme.colors["accent"],
                self.library.resolve("midnight").colors["accent"],
            )
            self.assertEqual(dict(self.settings.data), settings_before)
            self.assertEqual(self.settings.path.read_bytes(), file_before)
        finally:
            window.close()
            self.app.processEvents()

    def test_pad_active_defers_album_accent_until_pad_stops(self):
        from padstudio.ui.theme_manager import _UNSET

        self.settings.set("look_accent_source", "album")
        self.settings.save()
        window = self._make_window()
        try:
            base_accent = self.manager.theme.colors["accent"]
            active = self._snapshot(accent="#3366cc", pad_active=True)
            window.hub.snapshot = active
            window._update_snapshot(active)
            self.assertEqual(self.manager.theme.colors["accent"], base_accent)
            self.assertEqual(self.manager._pending_dynamic_accent, "#3366cc")
            idle = self._snapshot(accent="#3366cc", pad_active=False)
            window.hub.snapshot = idle
            window._update_snapshot(idle)
            self.assertNotEqual(
                self.manager.theme.colors["accent"], base_accent,
            )
            self.assertIs(self.manager._pending_dynamic_accent, _UNSET)
        finally:
            window.close()
            self.app.processEvents()

    def test_wallpaper_source_polls_and_recomputes_only_on_change(self):
        path = self.root / "wallpaper.png"
        path.write_bytes(_png_bytes((30, 190, 176)))
        reads = []
        window = self._make_window(
            wallpaper_reader=lambda: reads.append(str(path)) or str(path),
        )
        try:
            self.assertEqual(reads, [])
            self.assertFalse(window.wallpaper_timer.isActive())
            self.requests.clear()

            self.settings.set("look_accent_source", "wallpaper")
            window._sync_dynamic_source()
            self.assertEqual(window._dynamic_source, "wallpaper")
            self.assertTrue(window.wallpaper_timer.isActive())
            from padstudio.ui.metrics import ISLAND_WALLPAPER_POLL_MS

            self.assertEqual(
                window.wallpaper_timer.interval(),
                ISLAND_WALLPAPER_POLL_MS,
            )
            self.assertEqual(ISLAND_WALLPAPER_POLL_MS, 10_000)
            self.assertIn({"t": "wallpaper"}, self.requests)
            self.assertTrue(window._wallpaper_pending)

            calls = []
            original = dominant.accent_from_image_file

            def spy(candidate):
                calls.append(candidate)
                return original(candidate)

            with patch(
                "padstudio.ui.island.window.accent_from_image_file",
                side_effect=spy,
            ):
                first = window._wallpaper_job()
                second = window._wallpaper_job()
            self.assertEqual(len(calls), 1)
            self.assertEqual(str(path), calls[0])
            self.assertEqual(first, second)
            accent_one = dominant.accent_from_image_file(path)
            self.assertEqual(first["accent"], accent_one)
            self.assertEqual(reads, [str(path), str(path)])

            # Same path with a new modification time recomputes.
            path.write_bytes(_png_bytes((255, 95, 120)))
            stat = path.stat()
            os.utime(
                path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000),
            )
            with patch(
                "padstudio.ui.island.window.accent_from_image_file",
                side_effect=spy,
            ):
                third = window._wallpaper_job()
            self.assertEqual(len(calls), 2)
            self.assertNotEqual(third["accent"], first["accent"])
            self.assertEqual(
                third["accent"], dominant.accent_from_image_file(path),
            )

            window._wallpaper_pending = True
            window._dynamic_result({
                "ok": True, "t": "wallpaper", "value": third,
            })
            self.assertFalse(window._wallpaper_pending)
            expected = validate(replace(
                self.library.resolve("midnight"),
                colors=dict(
                    self.library.resolve("midnight").colors,
                    accent=third["accent"], glow=third["accent"],
                ),
            ))
            self.assertFalse(expected.rejected)
            self.assertEqual(
                self.manager.theme.colors["accent"],
                expected.theme.colors["accent"],
            )

            # A missing path clears the accent and does not read pixels.
            with patch(
                "padstudio.ui.island.window.accent_from_image_file",
                side_effect=spy,
            ):
                window._wallpaper_reader = lambda: ""
                empty = window._wallpaper_job()
            self.assertEqual(empty["accent"], "")
            self.assertEqual(len(calls), 2)

            self.settings.set("look_accent_source", "fixed")
            window._sync_dynamic_source()
            self.assertEqual(window._dynamic_source, "fixed")
            self.assertFalse(window.wallpaper_timer.isActive())
            self.assertEqual(
                self.manager.theme.colors["accent"],
                self.library.resolve("midnight").colors["accent"],
            )
        finally:
            window.close()
            self.app.processEvents()

    def test_island_now_module_paints_glow_behind_art(self):
        from padstudio.ui.island.modules.now import NowModule

        self.manager.apply_dynamic_accent("#33cc66")
        module = NowModule(theme_manager=self.manager)
        module.resize(320, 160)
        module.show()
        self.app.processEvents()
        try:
            image = module.grab().toImage()
            dpr = image.devicePixelRatio()
            art = module.art.geometry()
            center = art.center()
            radius = max(art.width(), art.height()) * 0.95
            halo = art.adjusted(-12, -12, 12, 12)
            best = None
            for y in range(
                max(0, halo.top()),
                min(module.height(), halo.bottom() + 1),
            ):
                for x in range(
                    max(0, halo.left()),
                    min(module.width(), halo.right() + 1),
                ):
                    if module.childAt(x, y) is not None:
                        continue
                    if art.contains(x, y):
                        continue
                    distance = (
                        (x - center.x()) ** 2 + (y - center.y()) ** 2
                    )
                    if not radius or distance >= radius ** 2:
                        continue
                    pixel = image.pixelColor(
                        round(x * dpr), round(y * dpr),
                    )
                    difference = pixel.green() - pixel.red()
                    if best is None or difference > best:
                        best = difference
            self.assertIsNotNone(best)
            self.assertGreater(best, 8)
        finally:
            module.close()
            self.app.processEvents()

    def test_island_media_actions_keep_hit_height_after_dynamic_accent(self):
        from PySide6.QtWidgets import QPushButton
        from padstudio.core.theme.qss import build_qss
        from padstudio.ui.island.modules.now import NowModule

        previous_stylesheet = self.app.styleSheet()
        module = NowModule(theme_manager=self.manager)
        module.resize(440, 192)
        module.show()
        self.app.setStyleSheet(build_qss(self.manager.theme))
        self.app.processEvents()
        try:
            buttons = [
                button for button in module.findChildren(QPushButton)
                if button.property("role") == "island-media-action"
            ]
            self.assertEqual(len(buttons), 3)
            for button in buttons:
                self.assertGreaterEqual(button.height(), 32)
            result = self.manager.apply_dynamic_accent("#33cc66")
            self.assertFalse(result.rejected)
            self.app.setStyleSheet(build_qss(self.manager.theme))
            self.app.processEvents()
            for button in buttons:
                self.assertGreaterEqual(button.height(), 32)
        finally:
            self.app.setStyleSheet(previous_stylesheet)
            module.close()
            self.app.processEvents()

    def test_island_preview_paints_glow_and_accent_controls(self):
        from padstudio.ui.island.preview import IslandPreview

        self.manager.set_reduced_motion(True)
        result = self.manager.apply_dynamic_accent("#33cc66")
        self.assertFalse(result.rejected)
        colors = self.manager.theme.colors
        preview = IslandPreview(self.manager)
        preview.resize(380, 96)
        preview.set_content("Song", "Artist", None, 42, 100)
        preview.show()
        self.app.processEvents()
        try:
            image = preview.grab().toImage()
            accent = QColor(colors["accent"])
            play_pixel = image.pixelColor(330, 48)
            self.assertEqual(play_pixel.rgb(), accent.rgb())
            progress_pixel = image.pixelColor(110, 74)
            self.assertEqual(progress_pixel.rgb(), accent.rgb())
            glow_pixel = image.pixelColor(12, 48)
            island = QColor(colors["island"])
            self.assertGreater(glow_pixel.green(), glow_pixel.red() + 8)
            self.assertGreater(glow_pixel.green(), island.green())
        finally:
            preview.close()
            self.app.processEvents()


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class LooksPageDynamicColourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        from padstudio.ui.pages.looks import LooksPage
        from padstudio.ui.theme_manager import ThemeManager

        self.previous_palette = self.app.palette()
        self.previous_stylesheet = self.app.styleSheet()
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.library = LookLibrary(_looks_root(), self.root / "custom")
        self.manager = ThemeManager(self.library)
        self.manager.attach(self.app)
        self.settings = SettingsStore(self.root / "settings.json")
        self.page = LooksPage(self.settings, self.manager)

    def tearDown(self):
        self.page.close()
        self.app.processEvents()
        self.app.setPalette(self.previous_palette)
        self.app.setStyleSheet(self.previous_stylesheet)
        self.temporary.cleanup()

    def test_source_controls_persist_and_aurora_album_source_works(self):
        buttons = self.page.accent_source.buttons
        self.assertEqual(
            [button.accessibleName() for button in buttons],
            ["Fixed", "Album art", "Wallpaper"],
        )
        self.assertEqual(
            self.page.match_wallpaper_button.accessibleName(),
            "Match my wallpaper",
        )
        self.assertTrue(buttons[0].isChecked())
        self.assertTrue(self.page.match_wallpaper_button.isEnabled())

        buttons[1].click()
        self.assertEqual(self.settings.get("look_accent_source"), "album")
        self.assertTrue(buttons[1].isChecked())
        self.assertEqual(
            SettingsStore(self.settings.path).get("look_accent_source"),
            "album",
        )
        buttons[2].click()
        self.assertEqual(
            self.settings.get("look_accent_source"), "wallpaper",
        )
        self.assertTrue(buttons[2].isChecked())
        buttons[0].click()
        self.assertEqual(self.settings.get("look_accent_source"), "fixed")
        self.assertTrue(buttons[0].isChecked())

        self.assertTrue(self.page.apply_look("aurora"))
        self.assertIsNone(self.settings.get("look_accent_source"))
        self.assertEqual(self.manager.base_theme.accent_source, "album")
        self.assertTrue(buttons[1].isChecked())
        self.assertEqual(self.settings.get("look_id"), "aurora")

        self.assertTrue(self.page.apply_look("midnight"))
        self.assertTrue(buttons[0].isChecked())

    def test_override_persistence_and_reset_rules_for_source(self):
        self.page._set_accent_source("wallpaper")
        self.assertTrue(self.page._apply_override(material="glass"))
        self.assertEqual(
            self.settings.get("look_accent_source"), "wallpaper",
        )
        self.assertTrue(self.page.apply_look("paper"))
        self.assertIsNone(self.settings.get("look_accent_source"))
        self.page._set_accent_source("album")
        self.assertTrue(self.page._apply_override(accent="#f0c264"))
        self.assertEqual(self.settings.get("look_accent_source"), "fixed")
        self.page._set_accent_source("wallpaper")
        self.page._reset_overrides()
        self.assertIsNone(self.settings.get("look_accent_source"))
        self.assertTrue(self.page.accent_source.buttons[0].isChecked())

    def test_match_my_wallpaper_saves_generated_custom_look(self):
        from padstudio.ui.strings import text

        self.assertTrue(self.page.apply_look("paper"))
        wallpaper = self.root / "my-wallpaper.png"
        wallpaper.write_bytes(_png_bytes((30, 80, 160)))
        expected_accent = dominant.accent_from_image_file(wallpaper)
        self.assertEqual(expected_accent, "#1e50a0")
        expected = generate_from_accent(
            expected_accent, mode="light",
            name=text("looks_match_wallpaper_name"),
        )
        custom_before = set(self.library.custom_dir.glob("*.json"))
        with patch(
            "padstudio.ui.pages.looks.wallpaper_native.get_wallpaper",
            return_value=str(wallpaper),
        ):
            saved = self.page.match_wallpaper()
        self.assertIsNotNone(saved)
        self.assertTrue(saved.id.startswith("custom-"))
        self.assertNotIn(saved.id, {p.stem for p in custom_before})
        loaded = self.library.load(saved.id)
        self.assertIsNotNone(loaded)
        self.assertEqual(
            loaded.name, text("looks_match_wallpaper_name"),
        )
        self.assertEqual(loaded.mode, "light")
        self.assertEqual(
            loaded.colors["accent"], expected.colors["accent"],
        )
        self.assertEqual(self.settings.get("look_id"), saved.id)
        self.assertIsNone(self.settings.get("look_accent_source"))
        self.assertEqual(self.manager.look_id, saved.id)
        self.assertEqual(
            self.manager.theme.colors["accent"],
            self.library.resolve(saved.id).colors["accent"],
        )
        self.assertTrue(self.page.accent_source.buttons[0].isChecked())

    def test_match_my_wallpaper_refuses_image_without_accent(self):
        self.assertTrue(self.page.apply_look("paper"))
        wallpaper = self.root / "grey-wallpaper.png"
        wallpaper.write_bytes(_png_bytes((128, 128, 128)))
        custom_before = set(self.library.custom_dir.glob("*.json"))
        with patch(
            "padstudio.ui.pages.looks.wallpaper_native.get_wallpaper",
            return_value=str(wallpaper),
        ):
            saved = self.page.match_wallpaper()
        self.assertIsNone(saved)
        self.assertEqual(
            set(self.library.custom_dir.glob("*.json")), custom_before,
        )
        self.assertEqual(self.settings.get("look_id"), "paper")
        self.assertEqual(self.manager.look_id, "paper")

    def test_match_my_wallpaper_handles_missing_adapter_reading(self):
        custom_before = set(self.library.custom_dir.glob("*.json"))
        with patch(
            "padstudio.ui.pages.looks.wallpaper_native.get_wallpaper",
            side_effect=OSError("no wallpaper"),
        ):
            saved = self.page.match_wallpaper()
        self.assertIsNone(saved)
        self.assertEqual(
            set(self.library.custom_dir.glob("*.json")), custom_before,
        )
        self.assertEqual(self.manager.look_id, "midnight")


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class ReviewDynamicHarnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_c18_covers_and_wallpapers_pass_on_every_look(self):
        from padstudio.review.render import (
            _c18_check_for_theme, _dynamic_cover_payloads,
            _dynamic_wallpaper_files,
        )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            covers = _dynamic_cover_payloads()
            self.assertEqual(
                [name for name, _payload, _fallback in covers],
                ["amber", "teal", "violet", "crimson", "grey", "empty"],
            )
            self.assertEqual(
                [fallback for _name, _payload, fallback in covers],
                [False, False, False, False, True, True],
            )
            for name, payload, fallback in covers:
                if name == "empty":
                    self.assertEqual(payload, "")
                if not fallback:
                    self.assertIsNotNone(dominant.accent_from_art(payload))
            wallpapers = _dynamic_wallpaper_files(root)
            self.assertEqual(
                [name for name, _path, _accent in wallpapers],
                ["teal", "warm"],
            )
            self.assertTrue(
                all(path.exists() for _n, path, _a in wallpapers),
            )
            library = LookLibrary(_looks_root(), root / "custom")
            for path in _looks_root().glob("*.json"):
                look = library.resolve(path.stem)
                for name, payload, fallback in covers:
                    accent = dominant.accent_from_art(payload) if payload else None
                    if fallback and accent is not None:
                        accent = None
                    result = _c18_check_for_theme(look, accent)
                    self.assertTrue(
                        result["passed"], (path.stem, name, result),
                    )
                    self.assertEqual(result["fallback"], fallback)
                for name, _picture, accent in wallpapers:
                    result = _c18_check_for_theme(look, accent)
                    self.assertTrue(
                        result["passed"], (path.stem, name, result),
                    )
                rejected_accent = (
                    "#040443" if look.mode == "dark" else "#7670eb"
                )
                rejected = _c18_check_for_theme(look, rejected_accent)
                self.assertFalse(
                    rejected["passed"], (path.stem, rejected_accent),
                )
                self.assertFalse(rejected["fallback"])


if __name__ == "__main__":
    unittest.main()
