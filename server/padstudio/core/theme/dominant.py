from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path
from typing import Iterable, Sequence

from .colors import format_hex


MAX_ACCENT_IMAGE_BYTES = 30_720
_NEAR_BLACK_MAX = 47
_NEAR_WHITE_MIN = 225
_MIN_CHROMA = 24
_MIN_SATURATION = 0.25


def _bin_key(red: int, green: int, blue: int) -> tuple[int, int, int]:
    return (red >> 4, green >> 4, blue >> 4)


def _qualifies(red: int, green: int, blue: int) -> float:
    high = max(red, green, blue)
    low = min(red, green, blue)
    if high <= _NEAR_BLACK_MAX or low >= _NEAR_WHITE_MIN:
        return 0.0
    delta = high - low
    if delta < _MIN_CHROMA:
        return 0.0
    saturation = delta / high
    if saturation < _MIN_SATURATION:
        return 0.0
    return saturation


def dominant_colors(
    pixels: Iterable[Sequence[int]], limit: int = 3,
) -> list[str]:
    """Return the most prominent accent colours from RGB pixels.

    Pixels are grouped into RGB bins.  Near-grey, near-black and near-white
    pixels are ignored.  Each bin is ranked by its population weighted by
    saturation, so a vivid area wins over a larger dull one.  Ties are broken
    by the bin key so the result is deterministic.  An empty list is returned
    when no pixel qualifies.
    """
    if limit <= 0:
        return []
    bins: dict[tuple[int, int, int], list[float]] = {}
    for pixel in pixels:
        try:
            red, green, blue = int(pixel[0]), int(pixel[1]), int(pixel[2])
        except (IndexError, TypeError, ValueError):
            continue
        if not (0 <= red <= 255 and 0 <= green <= 255 and 0 <= blue <= 255):
            continue
        weight = _qualifies(red, green, blue)
        if weight <= 0.0:
            continue
        key = _bin_key(red, green, blue)
        entry = bins.get(key)
        if entry is None:
            bins[key] = [
                weight, red * weight, green * weight, blue * weight,
            ]
        else:
            entry[0] += weight
            entry[1] += red * weight
            entry[2] += green * weight
            entry[3] += blue * weight
    ranked = sorted(
        bins.items(),
        key=lambda item: (-item[1][0], item[0]),
    )
    colours: list[str] = []
    for _key, (weight, red_sum, green_sum, blue_sum) in ranked:
        if weight <= 0.0:
            continue
        colour = format_hex("#{:02x}{:02x}{:02x}".format(
            round(red_sum / weight),
            round(green_sum / weight),
            round(blue_sum / weight),
        ))
        if colour not in colours:
            colours.append(colour)
        if len(colours) >= limit:
            break
    return colours


def dominant_color(pixels: Iterable[Sequence[int]]) -> str | None:
    colours = dominant_colors(pixels, limit=1)
    return colours[0] if colours else None


def _pixels_from_image(image) -> list[tuple[int, int, int]]:
    from PIL import Image

    rgb = image.convert("RGB")
    rgb.thumbnail((32, 32), Image.Resampling.BILINEAR)
    raw = rgb.tobytes()
    return [
        (raw[index], raw[index + 1], raw[index + 2])
        for index in range(0, len(raw), 3)
    ]


def accent_from_image_bytes(data: bytes | bytearray | memoryview) -> str | None:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        return None
    raw = bytes(data)
    if not raw or len(raw) > MAX_ACCENT_IMAGE_BYTES:
        return None
    try:
        from PIL import Image

        with Image.open(BytesIO(raw)) as source:
            pixels = _pixels_from_image(source)
    except (ImportError, OSError, SyntaxError, TypeError, ValueError):
        return None
    return dominant_color(pixels)


def accent_from_image_file(path: str | Path) -> str | None:
    if not isinstance(path, (str, Path)) or not str(path):
        return None
    try:
        from PIL import Image

        with Image.open(path) as source:
            pixels = _pixels_from_image(source)
    except (ImportError, OSError, SyntaxError, TypeError, ValueError):
        return None
    return dominant_color(pixels)


def accent_from_art(encoded: str) -> str | None:
    if not isinstance(encoded, str) or not encoded:
        return None
    max_encoded = ((MAX_ACCENT_IMAGE_BYTES + 2) // 3) * 4
    if len(encoded) > max_encoded:
        return None
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (TypeError, ValueError):
        return None
    return accent_from_image_bytes(raw)
