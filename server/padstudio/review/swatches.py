from __future__ import annotations

import random
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def make_swatches() -> Image.Image:
    """Render built-in look palettes and deterministic Island backdrops."""
    image = Image.new("RGB", (800, 520), (24, 26, 34))
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("arial.ttf", 13)
    except OSError:
        font = ImageFont.load_default()
    colors = ("#0d1012", "#e8eaf0", "#202124", "#ffffff")
    for index, value in enumerate(colors):
        x = 12 + index * 190
        draw.rounded_rectangle((x, 12, x + 168, 76), radius=8, fill=value)
        draw.text((x, 84), value, fill=(232, 234, 240), font=font)
    for index, (label, backdrop) in enumerate(make_backdrops(150, 100)):
        x = 12 + (index % 3) * 260
        y = 116 + (index // 3) * 116
        image.paste(backdrop, (x, y))
        draw.text((x, y + 102), label, fill=(232, 234, 240), font=font)
    looks_dir = Path(__file__).resolve().parents[1] / "data" / "looks"
    for index, path in enumerate(sorted(looks_dir.glob("*.json"))):
        try:
            look = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        role_colors = look.get("colors", {})
        x = 12 + (index % 2) * 394
        y = 348 + (index // 2) * 42
        draw.text((x, y), str(look.get("name", path.stem)), fill=(232, 234, 240), font=font)
        swatch_x = x + 110
        for role in ("background", "surface", "text", "muted", "accent"):
            value = role_colors.get(role)
            if isinstance(value, str):
                draw.rounded_rectangle(
                    (swatch_x, y, swatch_x + 44, y + 22),
                    radius=4,
                    fill=value,
                )
                draw.text((swatch_x + 2, y + 24), role[:4], fill=(232, 234, 240), font=font)
                swatch_x += 50
    return image


def make_backdrops(width: int, height: int) -> list[tuple[str, Image.Image]]:
    white = Image.new("RGB", (width, height), "white")
    black = Image.new("RGB", (width, height), "black")
    checker = Image.new("RGB", (width, height), "white")
    checker_draw = ImageDraw.Draw(checker)
    tile = 12
    for y in range(0, height, tile):
        for x in range(0, width, tile):
            if (x // tile + y // tile) % 2:
                checker_draw.rectangle(
                    (x, y, x + tile - 1, y + tile - 1), fill="#222222"
                )
    randomizer = random.Random(271)
    busy = Image.new("RGB", (width, height))
    busy.putdata([
        (
            randomizer.randrange(256), randomizer.randrange(256),
            randomizer.randrange(256),
        )
        for _ in range(width * height)
    ])
    amber = Image.new("RGB", (width, height))
    amber_pixels = amber.load()
    for y in range(height):
        for x in range(width):
            ratio = (x + y) / max(1, width + height - 2)
            amber_pixels[x, y] = (
                75 + round(180 * ratio),
                30 + round(130 * ratio),
                10 + round(30 * ratio),
            )
    soft = Image.new("RGB", (width, height))
    soft_pixels = soft.load()
    for y in range(height):
        for x in range(width):
            ratio = (x + y) / max(1, width + height - 2)
            soft_pixels[x, y] = (
                40 + round(80 * ratio),
                65 + round(100 * ratio),
                105 + round(110 * ratio),
            )
    textured_small = Image.new("RGB", (
        max(1, width // 8), max(1, height // 8),
    ))
    textured_randomizer = random.Random(773)
    textured_small.putdata([
        (
            textured_randomizer.randrange(256),
            textured_randomizer.randrange(256),
            textured_randomizer.randrange(256),
        )
        for _ in range(textured_small.width * textured_small.height)
    ])
    textured = textured_small.resize(
        (width, height), Image.Resampling.BILINEAR,
    )
    return [
        ("white", white), ("black", black), ("checkerboard", checker),
        ("busy", busy), ("amber", amber), ("soft", soft),
        ("textured", textured),
    ]
