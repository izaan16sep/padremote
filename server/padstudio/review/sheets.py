from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def write_contact_sheet(
    images: list[tuple[str, Image.Image]], path: Path,
    max_width: int = 1600,
) -> None:
    if not images:
        raise ValueError("at least one review image is required")
    if max_width < 1:
        raise ValueError("max_width must be positive")
    try:
        font = ImageFont.truetype("arial.ttf", 16)
    except OSError:
        font = ImageFont.load_default()
    width = min(max_width, max(image.width for _, image in images))
    margin, label_height = 12, 28
    cells = []
    for label, image in images:
        resized = image.copy()
        if resized.width > width:
            height = max(1, round(resized.height * width / resized.width))
            resized = resized.resize((width, height), Image.Resampling.LANCZOS)
        cells.append((label, resized))
    sheet = Image.new(
        "RGB",
        (
            width + margin * 2,
            margin + sum(image.height + label_height + margin
                         for _, image in cells),
        ),
        (32, 34, 40),
    )
    draw = ImageDraw.Draw(sheet)
    y = margin
    for label, image in cells:
        draw.text((margin, y), label, fill=(240, 240, 245), font=font)
        y += label_height
        sheet.paste(image.convert("RGB"), (margin, y))
        y += image.height + margin
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.quantize(colors=256).save(path, format="PNG", optimize=True)
