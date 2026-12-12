from __future__ import annotations

from io import BytesIO


def dominant_accent(image_bytes: bytes) -> str | None:
    if not isinstance(image_bytes, bytes) or not image_bytes or len(image_bytes) > 30_720:
        return None
    try:
        from PIL import Image

        with Image.open(BytesIO(image_bytes)) as source:
            image = source.convert("RGB")
            image.thumbnail((32, 32))
            quantized = image.quantize(colors=8)
            colors = quantized.getcolors(32 * 32)
            palette = quantized.getpalette()
    except (ImportError, OSError, ValueError):
        return None
    if not colors or palette is None:
        return None
    color_index = max(colors, key=lambda item: item[0])[1]
    offset = color_index * 3
    red, green, blue = palette[offset:offset + 3]
    return f"#{red:02x}{green:02x}{blue:02x}"
