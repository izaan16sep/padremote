from __future__ import annotations

import colorsys

from .colors import (
    adjust_for_contrast, contrast_ratio, format_hex, parse_hex,
)
from .model import Theme, ThemeMotion, ThemeThumb, ThemeType
from .shape import roundness_to_shape


def generate_from_accent(accent: str, mode: str = "dark", name: str = "Custom") -> Theme:
    accent = format_hex(accent)
    rgb = parse_hex(accent)
    if rgb is None:
        raise ValueError("Invalid accent colour")
    if mode not in {"dark", "light"}:
        raise ValueError("mode must be dark or light")
    def safe_accent(candidate: str) -> str:
        for background in (
            "#131419" if mode == "dark" else "#e9eef5",
            "#1a1c24" if mode == "dark" else "#ffffff",
        ):
            if contrast_ratio(candidate, background) < 3.0:
                candidate = adjust_for_contrast(candidate, background, 3.0)
                if candidate is None:
                    return "#2f6fb3" if mode == "light" else "#f0c264"
                rgb = parse_hex(accent)
                candidate_rgb = parse_hex(candidate)
                if rgb is not None and candidate_rgb is not None:
                    original_hsl = colorsys.rgb_to_hls(
                        *(channel / 255.0 for channel in rgb)
                    )
                    candidate_hsl = colorsys.rgb_to_hls(
                        *(channel / 255.0 for channel in candidate_rgb)
                    )
                    if abs(original_hsl[1] - candidate_hsl[1]) * 100.0 > 35.0:
                        return "#2f6fb3" if mode == "light" else "#f0c264"
        for on_text in ("#1f1606", "#ffffff"):
            if contrast_ratio(on_text, candidate) >= 4.5:
                break
        else:
            return "#2f6fb3" if mode == "light" else "#f0c264"
        return candidate
    accent = safe_accent(accent)
    if mode == "dark":
        colors = {
            "background": "#131419", "sidebar": "#0f1015",
            "surface": "#1a1c24", "raised": "#22252f", "inset": "#0f1015",
            "control": "#2a2d39", "line": "#2b2e3a",
            "text": "#e8eaf0", "muted": "#a3a8ba",
            "accent": accent, "on_accent": "#1f1606",
            "success": "#5fd68a", "warning": "#f0b45a",
            "danger": "#f08a8a", "island": "#0d1012",
            "on_island": "#e8eaf0", "island_muted": "#a3a8ba",
            "glow": accent,
        }
    else:
        colors = {
            "background": "#e9eef5", "sidebar": "#dde5ef",
            "surface": "#ffffff", "raised": "#f4f7fb", "inset": "#dde5ef",
            "control": "#ccd6e4", "line": "#bdc7d5",
            "text": "#1b2230", "muted": "#566074",
            "accent": accent, "on_accent": "#ffffff",
            "success": "#207a45", "warning": "#945f00",
            "danger": "#a53b3b", "island": "#1c2430",
            "on_island": "#f3f6fb", "island_muted": "#b7c0d2",
            "glow": accent,
        }
    return Theme(
        id="custom-generated",
        name=name,
        mode=mode,
        high_contrast=False,
        colors=colors,
        material="solid",
        glass_opacity=0.78,
        blur=24,
        noise=0.03,
        roundness=0.7,
        shape=roundness_to_shape(0.7),
        type=ThemeType("ui", 1.0),
        motion=ThemeMotion(1.0),
        density="normal",
        accent_source="fixed",
        thumb=ThemeThumb(
            backdrop=(
                "#16181f" if mode == "dark" else "#e7edf5",
                "#16181f" if mode == "dark" else "#f7f9fc",
            ),
            pill="#08090c" if mode == "dark" else "#1c2430",
            tile="#262935" if mode == "dark" else "#dfe6ef",
        ),
    )
