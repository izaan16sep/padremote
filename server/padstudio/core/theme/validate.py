from __future__ import annotations

import colorsys
import math
from dataclasses import replace

from .colors import (
    adjust_for_contrast, contrast_ratio, darken, format_hex, parse_hex,
)
from .model import Issue, ValidationResult
from .shape import roundness_to_shape
from .strings import (
    V1_REJECT, V2_REJECT, V3_REJECT, V4_REJECT, V5_REJECT,
    V6_REJECT, V7_REJECT, V10_REJECT, V11_REJECT, V12_REJECT,
    V14_REJECT,
)


def _lightness(value: str) -> float:
    rgb = parse_hex(value)
    if rgb is None:
        return 0.0
    red, green, blue = (channel / 255.0 for channel in rgb)
    return colorsys.rgb_to_hls(red, green, blue)[1]


def _distance(old: str, new: str) -> float:
    return abs(_lightness(old) - _lightness(new)) * 100.0


def _adjust(role: str, rule: str, current: str, backgrounds: list[str],
            target: float, issues: list[Issue], colors: dict) -> bool:
    candidates = [
        adjust_for_contrast(current, background, target)
        for background in backgrounds
    ]
    candidate = candidates[0] if candidates else None
    for possible in candidates:
        if possible is not None:
            candidate = possible
            break
    if candidate is None:
        return False
    if _distance(current, candidate) > 35.0:
        return False
    candidate = format_hex(candidate)
    if candidate != current:
        issues.append(Issue(role, rule, format_hex(current), candidate))
        colors[role] = candidate
    return True


def validate(theme) -> ValidationResult:
    issues: list[Issue] = []
    colors = dict(theme.colors)
    required_roles = (
        "background", "sidebar", "surface", "raised", "inset", "control",
        "line", "text", "muted", "accent", "on_accent", "success",
        "warning", "danger", "island", "on_island", "island_muted", "glow",
    )
    for role in required_roles:
        value = colors.get(role)
        if parse_hex(value) is None:
            return ValidationResult(
                theme, tuple(issues), True,
                f"The theme is missing or malformed at {role}.",
            )

    mode = theme.mode
    material = theme.material
    if mode not in {"dark", "light"}:
        return ValidationResult(theme, tuple(issues), True, V10_REJECT)
    if material not in {"solid", "glass", "acrylic"}:
        return ValidationResult(theme, tuple(issues), True, V10_REJECT)

    roundness = max(0.0, min(1.0, float(theme.roundness)))
    glass_opacity = max(0.72, min(1.0, float(theme.glass_opacity)))
    blur = _clamp_theme_number(theme.blur, 24.0, 0.0, 48.0)
    noise = _clamp_theme_number(theme.noise, 0.03, 0.0, 0.08)
    for role, before, after in (
        ("blur", theme.blur, blur),
        ("noise", theme.noise, noise),
    ):
        if before != after:
            issues.append(Issue(role, "V15", str(before), str(after)))
    type_scale = max(0.9, min(1.2, float(theme.type.scale)))
    shape = roundness_to_shape(roundness)
    theme = replace(
        theme,
        colors=colors,
        roundness=roundness,
        glass_opacity=glass_opacity,
        blur=blur,
        noise=noise,
        shape=shape,
        type=replace(theme.type, scale=type_scale),
    )

    text_target = 7.0 if theme.high_contrast else 4.5
    for background in ("background", "surface", "raised", "sidebar"):
        if not _adjust(
            "text", "V1", colors["text"], [colors[background]],
            text_target, issues, colors,
        ):
            return ValidationResult(theme, tuple(issues), True, V1_REJECT)

    for background in ("background", "surface", "raised"):
        if not _adjust(
            "muted", "V2", colors["muted"], [colors[background]],
            4.5, issues, colors,
        ):
            return ValidationResult(theme, tuple(issues), True, V2_REJECT)

    for background in ("background", "surface"):
        if not _adjust(
            "accent", "V3", colors["accent"], [colors[background]],
            3.0, issues, colors,
        ):
            return ValidationResult(theme, tuple(issues), True, V3_REJECT)

    near_black = "#1f1606"
    near_white = "#ffffff"
    for candidate in (near_black, near_white):
        if contrast_ratio(candidate, colors["accent"]) >= 4.5:
            if colors["on_accent"] != candidate:
                issues.append(Issue(
                    "on_accent", "V4", colors["on_accent"], candidate,
                ))
                colors["on_accent"] = candidate
            break
    else:
        if not _adjust(
            "on_accent", "V4", colors["on_accent"], [colors["accent"]],
            4.5, issues, colors,
        ):
            return ValidationResult(theme, tuple(issues), True, V4_REJECT)

    for role in ("on_island", "island_muted"):
        if not _adjust(
            role, "V5", colors[role], [colors["island"]],
            4.5, issues, colors,
        ):
            return ValidationResult(theme, tuple(issues), True, V5_REJECT)

    for role in ("success", "warning", "danger"):
        if not _adjust(
            role, "V6", colors[role], [colors["surface"]],
            3.0, issues, colors,
        ):
            return ValidationResult(theme, tuple(issues), True, V6_REJECT)

    if contrast_ratio(colors["line"], colors["surface"]) < 1.15:
        if not _adjust(
            "line", "V7", colors["line"], [colors["surface"]],
            1.15, issues, colors,
        ):
            return ValidationResult(theme, tuple(issues), True, V7_REJECT)

    if theme.high_contrast and colors["background"] == "#000000":
        pass
    elif colors["background"] == "#000000":
        issues.append(Issue(
            "background", "V12", "#000000", "#0a0a0a",
        ))
        colors["background"] = "#0a0a0a"

    theme = replace(theme, colors=colors)
    if theme.mode == "dark":
        rgb = parse_hex(colors["accent"])
        if rgb is not None:
            red, green, blue = (channel / 255.0 for channel in rgb)
            hue, lightness, saturation = colorsys.rgb_to_hls(red, green, blue)
            while saturation > 0.85:
                saturation -= 0.05
            adjusted = colorsys.hls_to_rgb(hue, lightness, max(0.0, saturation))
            accent = format_hex(
                "#{:02x}{:02x}{:02x}".format(
                    *(round(channel * 255) for channel in adjusted)
                )
            )
            if accent != colors["accent"]:
                issues.append(Issue("accent", "V13", colors["accent"], accent))
                colors["accent"] = accent
    theme = replace(theme, colors=colors)
    for background in ("background", "surface"):
        if contrast_ratio(colors["accent"], colors[background]) < 3.0:
            adjusted = adjust_for_contrast(
                colors["accent"], colors[background], 3.0,
            )
            if (
                adjusted is None
                or _distance(colors["accent"], adjusted) > 35.0
            ):
                return ValidationResult(theme, tuple(issues), True, V3_REJECT)
            adjusted = format_hex(adjusted)
            issues.append(Issue(
                "accent", "V3", colors["accent"], adjusted,
            ))
            colors["accent"] = adjusted
    near_black = "#1f1606"
    near_white = "#ffffff"
    candidates = (
        (near_black, contrast_ratio(near_black, colors["accent"])),
        (near_white, contrast_ratio(near_white, colors["accent"])),
    )
    on_accent = max(candidates, key=lambda candidate: candidate[1])[0]
    if contrast_ratio(on_accent, colors["accent"]) < 4.5:
        if not _adjust(
            "on_accent", "V4", colors["on_accent"], [colors["accent"]],
            4.5, issues, colors,
        ):
            return ValidationResult(theme, tuple(issues), True, V4_REJECT)
    elif colors["on_accent"] != on_accent:
        issues.append(Issue("on_accent", "V4", colors["on_accent"], on_accent))
        colors["on_accent"] = on_accent
    theme = replace(theme, colors=colors)
    for role in ("success", "warning"):
        for background in ("surface", "island"):
            rule = "V14" if background == "island" else "V6"
            if contrast_ratio(colors[role], colors[background]) < 3.0:
                if not _adjust(
                    role, rule, colors[role], [colors[background]],
                    3.0, issues, colors,
                ):
                    return ValidationResult(
                        theme, tuple(issues), True, V14_REJECT,
                    )
        if any(
            contrast_ratio(colors[role], colors[background]) < 3.0
            for background in ("surface", "island")
        ):
            return ValidationResult(theme, tuple(issues), True, V14_REJECT)
    theme = replace(theme, colors=colors)
    return ValidationResult(theme, tuple(issues), False, "")


def _clamp_theme_number(value: object, default: float, lower: float, upper: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if not math.isfinite(number):
        return default
    return max(lower, min(upper, number))
