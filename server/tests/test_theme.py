import json
import random
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from padstudio.core.settings import DEFAULTS, SettingsStore, migrate_settings
from padstudio.core.theme.colors import (
    adjust_for_contrast, contrast_ratio, darken, format_hex,
    lighten, mix, parse_hex, relative_luminance,
)
from padstudio.core.theme.generate import generate_from_accent
from padstudio.core.theme.library import LookLibrary
from padstudio.core.theme.model import Overrides
from padstudio.core.theme.qss import build_qss
from padstudio.core.theme.shape import roundness_to_shape
from padstudio.core.theme.validate import validate


class ThemeColorTests(unittest.TestCase):
    def test_hex_parsing_and_formatting(self):
        self.assertEqual(parse_hex("#ABC"), (170, 187, 204))
        self.assertEqual(parse_hex("#aBcDeF"), (171, 205, 239))
        self.assertIsNone(parse_hex("ABC"))
        self.assertIsNone(parse_hex("#abcd"))
        self.assertEqual(format_hex("#ABC"), "#aabbcc")

    def test_known_contrast_ratios(self):
        self.assertAlmostEqual(contrast_ratio("#000000", "#ffffff"), 21.0, places=2)
        ratio = contrast_ratio("#767676", "#ffffff")
        self.assertGreater(ratio, 4.5)
        self.assertLess(ratio, 4.6)

    def test_mix_and_lightness_moves(self):
        self.assertEqual(mix("#000000", "#ffffff", 0.5), "#808080")
        original = "#777777"
        light = lighten(original, 0.1)
        dark = darken(original, 0.1)
        self.assertNotEqual(light, original)
        self.assertNotEqual(dark, original)
        self.assertGreater(relative_luminance(light), relative_luminance(original))
        self.assertLess(relative_luminance(dark), relative_luminance(original))

    def test_adjust_reaches_target_or_returns_none(self):
        adjusted = adjust_for_contrast("#777777", "#ffffff", 4.5)
        self.assertIsNotNone(adjusted)
        self.assertGreaterEqual(contrast_ratio(adjusted, "#ffffff"), 4.5)
        impossible = adjust_for_contrast("#777777", "#777777", 21.0)
        self.assertIsNone(impossible)


class ThemeLibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.builtin = root / "looks"
        self.builtin.mkdir()
        self.custom = root / "custom"
        for source in (
            Path(__file__).resolve().parents[1]
            / "padstudio" / "data" / "looks"
        ).glob("*.json"):
            (self.builtin / source.name).write_text(
                source.read_text(encoding="utf-8"), encoding="utf-8"
            )
        self.library = LookLibrary(self.builtin, self.custom)

    def tearDown(self):
        self.temp.cleanup()

    def test_all_eight_builtin_looks_load_and_validate(self):
        names = {
            "midnight", "frost", "amber-glass", "paper",
            "terminal", "aurora", "mocha", "contrast",
        }
        self.assertEqual({look.id for look in self.library.list()}, names)
        for look in names:
            resolved = self.library.resolve(look)
            result = validate(resolved)
            self.assertFalse(result.rejected, (look, result.message))

    def test_roundness_table(self):
        shape = roundness_to_shape(0.7)
        self.assertEqual(
            (shape.small, shape.medium, shape.large, shape.island),
            (8, 10, 12, 24),
        )

    def test_resolve_with_each_override(self):
        base = self.library.resolve("midnight")
        resolved = self.library.resolve(
            "midnight",
            Overrides(accent="#7fb8f5", material="glass", roundness=0.25),
        )
        self.assertTrue(parse_hex(resolved.colors["accent"]) is not None)
        self.assertEqual(resolved.material, "glass")
        self.assertEqual(resolved.roundness, 0.25)
        self.assertGreater(resolved.shape.medium, 0)
        self.assertEqual(base.id, "midnight")

    def test_import_export_round_trip_and_caps(self):
        midnight = self.library.load("midnight")
        export = Path(self.temp.name) / "export.json"
        self.library.export_file("midnight", export)
        imported = self.library.import_file(export)
        self.assertIsNotNone(imported.theme)
        self.assertEqual(imported.theme.colors, midnight.colors)

        invalid_numbers = json.loads(
            (self.builtin / "midnight.json").read_text(encoding="utf-8"),
        )
        invalid_numbers["blur"] = "not-a-number"
        invalid_numbers["noise"] = "not-a-number"
        invalid = Path(self.temp.name) / "invalid-numbers.json"
        invalid.write_text(json.dumps(invalid_numbers), encoding="utf-8")
        clamped = self.library.import_file(invalid)
        self.assertIsNotNone(clamped.theme, clamped.error)
        self.assertEqual(clamped.theme.blur, 24)
        self.assertEqual(clamped.theme.noise, 0.03)

        huge = Path(self.temp.name) / "huge.json"
        huge.write_text("x" * (64 * 1024 + 1), encoding="utf-8")
        self.assertIn("64 KB", self.library.import_file(huge).error)

        url = Path(self.temp.name) / "url.json"
        url.write_text(json.dumps({
            "id": "bad-url", "name": "Bad",
            "mode": "dark", "colors": {"url": "https://example.com"},
        }), encoding="utf-8")
        self.assertIn("URLs", self.library.import_file(url).error)

    def test_generated_themes_pass_validation_for_random_accents(self):
        randomizer = random.Random(271828)
        for mode in ("dark", "light"):
            for _ in range(100):
                accent = "#{:02x}{:02x}{:02x}".format(
                    *(randomizer.randrange(256) for _ in range(3))
                )
                theme = generate_from_accent(accent, mode=mode)
                result = validate(theme)
                self.assertFalse(result.rejected, (accent, mode, result.message))
                self.assertNotIn("{role", build_qss(result.theme))

    def test_save_and_delete_custom_look(self):
        theme = self.library.resolve("midnight")
        saved = self.library.save_custom(theme, "My Midnight")
        self.assertTrue(saved.id.startswith("custom-"))
        self.assertIsNotNone(self.library.load(saved.id))
        self.assertTrue(self.library.delete_custom(saved.id))
        self.assertIsNone(self.library.load(saved.id))

    def test_corrupt_custom_look_is_skipped_with_one_log_line(self):
        (self.custom / "custom-broken.json").write_text(
            "{", encoding="utf-8",
        )
        with self.assertLogs("padstudio.core.theme.library", level="WARNING") as logs:
            looks = self.library.list()
        self.assertEqual(len(logs.output), 1)
        self.assertNotIn("custom-broken", {look.id for look in looks})

    def test_import_collision_gets_numeric_suffix(self):
        midnight = self.library.load("midnight")
        source = Path(self.temp.name) / "midnight-copy.json"
        source.write_text(json.dumps({
            "schema": 1,
            "id": "midnight",
            "name": "Midnight copy",
            "mode": "dark",
            "colors": dict(midnight.colors),
        }), encoding="utf-8")
        imported = self.library.import_file(source)
        self.assertIsNotNone(imported.theme)
        self.assertTrue(imported.theme.id.startswith("midnight-"))


class ThemeValidationTests(unittest.TestCase):
    def setUp(self):
        directory = Path(__file__).resolve().parents[1] / "padstudio" / "data" / "looks"
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        builtin = root / "looks"
        builtin.mkdir()
        for source in directory.glob("*.json"):
            (builtin / source.name).write_text(
                source.read_text(encoding="utf-8"), encoding="utf-8"
            )
        self.temp = temp
        self.library = LookLibrary(builtin, root / "custom")

    def tearDown(self):
        self.temp.cleanup()

    def test_validator_pass_fix_and_reject_rules(self):
        theme = self.library.resolve("midnight")
        self.assertFalse(validate(theme).rejected)

        low_line = replace(
            theme,
            colors=dict(theme.colors, line="#131419"),
        )
        fixed_line = validate(low_line)
        self.assertFalse(fixed_line.rejected)
        self.assertTrue(any(issue.rule == "V7" for issue in fixed_line.issues))

        malformed = replace(theme, colors=dict(theme.colors, text="bad"))
        rejected = validate(malformed)
        self.assertTrue(rejected.rejected)
        self.assertIn("text", rejected.message)

    def test_roundness_and_glass_rules_auto_fix(self):
        theme = self.library.resolve("midnight")
        fixed = validate(replace(
            theme,
            roundness=2.0,
            glass_opacity=0.5,
        ))
        self.assertFalse(fixed.rejected)
        self.assertEqual(fixed.theme.roundness, 1.0)
        self.assertEqual(fixed.theme.glass_opacity, 0.72)

    def test_mode_material_and_type_scale_validation(self):
        theme = self.library.resolve("midnight")
        rejected = validate(replace(theme, mode="sepia"))
        self.assertTrue(rejected.rejected)
        accepted = validate(replace(theme, material="acrylic"))
        self.assertFalse(accepted.rejected)

    def test_blur_and_noise_are_clamped_by_v15(self):
        theme = self.library.resolve("midnight")
        result = validate(replace(theme, blur=60, noise=-0.1))
        self.assertFalse(result.rejected)
        self.assertEqual(result.theme.blur, 48)
        self.assertEqual(result.theme.noise, 0)
        self.assertEqual(
            {issue.rule for issue in result.issues},
            {"V15"},
        )


class ThemeSettingsTests(unittest.TestCase):
    def test_migration_runs_twice_with_same_result(self):
        old = {"island_position": "top_left", "settings_version": 1}
        once = migrate_settings(old)
        twice = migrate_settings(once)
        self.assertEqual(once, twice)
        self.assertEqual(twice["settings_version"], 3)
        self.assertEqual(twice["look_id"], "midnight")
        self.assertEqual(twice["island_blur"], "off")
        self.assertTrue(twice["island_smart_glass"])

    def test_corrupt_settings_fall_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text("{", encoding="utf-8")
            store = SettingsStore(path)
            self.assertEqual(store.get("look_id"), "midnight")
            self.assertEqual(store.get("settings_version"), 3)
            self.assertEqual(store.load(), migrate_settings(store.load()))
