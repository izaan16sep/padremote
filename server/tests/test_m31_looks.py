import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication, QLabel
except ImportError:
    QApplication = None


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class LooksPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        from padstudio.core.settings import SettingsStore
        from padstudio.core.theme.library import LookLibrary
        from padstudio.ui.theme_manager import ThemeManager
        from padstudio.ui.pages.looks import LooksPage

        self.previous_palette = self.app.palette()
        self.previous_stylesheet = self.app.styleSheet()
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        builtin = Path(__file__).resolve().parents[1] / "padstudio" / "data" / "looks"
        self.library = LookLibrary(builtin, root / "custom")
        self.manager = ThemeManager(self.library)
        self.manager.attach(self.app)
        self.settings = SettingsStore(root / "settings.json")
        self.page = LooksPage(self.settings, self.manager)

    def tearDown(self):
        self.page.close()
        self.app.processEvents()
        self.temporary.cleanup()
        self.app.setPalette(self.previous_palette)
        self.app.setStyleSheet(self.previous_stylesheet)

    def test_each_builtin_look_applies_and_updates_settings(self):
        look_ids = (
            "midnight", "frost", "amber-glass", "paper",
            "terminal", "aurora", "mocha", "contrast",
        )
        for look_id in look_ids:
            with self.subTest(look_id=look_id):
                self.assertTrue(self.page.apply_look(look_id))
                self.assertEqual(self.manager.look_id, look_id)
                self.assertEqual(self.settings.get("look_id"), look_id)

    def test_undo_restores_the_prior_theme_and_saved_settings(self):
        self.assertTrue(self.page.apply_look("paper"))
        self.page._toast.undo_button.click()
        self.assertEqual(self.manager.look_id, "midnight")
        self.assertEqual(self.settings.get("look_id"), "midnight")

    def test_acrylic_is_available_with_an_explanation(self):
        acrylic = self.page.material.buttons[2]
        self.assertTrue(acrylic.isEnabled())
        self.assertIn("Software blur", acrylic.toolTip())
        acrylic.click()
        self.assertEqual(self.manager.theme.material, "acrylic")
        self.assertEqual(self.settings.get("look_material"), "acrylic")

    def test_custom_look_persists_and_corrupt_file_logs_once(self):
        saved = self.page.save_custom_look("My custom")
        self.assertIsNotNone(saved)
        self.assertEqual(self.settings.get("look_id"), saved.id)
        self.assertIsNotNone(self.library.load(saved.id))

        (self.library.custom_dir / "custom-broken.json").write_text(
            "{", encoding="utf-8",
        )
        with self.assertLogs("padstudio.core.theme.library", level="WARNING") as logs:
            self.page.refresh_looks()
        self.assertEqual(len(logs.output), 1)
        self.assertNotIn("custom-broken", self.page._cards)

    def test_rejected_import_keeps_current_theme_and_shows_message(self):
        source = Path(self.temporary.name) / "broken.json"
        source.write_text("{", encoding="utf-8")
        before = self.settings.get("look_id")

        self.assertFalse(self.page.import_look(source))

        self.assertEqual(self.manager.look_id, "midnight")
        self.assertEqual(self.settings.get("look_id"), before)
        messages = [
            label.text() for label in self.page.findChildren(QLabel)
            if label.text()
        ]
        self.assertTrue(any("not valid JSON" in message for message in messages))


if __name__ == "__main__":
    unittest.main()
