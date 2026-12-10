"""M9 app catalog tests; file access and launching are isolated in temporary files/fakes."""

from __future__ import annotations

import asyncio
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from padserver import apps, control
from tests.media_fakes import FakeMediaProvider


class AppCatalogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.path = Path(self.temp_dir.name) / "PadRemote" / "apps.json"

    def write_apps(self, values) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(values), encoding="utf-8")

    def test_creates_three_harmless_examples_when_file_is_missing(self):
        catalog = apps.AppCatalog(self.path)

        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(len(saved), 3)
        self.assertEqual(
            {item["id"] for item in saved},
            {"notepad", "calculator", "website"},
        )
        self.assertEqual(
            catalog.list_apps(),
            [{"id": item["id"], "name": item["name"]} for item in saved],
        )

    def test_parses_valid_entries_and_hides_targets_from_phone_list(self):
        self.write_apps([
            {"id": "editor", "name": "Text Editor", "target": "notepad.exe"},
        ])
        catalog = apps.AppCatalog(self.path)

        self.assertEqual(
            catalog.list_apps(),
            [{"id": "editor", "name": "Text Editor"}],
        )

    def test_unknown_id_is_refused_and_logged(self):
        self.write_apps([
            {"id": "editor", "name": "Text Editor", "target": "notepad.exe"},
        ])
        catalog = apps.AppCatalog(self.path)

        with self.assertLogs("padserver.apps", level="WARNING") as logs:
            self.assertFalse(catalog.launch("not-configured"))

        self.assertIn("refused unknown app id", logs.output[0])

    def test_launch_uses_only_the_configured_target_without_a_shell(self):
        target = r"C:\Windows\System32\notepad.exe"
        self.write_apps([{"id": "editor", "name": "Text Editor", "target": target}])
        catalog = apps.AppCatalog(self.path)

        with mock.patch.object(apps.os, "startfile", create=True) as startfile:
            self.assertTrue(catalog.launch("editor"))

        startfile.assert_called_once_with(target)

    def test_file_changes_reload_and_invalid_edits_keep_last_valid_list(self):
        self.write_apps([{"id": "first", "name": "First", "target": "first.exe"}])
        catalog = apps.AppCatalog(self.path)
        self.assertIsNone(catalog.changed_apps())

        self.write_apps([{"id": "second", "name": "Second", "target": "second.exe"}])
        self.assertEqual(catalog.changed_apps(), [{"id": "second", "name": "Second"}])

        self.path.write_text("{", encoding="utf-8")
        with self.assertLogs("padserver.apps", level="ERROR"):
            self.assertIsNone(catalog.changed_apps())
        self.assertEqual(catalog.list_apps(), [{"id": "second", "name": "Second"}])


class AppDispatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_tcp_app_message_dispatches_only_the_configured_id(self):
        launched = threading.Event()

        class RecordingCatalog:
            app_id = None

            def list_apps(self):
                return []

            def changed_apps(self):
                return None

            def launch(self, app_id):
                self.app_id = app_id
                launched.set()
                return True

        catalog = RecordingCatalog()
        server = control.ControlServer(
            udp=None,
            media_provider=FakeMediaProvider(),
            app_catalog=catalog,
        )
        reader = asyncio.StreamReader()
        reader.feed_data(b'{"t":"app","id":"notepad","target":"cmd.exe"}\n')
        reader.feed_eof()
        writer = SimpleNamespace(
            write=mock.Mock(),
            drain=mock.AsyncMock(),
            close=mock.Mock(),
        )
        try:
            await server._pump(reader, control._Conn(writer, "127.0.0.1"))
            self.assertTrue(await asyncio.to_thread(launched.wait, 2))
            self.assertEqual(catalog.app_id, "notepad")
        finally:
            await server.close()

    async def test_dry_run_never_launches_an_app(self):
        class RecordingCatalog:
            launch_calls = []

            def list_apps(self):
                return []

            def changed_apps(self):
                return None

            def launch(self, app_id):
                self.launch_calls.append(app_id)

        catalog = RecordingCatalog()
        server = control.ControlServer(
            udp=None,
            dry_run=True,
            media_provider=FakeMediaProvider(),
            app_catalog=catalog,
        )
        try:
            server._start_app({"id": "notepad"})
            await asyncio.sleep(0)
            self.assertEqual(catalog.launch_calls, [])
        finally:
            await server.close()


if __name__ == "__main__":
    unittest.main()
