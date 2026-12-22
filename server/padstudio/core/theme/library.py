from __future__ import annotations

import json
import logging
import re
import secrets
from dataclasses import replace
from pathlib import Path
from typing import Iterable

from .model import Look, Overrides, Theme, ThemeMotion, ThemeThumb, ThemeType
from .shape import roundness_to_shape
from .validate import validate


_URL = re.compile(r"(?:https?://|(?:^|[/\\])[w.]{2,})", re.IGNORECASE)
_COLOR_VALUE = re.compile(r"#[0-9a-fA-F]{3,8}")
log = logging.getLogger(__name__)


class ImportResult:
    def __init__(self, theme: Theme | None = None, error: str = "") -> None:
        self.theme = theme
        self.error = error


class LookLibrary:
    def __init__(self, builtin_dir: Path, custom_dir: Path) -> None:
        self.builtin_dir = Path(builtin_dir)
        self.custom_dir = Path(custom_dir)
        self.custom_dir.mkdir(parents=True, exist_ok=True)

    def list(self) -> list[Look]:
        items = []
        for path in sorted(self.builtin_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                items.append(Look(
                    id=str(data["id"]),
                    name=str(data.get("name", data["id"])),
                    description=str(data.get("description", "")),
                    mode=str(data.get("mode", "dark")),
                ))
            except (
                OSError, json.JSONDecodeError, KeyError, TypeError, ValueError,
            ) as exc:
                log.warning("Skipping corrupt look file %s: %s", path.name, exc)
                continue
        for path in sorted(self.custom_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                items.append(Look(
                    id=str(data["id"]),
                    name=str(data.get("name", data["id"])),
                    description=str(data.get("description", "")),
                    mode=str(data.get("mode", "dark")),
                ))
            except (
                OSError, json.JSONDecodeError, KeyError, TypeError, ValueError,
            ) as exc:
                log.warning("Skipping corrupt look file %s: %s", path.name, exc)
                continue
        return items

    def load(self, look_id: str) -> Theme | None:
        for directory in (self.custom_dir, self.builtin_dir):
            path = directory / f"{look_id}.json"
            if path.exists():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    return self._theme_from_data(data)
                except (OSError, json.JSONDecodeError, KeyError, ValueError):
                    continue
        return None

    def resolve(self, look: Theme | Look | str, overrides: Overrides | None = None) -> Theme:
        if isinstance(look, str):
            loaded = self.load(look)
            if loaded is None:
                raise KeyError(look)
            look = loaded
        elif isinstance(look, Look):
            loaded = self.load(look.id)
            if loaded is None:
                raise KeyError(look.id)
            look = loaded
        overrides = overrides or Overrides()
        accent = overrides.accent or look.colors["accent"]
        material = overrides.material or look.material
        roundness = (
            look.roundness
            if overrides.roundness is None
            else max(0.0, min(1.0, float(overrides.roundness)))
        )
        resolved = replace(
            look,
            colors=dict(look.colors, accent=accent, glow=accent),
            material=material,
            roundness=roundness,
            shape=roundness_to_shape(roundness),
        )
        result = validate(resolved)
        if result.rejected:
            raise ValueError(result.message)
        return result.theme

    def save_custom(self, theme: Theme, name: str) -> Theme:
        if len(list(self.custom_dir.glob("*.json"))) >= 50:
            raise ValueError("The custom look limit is 50.")
        look_id = "custom-" + secrets.token_hex(6)
        saved = replace(theme, id=look_id, name=name)
        path = self.custom_dir / f"{look_id}.json"
        path.write_text(
            json.dumps(self._theme_data(saved), indent=2),
            encoding="utf-8",
        )
        return saved

    def delete_custom(self, look_id: str) -> bool:
        path = self.custom_dir / f"{look_id}.json"
        if not path.exists():
            return False
        path.unlink()
        return True

    def import_file(self, path: Path) -> ImportResult:
        path = Path(path)
        try:
            raw = path.read_bytes()
        except OSError as exc:
            return ImportResult(error=f"Could not read the look: {exc}")
        if len(raw) > 64 * 1024:
            return ImportResult(error="The look file is larger than 64 KB.")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return ImportResult(error="The look file is not valid JSON.")
        if not isinstance(data, dict):
            return ImportResult(error="The look file must contain a JSON object.")
        if _URL.search(raw.decode("utf-8", errors="ignore")):
            return ImportResult(error="Look files cannot contain URLs or paths.")
        colors = data.get("colors")
        if not isinstance(colors, dict) or len(colors) > 40:
            return ImportResult(error="The look contains too many colours.")
        if self._contains_url(data):
            return ImportResult(error="Look files cannot contain URLs or paths.")
        if len(list(self.custom_dir.glob("*.json"))) >= 50:
            return ImportResult(error="The custom look limit is 50.")
        theme = self._theme_from_data(data)
        result = validate(theme)
        if result.rejected:
            return ImportResult(error=result.message)
        look_id = str(data.get("id", "custom-import"))
        for candidate in (look_id, *(f"{look_id}-{number}" for number in range(2, 51))):
            if not (self.builtin_dir / f"{candidate}.json").exists() and not (
                self.custom_dir / f"{candidate}.json"
            ).exists():
                look_id = candidate
                break
        saved = replace(result.theme, id=look_id)
        target = self.custom_dir / f"{look_id}.json"
        target.write_text(
            json.dumps(self._theme_data(saved), indent=2),
            encoding="utf-8",
        )
        return ImportResult(theme=saved)

    def export_file(self, look_id: str, path: Path) -> Path:
        theme = self.load(look_id)
        if theme is None:
            raise KeyError(look_id)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self._theme_data(theme, resolved=True), indent=2),
            encoding="utf-8",
        )
        return path

    def _theme_from_data(self, data: dict) -> Theme:
        if data.get("schema", 1) != 1:
            raise ValueError("Unsupported look schema")
        midnight = None
        midnight_path = self.builtin_dir / "midnight.json"
        if midnight_path.exists():
            midnight = json.loads(midnight_path.read_text(encoding="utf-8"))
        base = midnight or self._midnight_fallback()
        merged = dict(base)
        merged.update(data)
        merged_colors = dict(base["colors"])
        supplied_colors = data.get("colors")
        if isinstance(supplied_colors, dict):
            merged_colors.update(supplied_colors)
        colors = {role: str(value) for role, value in merged_colors.items()}
        roundness = float(merged.get("roundness", base["roundness"]))
        theme_type = merged.get("type", base["type"])
        motion = merged.get("motion", base["motion"])
        thumb = merged.get("thumb", base["thumb"])
        return Theme(
            id=str(merged["id"]),
            name=str(merged.get("name", merged["id"])),
            mode=str(merged["mode"]),
            high_contrast=bool(merged.get("high_contrast", False)),
            colors=colors,
            material=str(merged.get("material", "solid")),
            glass_opacity=float(merged.get("glass_opacity", 0.78)),
            blur=merged.get("blur", 24),
            noise=merged.get("noise", 0.03),
            roundness=roundness,
            shape=roundness_to_shape(roundness),
            type=ThemeType(
                text_family=str(theme_type.get("text_family", "ui")),
                scale=float(theme_type.get("scale", 1.0)),
            ),
            motion=ThemeMotion(scale=float(motion.get("scale", 1.0))),
            density=str(merged.get("density", "normal")),
            accent_source=str(merged.get("accent_source", "fixed")),
            thumb=ThemeThumb(
                backdrop=tuple(str(value) for value in thumb["backdrop"]),
                pill=str(thumb["pill"]),
                tile=str(thumb["tile"]),
            ),
        )

    def _theme_data(self, theme: Theme, resolved: bool = False) -> dict:
        return {
            "schema": 1,
            "id": theme.id,
            "name": theme.name,
            "description": "",
            "mode": theme.mode,
            "high_contrast": theme.high_contrast,
            "colors": dict(theme.colors),
            "material": theme.material,
            "glass_opacity": theme.glass_opacity,
            "blur": theme.blur,
            "noise": theme.noise,
            "roundness": theme.roundness,
            "type": {
                "text_family": theme.type.text_family,
                "scale": theme.type.scale,
            },
            "motion": {"scale": theme.motion.scale},
            "density": theme.density,
            "accent_source": theme.accent_source,
            "thumb": {
                "backdrop": list(theme.thumb.backdrop),
                "pill": theme.thumb.pill,
                "tile": theme.thumb.tile,
            },
        }

    @staticmethod
    def _midnight_fallback() -> dict:
        return {
            "schema": 1,
            "id": "midnight",
            "name": "Midnight",
            "description": "OLED-dark, one accent.",
            "mode": "dark",
            "high_contrast": False,
            "colors": {
                "background": "#131419", "sidebar": "#0f1015",
                "surface": "#1a1c24", "raised": "#22252f",
                "inset": "#0f1015", "control": "#2a2d39",
                "line": "#2b2e3a", "text": "#e8eaf0",
                "muted": "#a3a8ba", "accent": "#f0c264",
                "on_accent": "#1f1606", "success": "#5fd68a",
                "warning": "#f0b45a", "danger": "#f08a8a",
                "island": "#0d1012", "on_island": "#e8eaf0",
                "island_muted": "#a3a8ba", "glow": "#f0c264",
            },
            "material": "solid",
            "glass_opacity": 0.78,
            "blur": 24,
            "noise": 0.03,
            "roundness": 0.7,
            "type": {"text_family": "ui", "scale": 1.0},
            "motion": {"scale": 1.0},
            "density": "normal",
            "accent_source": "fixed",
            "thumb": {
                "backdrop": ["#16181f", "#16181f"],
                "pill": "#08090c",
                "tile": "#262935",
            },
        }

    @staticmethod
    def _contains_url(value: object) -> bool:
        if isinstance(value, str):
            return bool(_URL.search(value))
        if isinstance(value, dict):
            return any(LookLibrary._contains_url(item) for item in value.values())
        if isinstance(value, list):
            return any(LookLibrary._contains_url(item) for item in value)
        return False
