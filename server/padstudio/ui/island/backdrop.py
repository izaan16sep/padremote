from __future__ import annotations

import random

from PIL import Image, ImageFilter
from PySide6.QtGui import QImage

from ...core.theme.colors import parse_hex
from ...winapi.capture import capture_exclusion_supported
from ...winapi.osinfo import windows_build_number
from ...winapi.prefs import transparency_effects_enabled


def surface_mode(
    material: str,
    blur: str,
    capture_available: bool,
    transparency_enabled: bool,
) -> str:
    if material == "solid" or not transparency_enabled:
        return "solid"
    if material not in {"glass", "acrylic"}:
        return "solid"
    if blur == "auto" and capture_available:
        return "backdrop"
    return "glass"


def should_capture_backdrop(
    material: str,
    blur: str,
    visible: bool,
    pad_active: bool,
    fullscreen: bool,
) -> bool:
    return (
        material in {"glass", "acrylic"}
        and blur == "auto"
        and visible
        and not pad_active
        and not fullscreen
    )


def minimum_contrast(image: Image.Image, foreground: str) -> float:
    rgb = parse_hex(foreground)
    if rgb is None:
        raise ValueError("Foreground colour must be a valid hex colour.")
    fg = _luminance(rgb)
    minimum = float("inf")
    for pixel in image.convert("RGB").getdata():
        background = _luminance(pixel)
        high, low = max(fg, background), min(fg, background)
        minimum = min(minimum, (high + 0.05) / (low + 0.05))
    return minimum


def blur_tint(
    pixels: Image.Image,
    material: str,
    theme,
    *,
    smart_glass: bool = True,
) -> Image.Image:
    if material not in {"glass", "acrylic"}:
        raise ValueError("Backdrop tint requires glass or acrylic material.")
    source = pixels.convert("RGB")
    half_size = (max(1, source.width // 2), max(1, source.height // 2))
    blurred = source.resize(half_size, Image.Resampling.BOX).filter(
        ImageFilter.GaussianBlur(radius=float(theme.blur)),
    ).resize(source.size, Image.Resampling.BILINEAR)
    tint = parse_hex(theme.colors["island"])
    if tint is None:
        raise ValueError("Island tint must be a valid hex colour.")
    foreground = theme.colors["on_island"]
    opacity = max(0.72, min(1.0, float(theme.glass_opacity)))
    result = _tint(blurred, tint, opacity, float(theme.noise))
    if smart_glass:
        while opacity < 1.0 and minimum_contrast(result, foreground) < 4.5:
            opacity = min(1.0, opacity + 0.04)
            result = _tint(blurred, tint, opacity, float(theme.noise))
    return result


def _tint(
    pixels: Image.Image, tint: tuple[int, int, int],
    opacity: float, noise: float,
) -> Image.Image:
    strength = max(0, min(20, round(noise * 255)))
    randomizer = random.Random(0)
    output = []
    for red, green, blue in pixels.getdata():
        grain = randomizer.randint(-strength, strength) if strength else 0
        output.append((
            max(0, min(255, round(red * (1 - opacity) + tint[0] * opacity) + grain)),
            max(0, min(255, round(green * (1 - opacity) + tint[1] * opacity) + grain)),
            max(0, min(255, round(blue * (1 - opacity) + tint[2] * opacity) + grain)),
        ))
    result = Image.new("RGB", pixels.size)
    result.putdata(output)
    return result


def _luminance(rgb) -> float:
    red, green, blue = (channel / 255.0 for channel in rgb)
    linear = tuple(
        channel / 12.92 if channel <= 0.04045
        else ((channel + 0.055) / 1.055) ** 2.4
        for channel in (red, green, blue)
    )
    return (
        0.2126 * linear[0]
        + 0.7152 * linear[1]
        + 0.0722 * linear[2]
    )


class BackdropProvider:
    def __init__(self, build_reader=windows_build_number) -> None:
        self._build_reader = build_reader

    @staticmethod
    def transparency_enabled() -> bool:
        return transparency_effects_enabled()

    def capture(self, screen, rect) -> Image.Image | None:
        if not capture_exclusion_supported(self._build_reader()):
            return None
        geometry = screen.geometry()
        pixmap = screen.grabWindow(
            0,
            rect.x() - geometry.x(),
            rect.y() - geometry.y(),
            rect.width(),
            rect.height(),
        )
        if pixmap is None or pixmap.isNull():
            return None
        image = pixmap.toImage().convertToFormat(QImage.Format.Format_RGB888)
        width, height = image.width(), image.height()
        stride = image.bytesPerLine()
        raw = bytes(image.constBits())[:stride * height]
        captured = Image.frombytes(
            "RGB", (width, height), raw, "raw", "RGB", stride,
        )
        if captured.size != (rect.width(), rect.height()):
            captured = captured.resize(
                (rect.width(), rect.height()), Image.Resampling.BILINEAR,
            )
        return captured
