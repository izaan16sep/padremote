from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtWidgets import QApplication

from padstudio.core.settings import DEFAULTS, SettingsStore, migrate_settings
from padstudio.core.theme.library import LookLibrary
from padstudio.ui.theme_manager import ThemeManager
from padstudio.ui.island.bars import NativeVolumeSource, VolumeSample
from padstudio.winapi.audio_volume import (
    AudioVolumeWatcher,
    normalize_volume_notification,
)
from padstudio.ui.island.geometry import island_size
from padstudio.ui.island.state import (
    IslandState,
    IslandStateMachine,
    peek_duration_ms,
)
from padstudio.ui.island.styles import (
    STYLE_IDS,
    STYLES,
    bar_blocks_text,
    bar_fill_blocks,
    bar_fill_segments,
    style_font_family,
    style_for,
)
from padstudio.ui.island.window import IslandWindow
from padstudio.ui.pages.island import IslandPage
from padstudio.winapi.brightness import brightness_available, read_brightness


class _FakeVolumeSource:
    def __init__(self, volume: int = 62, muted: bool = False) -> None:
        self.sample = VolumeSample(volume, muted)
        self.reads = 0

    def read(self):
        self.reads += 1
        return self.sample


class _ListenerVolumeSource(_FakeVolumeSource):
    def __init__(self, volume: int = 62, muted: bool = False) -> None:
        super().__init__(volume, muted)
        self.listener = None
        self.started = 0
        self.stopped = 0

    def start_listener(self, on_change) -> bool:
        self.started += 1
        self.listener = on_change
        return True

    def stop_listener(self) -> None:
        self.stopped += 1
        self.listener = None


class _FakeEndpoint:
    def __init__(self, fail_register: bool = False) -> None:
        self.callback = None
        self.registered = 0
        self.unregistered = 0
        self.fail_register = fail_register

    def RegisterControlChangeNotify(self, callback) -> None:
        if self.fail_register:
            raise OSError("no audio endpoint")
        self.callback = callback
        self.registered += 1

    def UnregisterControlChangeNotify(self, callback) -> None:
        self.unregistered += 1
        self.callback = None


class _FakeEndpointCallback:
    def __init__(self, handler) -> None:
        self.handler = handler

    def on_notify(
        self, new_volume, new_mute, event_context=None, channels=2,
        channel_volumes=(),
    ) -> None:
        self.handler(new_volume, new_mute)


class _FakeSettings:
    """Minimal settings double for the picker/undo contract."""

    def __init__(self, values: dict | None = None) -> None:
        self.values = dict(DEFAULTS)
        if values:
            self.values.update(values)
        self.saved = 0

    def get(self, key: str):
        return self.values.get(key, DEFAULTS.get(key))

    def set(self, key: str, value) -> None:
        if key not in DEFAULTS:
            raise KeyError(key)
        self.values[key] = value

    def save(self) -> None:
        self.saved += 1


class _FakeRunner:
    def __init__(self, result=None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls = []

    def run(self, command, timeout=None):
        self.calls.append((command, timeout))
        if self.error is not None:
            raise self.error
        return self.result


class _FakeBackend:
    def __init__(self, volume=62.4, muted=True) -> None:
        self.volume = volume
        self.muted = muted
        self.mutations = []

    def _read_volume(self):
        return self.volume

    def is_muted(self):
        return self.muted

    def set_mute(self, value):
        self.mutations.append(value)


class M333StyleTableTests(unittest.TestCase):
    def test_style_for_every_id_and_unknown_falls_back_to_float(self):
        self.assertEqual(STYLE_IDS, (
            "notch", "float", "twin", "cards", "fluent", "neon",
            "paper", "pastel", "terminal", "line",
        ))
        for spec in STYLES:
            self.assertIs(style_for(spec.id), spec)
            self.assertIn(spec.resting, {"pill", "pods", "bar", "text"})
            self.assertIn(spec.bar, {
                "solid", "segments", "line", "glow", "blocks", "thin",
            })
            self.assertIn(spec.icon, {"plain", "chip"})
            self.assertIn(spec.type, {"system", "mono", "serif"})
            self.assertIn(spec.outline, {"none", "thin", "glow"})
            self.assertGreaterEqual(spec.bar_height_dp, 2)
            look = Path(__file__).resolve().parents[1] / (
                "padstudio/data/looks/" + spec.suggested_look + ".json"
            )
            self.assertTrue(look.is_file(), spec.suggested_look)
        fallback = style_for("nope")
        self.assertIs(fallback.id, "float")
        self.assertIs(style_for(None), fallback)
        self.assertIs(style_for(17), fallback)
        self.assertIs(style_for(["notch"]), fallback)

    def test_system_fonts_only(self):
        self.assertIsNone(style_font_family(style_for("float")))
        self.assertEqual(
            style_font_family(style_for("terminal")), "Consolas",
        )
        serif = style_font_family(style_for("paper"))
        self.assertTrue(serif)
        self.assertNotEqual(serif, "Consolas")
        self.assertNotIn(serif, {"Segoe UI", ""})

    def test_migration_adds_float_and_coerces_new_keys(self):
        migrated = migrate_settings({"settings_version": 2, "island_scale": 125})
        self.assertEqual(migrated["settings_version"], 3)
        self.assertEqual(migrated["island_style"], "float")
        self.assertEqual(migrated["island_shape"], "auto")
        self.assertIs(migrated["island_bar_volume"], True)
        self.assertIs(migrated["island_bar_brightness"], True)

        bad = migrate_settings({
            "settings_version": 3,
            "island_style": "legacy",
            "island_shape": "triangle",
            "island_bar_volume": "yes",
            "island_bar_brightness": 0,
        })
        self.assertEqual(bad["island_style"], "float")
        self.assertEqual(bad["island_shape"], "auto")
        self.assertIs(bad["island_bar_volume"], True)
        self.assertIs(bad["island_bar_brightness"], True)

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "settings.json"
            path.write_text('{"island_style": "unknown-style"}', encoding="utf-8")
            store = SettingsStore(path)
            self.assertEqual(store.get("island_style"), "float")

    def test_bar_helpers(self):
        self.assertEqual(bar_fill_segments(0), 0)
        self.assertEqual(bar_fill_segments(62), 7)
        self.assertEqual(bar_fill_segments(100), 10)
        self.assertEqual(bar_fill_blocks(4), 0)
        self.assertEqual(bar_fill_blocks(5), 1)
        self.assertEqual(bar_fill_blocks(96), 10)
        self.assertEqual(bar_blocks_text(50), "[#####-----]")


class M333GeometryContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.library = LookLibrary(
            Path(__file__).resolve().parents[1] / "padstudio/data/looks",
            root / "looks",
        )
        self.theme = ThemeManager(self.library)
        self.theme.apply("midnight")
        self.settings = SettingsStore(root / "settings.json")
        self.settings.set("ui_reduce_motion", "on")

    def _window(self, **kwargs):
        window = IslandWindow(
            theme_manager=self.theme,
            settings=self.settings,
            style_applier=lambda _window: False,
            brightness_reader=lambda: 80,
            volume_source=_FakeVolumeSource(),
            **kwargs,
        )
        self.addCleanup(window.close)
        return window

    def test_every_style_stays_inside_work_area_at_every_edge(self):
        window = self._window()
        bounds = self.app.primaryScreen().availableGeometry()
        window.machine.configure(
            idle_style="compact",
            modules=window.machine.modules,
            open_on="click",
            hover_delay_ms=window.machine.hover_delay_ms,
            close_delay_ms=window.machine.close_delay_ms,
        )
        for spec in STYLES:
            self.settings.set("island_style", spec.id)
            self.settings.set("island_shape", "auto")
            for scale in (100, 125, 150):
                self.settings.set("island_scale", scale)
                for edge_offset in (-400, 0, 400):
                    self.settings.set(
                        "island_horizontal_offset_dp", edge_offset,
                    )
                    window.machine.close()
                    window.machine.end_peek()
                    window.controller.refresh()
                    compact = window.geometry()
                    self.assertGreaterEqual(compact.left(), bounds.left())
                    self.assertGreaterEqual(compact.top(), bounds.top())
                    self.assertLessEqual(compact.right(), bounds.right())
                    self.assertLessEqual(compact.bottom(), bounds.bottom())

                    window.controller.click()
                    expanded = window.geometry()
                    self.assertGreaterEqual(expanded.left(), bounds.left())
                    self.assertLessEqual(expanded.right(), bounds.right())
                    self.assertLessEqual(expanded.bottom(), bounds.bottom())

                    previous = window.machine.state
                    self.assertTrue(window.machine.request_bar_peek(
                        "volume", 62, now=window.controller._now(),
                    ))
                    window.controller.apply_transition(previous)
                    bar = window.geometry()
                    self.assertEqual(
                        (bar.width(), bar.height()),
                        (
                            island_size(
                                IslandState.PEEK,
                                scale=scale,
                                style_id=spec.id,
                                peek_kind="bar",
                            ).width,
                            island_size(
                                IslandState.PEEK,
                                scale=scale,
                                style_id=spec.id,
                                peek_kind="bar",
                            ).height,
                        ),
                    )
                    self.assertGreaterEqual(bar.left(), bounds.left())
                    self.assertLessEqual(bar.right(), bounds.right())
                    self.assertLessEqual(bar.bottom(), bounds.bottom())
                    if spec.joined_edge:
                        self.assertEqual(bar.top(), bounds.top())
                    window.machine.end_peek("bar")
                    if window.machine.state is IslandState.EXPANDED:
                        window.machine.close()
        self.assertEqual(
            peek_duration_ms("bar"),
            1600,
        )

    def test_expanded_tabs_wrap_for_all_modules_and_new_defaults_stay_off(self):
        self.assertEqual(DEFAULTS["island_modules"], ["phone", "now", "system"])
        self.assertEqual(
            migrate_settings({"island_modules": ["home", "controls"]})[
                "island_modules"
            ],
            ["home", "controls"],
        )
        self.settings.set(
            "island_modules",
            [
                "phone", "now", "system", "home", "controls",
                "apps", "settings", "timers", "clipboard", "shelf",
                "scenes",
            ],
        )
        window = self._window()
        window.machine.open()
        window.controller.refresh()
        self.assertEqual(len(window.view.tab_buttons), 11)
        self.assertEqual(
            sum(not button.isHidden() for button in window.view.tab_buttons.values()),
            11,
        )
        self.assertEqual(window.geometry().height(), 304)
        self.settings.set("island_tab_icons", "labels")
        window.controller.refresh()
        self.assertEqual(window.geometry().height(), 352)

    def test_user_hide_suppresses_and_restores_the_prior_state(self):
        machine = IslandStateMachine()
        machine.open()
        machine.set_conditions(
            pad_active=False,
            fullscreen=False,
            hidden_by_user=True,
            now=1.0,
        )
        self.assertIs(machine.state, IslandState.HIDDEN)
        self.assertFalse(machine.open())
        machine.set_conditions(
            pad_active=False,
            fullscreen=False,
            hidden_by_user=False,
            now=2.0,
        )
        self.assertIs(machine.state, IslandState.EXPANDED)

    def test_float_matches_committed_images(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QWidget
        from padstudio.ipc import IpcClient
        from padstudio.review.fixtures import FixtureIpcClient
        from padstudio.review.render import _rendered_images, _visible_rgba

        # The committed baselines were captured from the pre-M33.3 Island
        # under the review harness setup (fixture IPC, theme attached to the
        # application, palette propagated to the Island's children).
        original_palette = self.app.palette()
        original_sheet = self.app.styleSheet()
        self.addCleanup(self.app.setPalette, original_palette)
        self.addCleanup(self.app.setStyleSheet, original_sheet)
        self.theme.attach(self.app)
        self.theme.apply("midnight")
        fixtures = FixtureIpcClient()
        with patch.object(
            IpcClient, "request",
            lambda _client, message, timeout=2.0: fixtures.request(
                message, timeout
            ),
        ):
            window = self._window()
            window.setPalette(self.app.palette())
            for child in window.findChildren(QWidget):
                child.setPalette(self.app.palette())
            window.show()
            self.app.processEvents()
            window.hub.hide()
            window.condition_timer.stop()
            self.app.processEvents()
            reference_dir = (
                Path(__file__).resolve().parents[2]
                / "docs/redesign/review/M33.3"
            )
            image, _qt = _rendered_images(window)
            reference = reference_dir / "float_resting.png"
            self.assertTrue(reference.is_file())
            base = Image.open(reference).convert("RGBA")
            self.assertEqual(base.size, image.size)
            self.assertEqual(
                _visible_rgba(base), _visible_rgba(image),
            )

            window.controller.click()
            self.app.processEvents()
            image, _qt = _rendered_images(window)
            reference = reference_dir / "float_open.png"
            self.assertTrue(reference.is_file())
            base = Image.open(reference).convert("RGBA")
            self.assertEqual(base.size, image.size)
            self.assertEqual(
                _visible_rgba(base), _visible_rgba(image),
            )


class M333BarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.settings = SettingsStore(root / "settings.json")
        self.settings.set("ui_reduce_motion", "on")
        self.theme = ThemeManager(LookLibrary(
            Path(__file__).resolve().parents[1] / "padstudio/data/looks",
            root / "looks",
        ))
        self.theme.apply("midnight")
        self.now = 100.0

    def _window(self, source=None):
        window = IslandWindow(
            theme_manager=self.theme,
            settings=self.settings,
            style_applier=lambda _window: False,
            volume_source=source or _FakeVolumeSource(),
            brightness_reader=lambda: 80,
            clock=lambda: self.now,
        )
        self.addCleanup(window.close)
        window.show()
        self.app.processEvents()
        window.hub.hide()
        window.condition_timer.stop()
        self.app.processEvents()
        return window

    def test_state_machine_bar_timing_extension_restore_and_suppression(self):
        machine = IslandStateMachine()
        self.assertTrue(machine.request_bar_peek(
            "volume", 62, muted=True, now=10.0,
        ))
        self.assertIs(machine.state, IslandState.PEEK)
        self.assertEqual(machine.bar_kind, "volume")
        self.assertEqual(machine.bar_value, 62)
        self.assertTrue(machine.bar_muted)
        self.assertIs(machine.advance(11.59), IslandState.PEEK)
        self.assertIs(machine.advance(11.6), IslandState.COMPACT)

        self.assertTrue(machine.request_bar_peek("volume", 30, now=20.0))
        self.assertTrue(machine.request_bar_peek("volume", 40, now=21.0))
        self.assertEqual(machine.bar_value, 40)
        self.assertIs(machine.advance(22.59), IslandState.PEEK)
        self.assertIs(machine.advance(22.6), IslandState.COMPACT)

        self.assertTrue(machine.open())
        self.assertTrue(machine.request_bar_peek("brightness", 80, now=30.0))
        self.assertIs(machine.state, IslandState.PEEK)
        self.assertEqual(machine.bar_kind, "brightness")
        self.assertIs(machine.advance(31.6), IslandState.EXPANDED)

        for conditions in (
            {"pad_active": True, "fullscreen": False},
            {"pad_active": False, "fullscreen": True},
            {"pad_active": False, "fullscreen": False,
             "hidden_by_rule": True},
            {"pad_active": False, "fullscreen": False,
             "hidden_by_user": True},
        ):
            blocked = IslandStateMachine()
            blocked.set_conditions(now=1.0, **conditions)
            self.assertFalse(blocked.request_bar_peek("volume", 50, now=2.0))
            self.assertIsNot(blocked.state, IslandState.PEEK)

        suppressed = IslandStateMachine()
        self.assertTrue(suppressed.request_bar_peek("volume", 50, now=5.0))
        suppressed.set_conditions(
            pad_active=True, fullscreen=False, now=5.1,
        )
        self.assertIs(suppressed.state, IslandState.COMPACT)
        self.assertIsNone(suppressed.peek_kind)

        minimal = IslandStateMachine(idle_style="minimal")
        self.assertTrue(minimal.request_bar_peek("volume", 10, now=1.0))
        self.assertIs(minimal.advance(2.6), IslandState.MINIMAL)

    def test_window_bars_use_clock_source_extension_and_suppression(self):
        source = _FakeVolumeSource(62, muted=True)
        window = self._window(source)
        self.assertEqual(
            window._volume_job(), {"volume": 62, "muted": True},
        )
        window._volume_changed(62, True)
        self.assertIs(window.machine.state, IslandState.PEEK)
        self.assertEqual(window.machine.peek_kind, "bar")
        self.assertEqual(window.machine.bar_kind, "volume")
        self.assertEqual(window.machine.bar_value, 62)
        self.assertTrue(window.machine.bar_muted)
        self.now += 1.59
        window.controller._advance()
        self.assertIs(window.machine.state, IslandState.PEEK)
        self.now += 0.01
        window.controller._advance()
        self.assertIs(window.machine.state, IslandState.COMPACT)

        # Repeated changes extend the deadline.
        self.now = 200.0
        window._volume_changed(30, False)
        self.now = 201.0
        window._volume_changed(40, False)
        self.assertEqual(window.machine.bar_value, 40)
        self.now = 202.59
        window.controller._advance()
        self.assertIs(window.machine.state, IslandState.PEEK)
        self.now = 202.6
        window.controller._advance()
        self.assertIs(window.machine.state, IslandState.COMPACT)

        # Return to the state before the bar (expanded).
        window.controller.click()
        self.assertIs(window.machine.state, IslandState.EXPANDED)
        self.now = 300.0
        window._volume_changed(50, False)
        self.assertIs(window.machine.state, IslandState.PEEK)
        self.now = 301.6
        window.controller._advance()
        self.assertIs(window.machine.state, IslandState.EXPANDED)
        window.controller.click()

        # Suppression while hidden for fullscreen, app rule, user and pad.
        window.controller.set_conditions(pad_active=True, fullscreen=False)
        window._volume_changed(90, False)
        self.assertIsNot(window.machine.state, IslandState.PEEK)
        window.controller.set_conditions(
            pad_active=False, fullscreen=False, hidden_by_rule=True,
        )
        window._volume_changed(90, False)
        self.assertIsNot(window.machine.state, IslandState.PEEK)
        window.controller.set_conditions(
            pad_active=False, fullscreen=False, hidden_by_rule=False,
            hidden_by_user=True,
        )
        window._volume_changed(90, False)
        self.assertIsNot(window.machine.state, IslandState.PEEK)
        window.controller.set_conditions(
            pad_active=False, fullscreen=False, hidden_by_user=False,
        )
        window.controller.set_conditions(pad_active=False, fullscreen=True)
        window._volume_changed(90, False)
        self.assertIsNot(window.machine.state, IslandState.PEEK)
        window.controller.set_conditions(pad_active=False, fullscreen=False)
        self.assertIs(window.machine.state, IslandState.COMPACT)

    def test_window_bar_settings_and_brightness_absent(self):
        window = self._window()
        self.settings.set("island_bar_volume", False)
        window._volume_changed(50, False)
        self.assertIsNot(window.machine.state, IslandState.PEEK)
        self.settings.set("island_bar_volume", True)
        window._volume_changed(50, False)
        self.assertIs(window.machine.state, IslandState.PEEK)
        window.machine.advance(100.0 + 1.6)

        self.settings.set("island_bar_brightness", False)
        window._brightness_sample(80)
        self.assertIsNot(window.machine.state, IslandState.PEEK)
        window._brightness_sample(50)
        self.assertIsNot(window.machine.state, IslandState.PEEK)
        self.settings.set("island_bar_brightness", True)
        window._brightness_sample(60)
        self.assertIs(window.machine.state, IslandState.PEEK)
        self.assertEqual(window.machine.bar_kind, "brightness")
        self.assertEqual(window.machine.bar_value, 60)
        self.now += 1.6
        window.controller._advance()
        self.assertIs(window.machine.state, IslandState.COMPACT)

        unavailable = self._window()
        unavailable._brightness_sample(None)
        self.assertFalse(unavailable.brightness_available)
        unavailable._show_bar("brightness", 70)
        self.assertIsNot(unavailable.machine.state, IslandState.PEEK)

        page = IslandPage(
            _FakeSettings(), self.theme, brightness_reader=lambda: None,
        )
        self.addCleanup(page.close)
        self.assertFalse(page.preview_stage.brightness_available)
        self.assertFalse(page.preview_stage.brightness_label.isHidden())
        self.assertEqual(
            page.preview_stage.brightness_label.text(),
            "Brightness is not available on this display",
        )
        available = IslandPage(
            _FakeSettings(), self.theme, brightness_reader=lambda: 80,
        )
        self.addCleanup(available.close)
        self.assertTrue(available.preview_stage.brightness_available)
        self.assertTrue(available.preview_stage.brightness_label.isHidden())

    def test_native_volume_source_is_read_only(self):
        backend = _FakeBackend()
        source = NativeVolumeSource(backend)
        self.assertEqual(source.read(), VolumeSample(62, True))
        self.assertEqual(backend.mutations, [])
        backend.volume = None
        self.assertIsNone(source.read())
        backend.volume = 101
        self.assertEqual(source.read().volume, 100)

    def test_brightness_wrapper_uses_fake_runner(self):
        ok = _FakeRunner(SimpleNamespace(returncode=0, stdout="80\r\n"))
        self.assertEqual(read_brightness(ok, platform="win32"), 80)
        bad = _FakeRunner(SimpleNamespace(returncode=1, stdout="80"))
        self.assertIsNone(read_brightness(bad, platform="win32"))
        failed = _FakeRunner(error=OSError("no powershell"))
        self.assertIsNone(read_brightness(failed, platform="win32"))
        skipped = _FakeRunner(SimpleNamespace(returncode=0, stdout="80"))
        self.assertIsNone(read_brightness(skipped, platform="linux"))
        self.assertEqual(skipped.calls, [])
        self.assertTrue(brightness_available(
            lambda: read_brightness(ok, platform="win32"),
        ))
        self.assertFalse(brightness_available(lambda: None))

    def test_volume_listener_event_shows_bar_immediately(self):
        source = _ListenerVolumeSource(62, False)
        window = self._window(source)
        self.assertEqual(source.started, 1)
        self.assertIsNotNone(source.listener)
        # Core Audio raises the callback on its own thread; the window must
        # marshal it to the UI thread rather than touching widgets there.
        emitter = threading.Thread(
            target=lambda: source.listener(57, True), daemon=True,
        )
        emitter.start()
        emitter.join(2.0)
        self.assertFalse(emitter.is_alive())
        self.assertIs(window.machine.state, IslandState.COMPACT)
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            self.app.processEvents()
            if (
                window.machine.state is IslandState.PEEK
                and window.machine.bar_value == 57
            ):
                break
            time.sleep(0.01)
        self.assertIs(window.machine.state, IslandState.PEEK)
        self.assertEqual(window.machine.peek_kind, "bar")
        self.assertEqual(window.machine.bar_kind, "volume")
        self.assertEqual(window.machine.bar_value, 57)
        self.assertTrue(window.machine.bar_muted)
        # A repeated callback at the same value does not restart the bar.
        self.now += 1.0
        source.listener(57, True)
        window.controller._advance()
        self.assertIs(window.machine.state, IslandState.PEEK)
        self.app.processEvents()
        self.now += 0.6
        window.controller._advance()
        self.assertIs(window.machine.state, IslandState.COMPACT)
        window.close()
        self.assertEqual(source.stopped, 1)


class M333VolumeWatcherTests(unittest.TestCase):
    def _watcher(self, endpoint, events):
        return AudioVolumeWatcher(
            lambda volume, muted: events.append((volume, muted)),
            endpoint_factory=lambda: endpoint,
            callback_factory=lambda handler: _FakeEndpointCallback(handler),
            com_setup=lambda: None,
            platform="win32",
        )

    def test_volume_watcher_registers_notifies_and_unregisters(self):
        endpoint = _FakeEndpoint()
        events = []
        watcher = self._watcher(endpoint, events)
        self.assertTrue(watcher.start())
        self.assertTrue(watcher.wait_ready(2.0))
        self.assertEqual(endpoint.registered, 1)
        self.assertIsNotNone(endpoint.callback)
        endpoint.callback.on_notify(0.62, 1)
        self.assertEqual(events, [(62, True)])
        endpoint.callback.on_notify(0.0, 0)
        endpoint.callback.on_notify(1.0, 1)
        self.assertEqual(events[-2:], [(0, False), (100, True)])
        watcher.stop()
        self.assertEqual(endpoint.unregistered, 1)
        self.assertIsNone(endpoint.callback)
        watcher.stop()
        self.assertEqual(endpoint.unregistered, 1)

    def test_volume_notification_normalisation_and_failures_are_silent(self):
        self.assertIsNone(normalize_volume_notification(True, False))
        self.assertIsNone(normalize_volume_notification("0.5", False))
        self.assertIsNone(normalize_volume_notification(float("nan"), False))
        self.assertEqual(normalize_volume_notification(-1.0, 1), (0, True))
        self.assertEqual(normalize_volume_notification(2.0, 0), (100, False))
        events = []
        watcher = self._watcher(_FakeEndpoint(), events)
        watcher._notify(0.626, 0)
        watcher._notify(True, True)
        self.assertEqual(events, [(63, False)])
        endpoint = _FakeEndpoint(fail_register=True)
        failing = self._watcher(endpoint, events)
        self.assertTrue(failing.start())
        self.assertFalse(failing.wait_ready(2.0))
        failing.stop()
        missing = AudioVolumeWatcher(
            lambda *_args: None,
            endpoint_factory=lambda: (_ for _ in ()).throw(OSError("boom")),
            com_setup=lambda: None,
            platform="win32",
        )
        self.assertTrue(missing.start())
        self.assertFalse(missing.wait_ready(2.0))
        missing.stop()
        offline = AudioVolumeWatcher(
            lambda *_args: None, platform="linux",
        )
        self.assertTrue(offline.start())
        self.assertFalse(offline.wait_ready(2.0))
        offline.stop()

    def test_native_volume_source_binds_and_stops_event_listener(self):
        created = []

        class FakeWatcher:
            def __init__(self, handler):
                self.handler = handler
                self.started = False
                self.stopped = False
                self.waited = []
                created.append(self)

            def start(self):
                self.started = True
                return True

            def wait_ready(self, timeout=2.0):
                self.waited.append(timeout)
                return True

            def stop(self):
                self.stopped = True

        source = NativeVolumeSource(
            _FakeBackend(), watcher_factory=FakeWatcher,
        )
        received = []
        self.assertTrue(source.start_listener(
            lambda volume, muted: received.append((volume, muted)),
        ))
        self.assertEqual(len(created), 1)
        self.assertTrue(created[0].started)
        self.assertEqual(created[0].waited, [2.0])
        created[0].handler(58, True)
        self.assertEqual(received, [(58, True)])
        source.stop_listener()
        self.assertTrue(created[0].stopped)
        self.assertIsNone(source._listener)


class M333PickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.library = LookLibrary(
            Path(__file__).resolve().parents[1] / "padstudio/data/looks",
            root / "looks",
        )
        self.theme = ThemeManager(self.library)
        self.theme.apply("midnight")

    def test_picker_apply_match_colours_and_undo_with_fake_store(self):
        settings = _FakeSettings()
        page = IslandPage(
            settings, self.theme, brightness_reader=lambda: 80,
        )
        self.addCleanup(page.close)
        page.show()
        self.app.processEvents()
        self.assertEqual(len(page.style_tiles), 10)
        self.assertTrue(page.style_tiles["float"].isChecked())
        self.assertFalse(page.style_tiles["cards"].isChecked())

        # Picking a tile applies at once and keeps the chosen look.
        page.style_tiles["cards"].click()
        self.assertEqual(settings.get("island_style"), "cards")
        self.assertEqual(page.preview_stage.island_view.spec.id, "cards")
        self.assertTrue(page.style_tiles["cards"].isChecked())
        self.assertFalse(page.style_tiles["float"].isChecked())
        self.assertEqual(settings.get("look_id"), "midnight")
        self.assertTrue(page.toast.undo_button.isVisible())

        page.toast.undo_button.click()
        self.assertEqual(settings.get("island_style"), "float")
        self.assertEqual(page.preview_stage.island_view.spec.id, "float")
        self.assertTrue(page.style_tiles["float"].isChecked())
        self.assertFalse(page.style_tiles["cards"].isChecked())

        # Match colours applies only the suggested look, never the style.
        page.style_tiles["paper"].click()
        page.match_colours_button.click()
        self.assertEqual(settings.get("island_style"), "paper")
        self.assertEqual(settings.get("look_id"), "paper")
        self.assertEqual(self.theme.theme.id, "paper")
        self.assertEqual(page.preview_stage.island_view.spec.id, "paper")

        page.style_tiles["neon"].click()
        self.assertEqual(settings.get("island_style"), "neon")
        self.assertEqual(settings.get("look_id"), "paper")
        self.assertGreater(settings.saved, 0)

        # Undo returns the previous style (including an unknown legacy value).
        legacy = _FakeSettings({"island_style": "legacy"})
        legacy_page = IslandPage(
            legacy, self.theme, brightness_reader=lambda: 80,
        )
        self.addCleanup(legacy_page.close)
        legacy_page.show()
        self.app.processEvents()
        self.assertFalse(any(t.isChecked() for t in legacy_page.style_tiles.values()))
        legacy_page._select_float()
        self.assertEqual(legacy.get("island_style"), "float")
        self.assertTrue(legacy_page.style_tiles["float"].isChecked())
        self.assertTrue(legacy_page.toast.undo_button.isVisible())
        legacy_page.toast.undo_button.click()
        self.assertEqual(legacy.get("island_style"), "legacy")
        self.assertFalse(legacy_page.style_tiles["float"].isChecked())

    def test_every_style_has_a_tile_and_preview_state_switcher(self):
        settings = _FakeSettings()
        page = IslandPage(
            settings, self.theme, brightness_reader=lambda: 80,
        )
        self.addCleanup(page.close)
        self.assertEqual(list(page.style_tiles), list(STYLE_IDS))
        self.assertEqual(
            page.preview_stage._mode_order,
            ("resting", "volume", "brightness", "open"),
        )
        self.assertEqual(
            [button.text() for button in page.preview_stage.state_control.buttons],
            ["Resting", "Volume", "Brightness", "Open"],
        )
        page.preview_stage.set_mode("volume")
        self.assertEqual(page.preview_stage.mode, "volume")
        self.assertIs(
            page.preview_stage.island_view._state, IslandState.PEEK,
        )
        self.assertEqual(
            page.preview_stage.island_view._bar_kind, "volume",
        )
        page.preview_stage.set_mode("brightness")
        self.assertEqual(
            page.preview_stage.island_view._bar_kind, "brightness",
        )
        page.preview_stage.set_mode("resting")
        page.preview_stage._toggle_demo()
        page.preview_stage.set_page_visible(True)
        modes = []
        for _ in range(4):
            modes.append(page.preview_stage.mode)
            page.preview_stage._advance_demo()
        self.assertEqual(modes, ["resting", "volume", "brightness", "open"])

    def test_unknown_style_in_window_falls_back_to_float(self):
        settings = SettingsStore(
            Path(self.temporary.name) / "unknown.json",
        )
        settings.set("island_style", "nonsense")
        settings.set("ui_reduce_motion", "on")
        window = IslandWindow(
            theme_manager=self.theme,
            settings=settings,
            style_applier=lambda _window: False,
            brightness_reader=lambda: 80,
            volume_source=_FakeVolumeSource(),
        )
        self.addCleanup(window.close)
        self.assertEqual(window.surface.style_id, "float")
        self.assertEqual(window.surface.spec.id, "float")
        self.assertEqual(window.view.spec.id, "float")


if __name__ == "__main__":
    unittest.main()
