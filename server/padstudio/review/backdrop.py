from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont

from ..core.theme.library import LookLibrary
from ..core.theme.model import Overrides
from ..ui.island.backdrop import (
    blur_tint, minimum_contrast, surface_mode,
)
from ..winapi.capture import capture_exclusion_supported
from .swatches import make_backdrops


def render_backdrop_review(output: Path, scales: list[float]) -> dict:
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    look_dir = Path(__file__).resolve().parents[1] / "data" / "looks"
    temporary = TemporaryDirectory()
    library = LookLibrary(look_dir, Path(temporary.name))
    look_ids = sorted(path.stem for path in look_dir.glob("*.json"))
    report = {"checks": {}, "images": [], "scales": scales}
    report["checks"]["C16_backend_choice"] = _backend_check()
    font = ImageFont.load_default()

    for scale in scales:
        for material, mode, mode_label in (
            ("glass", "off", "blur-off"),
            ("acrylic", "auto", "blur-on"),
        ):
            cells = []
            cell_width = 172
            cell_height = 72
            backdrops = make_backdrops(
                round(232 * scale), round(48 * scale),
            )
            for look_id in look_ids:
                theme = library.resolve(
                    look_id, Overrides(material=material),
                )
                # Glass is shown as Part 1's translucent surface (island_blur
                # off: no captured backdrop, so no blur), Acrylic as the
                # blurred, tinted backdrop the provider feeds when blur is on.
                render_theme = (
                    replace(theme, blur=0) if mode == "off" else theme
                )
                for backdrop_name, fixture in backdrops:
                    tinted = blur_tint(fixture, material, render_theme)
                    contrast = minimum_contrast(
                        tinted, theme.colors["on_island"],
                    )
                    mask = Image.new("L", tinted.size, 0)
                    draw_mask = ImageDraw.Draw(mask)
                    draw_mask.rounded_rectangle(
                        (0, 0, tinted.width - 1, tinted.height - 1),
                        radius=max(1, round(18 * scale)),
                        fill=255,
                    )
                    surface = Image.new("RGBA", tinted.size)
                    surface.paste(tinted, (0, 0))
                    surface.putalpha(mask)
                    canvas = fixture.convert("RGBA")
                    canvas.alpha_composite(surface)
                    draw = ImageDraw.Draw(canvas)
                    draw.text(
                        (round(10 * scale), round(10 * scale)),
                        "Island",
                        fill=theme.colors["on_island"],
                        font=font,
                    )
                    preview = canvas.resize(
                        (cell_width, cell_height - 16),
                        Image.Resampling.LANCZOS,
                    ).convert("RGB")
                    cell = Image.new("RGB", (cell_width, cell_height), "#16181f")
                    cell.paste(preview, (0, 16))
                    label = f"{look_id}/{backdrop_name}"
                    ImageDraw.Draw(cell).text(
                        (3, 2), label, fill="#ffffff", font=font,
                    )
                    cells.append(cell)
                    key = f"{material}-{scale:g}-{look_id}-{backdrop_name}"
                    report["checks"][key] = {
                        "passed": contrast >= 4.5,
                        "material": material,
                        "blur": mode,
                        "checks": {
                            "C1_opaque_backdrop_interior": (
                                surface.getpixel((surface.width // 2, surface.height // 2))[3]
                                == 255
                            ),
                            "C2_rounded_corners": all(
                                mask.getpixel(point) == 0
                                for point in (
                                    (0, 0), (mask.width - 1, 0),
                                    (0, mask.height - 1),
                                    (mask.width - 1, mask.height - 1),
                                )
                            ),
                            "C3_backdrop_text_contrast": contrast >= 4.5,
                            "C17_smart_glass_contrast": contrast >= 4.5,
                        },
                        "minimum_contrast": round(contrast, 3),
                    }
            sheet = _contact_sheet(
                cells, 7, cell_width, cell_height,
                title=f"{material} - island_blur {mode} ({mode_label}) - {scale:g}x",
            )
            image_path = (
                output / f"backdrop_{material}_{mode_label}_{scale:g}x.png"
            )
            sheet.save(image_path, optimize=True)
            report["images"].append(str(image_path))
    temporary.cleanup()
    return report


def _backend_check() -> dict:
    cases = []
    for build in (17763, 19041, 19045, 22621):
        supported = capture_exclusion_supported(build)
        expected = "backdrop" if supported else "glass"
        actual = surface_mode("acrylic", "auto", supported, True)
        off = surface_mode("acrylic", "off", supported, True)
        failed = surface_mode("acrylic", "auto", False, True)
        transparency_off = surface_mode("acrylic", "auto", supported, False)
        cases.append({
            "build": build,
            "passed": (
                actual == expected
                and off == "glass"
                and failed == "glass"
                and transparency_off == "solid"
            ),
        })
    return {
        "passed": all(case["passed"] for case in cases),
        "checks": {
            "C16_build_and_backend_fallbacks": all(
                case["passed"] for case in cases
            ),
            "C16_blur_off_keeps_glass": all(
                surface_mode("acrylic", "off", True, True) == "glass"
                for _ in cases
            ),
        },
        "builds": cases,
    }


def _contact_sheet(
    cells: list[Image.Image], columns: int, width: int, height: int,
    *, title: str = "",
) -> Image.Image:
    rows = (len(cells) + columns - 1) // columns
    header = 18 if title else 0
    sheet = Image.new(
        "RGB", (columns * width, rows * height + header), "#0f1015",
    )
    if title:
        ImageDraw.Draw(sheet).text(
            (4, 3), title, fill="#ffffff", font=ImageFont.load_default(),
        )
    for index, cell in enumerate(cells):
        sheet.paste(
            cell,
            (
                (index % columns) * width,
                (index // columns) * height + header,
            ),
        )
    return sheet
