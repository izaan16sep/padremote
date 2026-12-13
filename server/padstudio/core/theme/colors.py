from __future__ import annotations

import colorsys
import re


_HEX = re.compile(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def parse_hex(value: object) -> tuple[int, int, int] | None:
    if not isinstance(value, str):
        return None
    match = _HEX.fullmatch(value.strip())
    if match is None:
        return None
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(character * 2 for character in digits)
    return tuple(int(digits[index:index + 2], 16) for index in (0, 2, 4))


def format_hex(value: str) -> str:
    parsed = parse_hex(value)
    if parsed is None:
        raise ValueError("Invalid hex colour")
    return "#" + "".join(f"{channel:02x}" for channel in parsed)


def relative_luminance(value: str) -> float:
    rgb = parse_hex(value)
    if rgb is None:
        raise ValueError("Invalid hex colour")

    linear = []
    for channel in rgb:
        amount = channel / 255.0
        linear.append(
            amount / 12.92
            if amount <= 0.04045
            else ((amount + 0.055) / 1.055) ** 2.4
        )
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(first: str, second: str) -> float:
    high, low = sorted(
        (relative_luminance(first), relative_luminance(second)), reverse=True
    )
    return (high + 0.05) / (low + 0.05)


def _rgb_to_hsl(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    red, green, blue = (channel / 255.0 for channel in rgb)
    hue, lightness, saturation = colorsys.rgb_to_hls(red, green, blue)
    return hue, lightness, saturation


def _hsl_to_hex(hue: float, saturation: float, lightness: float) -> str:
    red, green, blue = colorsys.hls_to_rgb(hue, lightness, saturation)
    return format_hex(
        "#{:02x}{:02x}{:02x}".format(
            round(red * 255), round(green * 255), round(blue * 255)
        )
    )


def mix(first: str, second: str, amount: float) -> str:
    if amount < 0.0 or amount > 1.0:
        raise ValueError("mix amount must be between 0 and 1")
    left = parse_hex(first)
    right = parse_hex(second)
    if left is None or right is None:
        raise ValueError("Invalid hex colour")
    return format_hex(
        "#{:02x}{:02x}{:02x}".format(
            *(
                round(source + (target - source) * amount)
                for source, target in zip(left, right)
            )
        )
    )


def lighten(value: str, amount: float) -> str:
    rgb = parse_hex(value)
    if rgb is None:
        raise ValueError("Invalid hex colour")
    hue, lightness, saturation = _rgb_to_hsl(rgb)
    return _hsl_to_hex(hue, saturation, min(1.0, lightness + amount))


def darken(value: str, amount: float) -> str:
    return lighten(value, -amount)


def adjust_for_contrast(
    foreground: str, background: str, target: float,
) -> str | None:
    if parse_hex(foreground) is None or parse_hex(background) is None:
        return None
    if contrast_ratio(foreground, background) >= target:
        return format_hex(foreground)
    rgb = parse_hex(foreground)
    hue, lightness, saturation = _rgb_to_hsl(rgb)
    lighter = contrast_ratio(_hsl_to_hex(hue, saturation, 1.0), background) >= target
    darker = contrast_ratio(_hsl_to_hex(hue, saturation, 0.0), background) >= target
    for direction, reach in ((1, lighter), (-1, darker)):
        if not reach:
            continue
        for step in range(1, 61):
            candidate_lightness = min(1.0, max(0.0, lightness + direction * step / 100.0))
            candidate = _hsl_to_hex(hue, saturation, candidate_lightness)
            if contrast_ratio(candidate, background) >= target:
                return candidate
    return None
