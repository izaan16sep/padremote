from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from padserver import config
from padstudio.core.catalog import ToolCatalog
from padstudio.core.runner import RunResult
from padstudio.core.winget import (
    WingetInstaller, install_command, install_command_text,
)
from padstudio.ui.pages.tools import ToolsPage
from padstudio.ui.services.install_worker import InstallConfirmDialog
from padstudio.ui.theme_manager import ThemeManager
from padstudio.core.theme.library import LookLibrary


ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "padstudio" / "data" / "tools.json"


class FakeProcess:
    def __init__(self, code=0, timeout=False) -> None:
        self.code = code
        self.timeout = timeout
        self.killed = False
        self.wait_timeouts: list[float] = []

    def wait(self, timeout=None):
        self.wait_timeouts.append(timeout)
        if self.timeout:
            raise subprocess.TimeoutExpired(["winget"], timeout)
        return self.code

    def kill(self):
        self.killed = True


class FakeRunner:
    def __init__(self, show_code=0, install_code=0, install_timeout=False) -> None:
        self.show_code = show_code
        self.install_code = install_code
        self.install_timeout = install_timeout
        self.events: list = []
        self.proc = FakeProcess(install_code, install_timeout)

    def run(self, argv, timeout=20.0):
        self.events.append(("run", threading.get_ident(), list(argv), timeout))
        if list(argv[:2]) == ["winget", "show"]:
            return RunResult(tuple(argv), self.show_code, "Rainmeter 5.0", "not found")
        return RunResult(tuple(argv), 0, "", "")

    def start_streaming(self, argv, timeout, output_callback):
        self.events.append(("stream", threading.get_ident(), list(argv), timeout))
        output_callback("Downloading installer...")
        output_callback("Installing package...")
        return self.proc


class FakeToolManager:
    def __init__(self, installed=None, running=None) -> None:
        self.installed = set(installed or [])
        self.running = set(running or [])
        self.calls: list[tuple[str, str]] = []

    def detect(self, tool_id: str) -> bool:
        return tool_id in self.installed

    def is_running(self, tool_id: str) -> bool:
        return tool_id in self.running

    def start(self, tool_id: str):
        self.calls.append(("start", tool_id))
        if tool_id not in self.installed:
            return False, "executable was not detected as installed"
        self.running.add(tool_id)
        return True, f"Started {tool_id}"

    def stop(self, tool_id: str):
        self.calls.append(("stop", tool_id))
        if tool_id not in self.running:
            return False, "Tool was not started by padstudio"
        self.running.discard(tool_id)
        return True, f"Stopped {tool_id}"


def make_page(app, tmp: Path, *, tool_manager=None, status_probe=None, winget=None,
              confirm_install=None, catalog_items=None):
    settings_path = tmp / "settings.json"
    from padstudio.core.settings import SettingsStore
    settings = SettingsStore(settings_path)
    manager = ThemeManager(LookLibrary(ROOT / "padstudio" / "data" / "looks", tmp / "looks"))
    manager.attach(app)
    manager.apply("midnight")
    items = catalog_items or ToolCatalog(CATALOG_PATH).load()
    if status_probe is None:
        status_probe = lambda ids: {
            tid: {"installed": tid in (tool_manager.installed if tool_manager else set()),
                  "running": tid in (tool_manager.running if tool_manager else set())}
            for tid in ids
        }
    return ToolsPage(
        settings, manager,
        tool_manager=tool_manager, winget=winget,
        catalog_items=items, status_probe=status_probe,
        confirm_install=confirm_install,
    )


class ToolsPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self) -> None:
        self._previous_palette = self.app.palette()
        self._previous_stylesheet = self.app.styleSheet()
        self._previous_theme_manager = ThemeManager._instance
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)

    def tearDown(self) -> None:
        self.app.setPalette(self._previous_palette)
        self.app.setStyleSheet(self._previous_stylesheet)
        ThemeManager._instance = self._previous_theme_manager
        self.app.processEvents()
        self._temp.cleanup()

    def test_refresh_cadence_visible_only_and_immediate_after_action(self) -> None:
        tools = FakeToolManager(installed={"rainmeter"})
        page = make_page(self.app, self.tmp, tool_manager=tools)
        self.assertEqual(page.refresh_timer.interval(), 5000)
        self.assertFalse(page.refresh_timer.isActive())
        page.on_show()
        self.assertTrue(page.refresh_timer.isActive())
        self.assertEqual(page.refresh_timer.interval(), 5000)
        self.assertTrue(page.wait_for_refresh(self.app))
        self.assertGreaterEqual(page.refresh_count, 1)
        count_before_tick = page.refresh_count
        page.refresh_timer.timeout.emit()
        self.assertTrue(page.wait_for_refresh(self.app))
        self.assertEqual(page.refresh_count, count_before_tick + 1)
        page.on_hide()
        self.assertFalse(page.refresh_timer.isActive())

        # Immediate refresh after action (no 5 s wait).
        tools.installed.add("yasb")
        page.set_tool_status("yasb", "installed")
        before_action = page.refresh_count
        page._on_card_action("yasb", "start")
        self.assertTrue(page.wait_for_refresh(self.app))
        self.assertEqual(page.action_count, 1)
        self.assertGreaterEqual(page.refresh_count, before_action + 1)
        self.assertEqual(page.slot_model.active["shell_bar"], "yasb")
        page.on_hide()
        page.close()

    def test_cards_grouping_collapsible_and_search_threshold(self) -> None:
        tools = FakeToolManager(installed={"rainmeter", "yasb"})
        page = make_page(self.app, self.tmp, tool_manager=tools)
        page.show()
        self.app.processEvents()
        self.assertFalse(page.search_field.isHidden())
        self.assertTrue(page.search_field.isVisible())
        self.assertFalse(page.available_collapsible.is_expanded())
        # Missing tools live under the collapsed Available to install group.
        page.set_tool_status("rainmeter", "installed")
        page.set_tool_status("yasb", "installed")
        rainmeter_card = page._cards["rainmeter"]
        ancestor = rainmeter_card.parentWidget()
        self.assertIsNotNone(ancestor)
        yasb_card = page._cards["yasb"]
        self.assertIsNotNone(yasb_card.parentWidget())
        missing_card = page._cards["zebar"]
        inside_available = False
        w = missing_card.parentWidget()
        while w is not None:
            if w is page.available_collapsible.content:
                inside_available = True
                break
            w = w.parentWidget()
        self.assertTrue(inside_available)

        # Search filters out non-matching cards inside the collapsed group.
        page.search_field.setText("rainmeter")
        self.app.processEvents()
        page.available_collapsible.set_expanded(True)
        self.app.processEvents()
        self.assertFalse(missing_card.isVisibleTo(page))
        self.assertTrue(rainmeter_card.isVisibleTo(page))
        page.search_field.clear()

        # Search hidden when 10 or fewer tools.
        small_items = ToolCatalog(CATALOG_PATH).load()[:10]
        small = make_page(self.app, self.tmp / "s", catalog_items=small_items)
        self.assertTrue(small.search_field.isHidden())
        self.assertEqual(len(small._cards), 10)

        # island_overlay handled sensibly (never a dead Start for missing).
        island_card = page._cards["padremote_island"]
        self.assertEqual(island_card.action_button.text(), "Open settings")
        requested = []
        page.open_settings_requested.connect(requested.append)
        island_card.action_button.click()
        self.assertEqual(requested, ["padremote_island"])
        page.close()
        small.close()

    def test_no_start_button_for_missing_tools_in_page_states(self) -> None:
        page = make_page(self.app, self.tmp)
        for card_id, card in page._cards.items():
            if card_id == "padremote_island":
                continue
            page.set_tool_status(card_id, "not_installed")
            self.assertEqual(card.action_id, "install")
            self.assertEqual(card.action_button.text(), "Install")
        page.close()

    def test_install_refuses_outside_catalogue_without_runner_calls(self) -> None:
        runner = FakeRunner()
        winget = WingetInstaller(runner)
        page = make_page(
            self.app, self.tmp, winget=winget,
            confirm_install=lambda _c, _t: True,
        )
        self.assertFalse(page.install_package("Evil.OutOfCatalogue"))
        self.assertFalse(page.install_package("../escape"))
        self.assertEqual(runner.events, [])
        ok, msg = winget.run_install_flow(
            "Other.Tool", lambda _l: None,
            catalog_items=ToolCatalog(CATALOG_PATH).load(), tool_name="Other",
        )
        self.assertFalse(ok)
        self.assertIn("Other", msg)
        self.assertIn("catalogue", msg)
        self.assertEqual(runner.events, [])
        page.close()

    def test_install_shows_exact_command_and_cancel_does_nothing(self) -> None:
        runner = FakeRunner()
        winget = WingetInstaller(runner)
        seen_commands = []
        page = make_page(
            self.app, self.tmp, winget=winget,
            confirm_install=lambda cmd, label: seen_commands.append(cmd) or False,
        )
        self.assertFalse(page.install_tool("rainmeter"))
        expected = install_command_text("Rainmeter.Rainmeter")
        self.assertEqual(seen_commands, [expected])
        self.assertEqual(runner.events, [])
        self.assertEqual(page.winget_log.text(), "Installation cancelled.")

        dialog = InstallConfirmDialog("Rainmeter", "Rainmeter.Rainmeter")
        self.assertEqual(dialog.command_label.text(), expected)
        self.assertIn("--id Rainmeter.Rainmeter -e", dialog.command_label.text())
        self.assertEqual(
            expected,
            subprocess.list2cmdline(install_command("Rainmeter.Rainmeter")),
        )
        dialog.close()
        page.close()

    def test_confirmed_install_worker_timeout_and_live_log_lines(self) -> None:
        runner = FakeRunner()
        winget = WingetInstaller(runner)
        ui_thread = threading.get_ident()
        page = make_page(
            self.app, self.tmp, winget=winget,
            confirm_install=lambda _c, _t: True,
        )
        self.assertTrue(page.install_tool("rainmeter"))
        deadline = time.monotonic() + 4.0
        while page.install_bridge.running and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        self.assertFalse(page.install_bridge.running)
        kinds = [event[0] for event in runner.events]
        self.assertEqual(kinds[:2], ["run", "stream"])
        self.assertNotEqual(runner.events[0][1], ui_thread)
        self.assertNotEqual(runner.events[1][1], ui_thread)
        self.assertEqual(runner.events[0][2], ["winget", "show", "--id", "Rainmeter.Rainmeter", "-e"])
        self.assertEqual(runner.events[1][2], install_command("Rainmeter.Rainmeter"))
        self.assertEqual(runner.events[1][3], 600.0)
        self.assertTrue(runner.proc.wait_timeouts and runner.proc.wait_timeouts[0] == 600.0)
        self.assertIn("Downloading installer...", page.winget_log.text())
        self.assertIn("Rainmeter", page.winget_log.text())
        page.close()

        # Timeout path kills process and reports timeout naming the tool.
        timeout_runner = FakeRunner(install_timeout=True)
        timeout_winget = WingetInstaller(timeout_runner)
        ok, message = timeout_winget.run_install_flow(
            "LivelyWallpaper.Lively", lambda _l: None,
            catalog_items=ToolCatalog(CATALOG_PATH).load(), tool_name="Lively Wallpaper",
            install_timeout=5.0,
        )
        self.assertFalse(ok)
        self.assertIn("Lively Wallpaper", message)
        self.assertIn("timed out", message)
        self.assertTrue(timeout_runner.proc.killed)

    def test_install_blocked_while_one_is_running(self) -> None:
        runner = FakeRunner()
        winget = WingetInstaller(runner)
        confirmations = []
        page = make_page(
            self.app, self.tmp, winget=winget,
            confirm_install=lambda cmd, label: confirmations.append((cmd, label)) or False,
        )
        page.install_bridge.running = True
        self.assertFalse(page.install_tool("rainmeter"))
        self.assertEqual(confirmations, [])
        self.assertEqual(runner.events, [])
        self.assertIn("Rainmeter", page.winget_log.text())
        page.install_bridge.running = False
        self.assertFalse(page.install_tool("rainmeter"))
        self.assertEqual(len(confirmations), 1)
        self.assertEqual(runner.events, [])
        page.close()

    def test_group_rebuild_keeps_card_ownership(self) -> None:
        tools = FakeToolManager(installed={"rainmeter"})
        page = make_page(self.app, self.tmp, tool_manager=tools)
        page.show()
        self.app.processEvents()
        original_cards = dict(page._cards)
        results = {
            tool_id: {
                "installed": tool_id == "rainmeter",
                "running": False,
                "error": "",
            }
            for tool_id in page._cards
        }
        page._apply_status(results)
        self.app.processEvents()
        self.assertIs(page._cards["rainmeter"], original_cards["rainmeter"])
        self.assertIs(page._cards["yasb"], original_cards["yasb"])
        self.assertTrue(original_cards["rainmeter"].isVisibleTo(page))
        self.assertFalse(original_cards["rainmeter"].note_label.isVisible())
        results["rainmeter"] = {
            "installed": False, "running": False,
            "error": "Rainmeter install folder missing",
        }
        page._apply_status(results)
        self.app.processEvents()
        self.assertIs(page._cards["rainmeter"], original_cards["rainmeter"])
        self.assertEqual(original_cards["rainmeter"].status_chip.status, "error")
        self.assertIn("Rainmeter", original_cards["rainmeter"].note_label.text())
        results["rainmeter"] = {"installed": True, "running": False, "error": ""}
        page._apply_status(results)
        self.assertEqual(original_cards["rainmeter"].note_label.text(), "")
        self.assertFalse(original_cards["rainmeter"].note_label.isVisible())
        page.close()

    def test_verify_failure_blocks_install_and_names_tool(self) -> None:
        runner = FakeRunner(show_code=1)
        winget = WingetInstaller(runner)
        ok, message = winget.run_install_flow(
            "Rainmeter.Rainmeter", lambda _l: None,
            catalog_items=ToolCatalog(CATALOG_PATH).load(), tool_name="Rainmeter",
        )
        self.assertFalse(ok)
        self.assertIn("Rainmeter", message)
        self.assertEqual([e[0] for e in runner.events], ["run"])

    def test_plain_errors_name_tool_and_legacy_controls_reachable(self) -> None:
        tools = FakeToolManager(installed={"rainmeter"})
        page = make_page(self.app, self.tmp, tool_manager=tools)
        page.show()
        self.app.processEvents()
        # Legacy winget row reachable and wired.
        self.assertTrue(page.winget_package.isVisible())
        self.assertTrue(page.winget_package.isEditable())
        self.assertEqual(page.winget_package.count(), 5)
        page.winget_package.setCurrentText("LivelyWallpaper.Lively")
        with patch.object(page, "install_package", return_value=True) as mocked:
            page.winget_install.click()
            mocked.assert_called_once_with("LivelyWallpaper.Lively")

        # Failing start reports plain error naming Rainmeter and refreshes.
        broken = FakeToolManager(installed={"rainmeter"})
        broken.start = lambda tid: (False, "system policy blocked it")  # type: ignore[method-assign]
        page.tool_manager = broken
        page.set_tool_status("rainmeter", "installed")
        page._on_card_action("rainmeter", "start")
        self.assertTrue(page.wait_for_refresh(self.app))
        self.assertTrue(page.feedback_label.isVisible())
        self.assertIn("Rainmeter", page.feedback_label.text())
        self.assertIn("system policy blocked it", page.feedback_label.text())
        page.close()

    def test_studio_window_uses_new_tools_page_and_stops_timer_on_leave(self) -> None:
        from padstudio.ui.app import StudioWindow

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with (
                patch.object(config, "SETTINGS_PATH", root / "settings.json"),
                patch.object(config, "NATIVE_SETTINGS_JOURNAL_PATH", root / "journal.json"),
            ):
                window = StudioWindow(initial_page="tools")
                tools = window.shell.navigate("tools")
                self.assertIsInstance(tools, ToolsPage)
                self.assertTrue(tools.refresh_timer.isActive())
                self.assertEqual(tools.refresh_timer.interval(), 5000)
                window.shell.navigate("looks")
                self.assertFalse(tools.refresh_timer.isActive())
                window.close()
                window.deleteLater()
                self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
