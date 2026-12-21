from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtGui import (
    QColor, QFont, QFontDatabase, QFontMetrics, QImage, QPainter,
)


FONT_PREFERENCE = ("Segoe UI", "Noto Sans", "DejaVu Sans", "Arial")
SAMPLE_TEXT = "PadRemote Island 0123456789"


def font_covers_text(font: QFont, sample: str = SAMPLE_TEXT) -> bool:
    metrics = QFontMetrics(font)
    return all(metrics.inFontUcs4(ord(character)) for character in sample)


def configure_review_font(app) -> str:
    installed = {
        family.casefold(): family for family in QFontDatabase.families()
    }
    if not any(name.casefold() in installed for name in FONT_PREFERENCE):
        _register_system_fonts()
        installed = {
            family.casefold(): family for family in QFontDatabase.families()
        }
    family = next(
        (installed[name.casefold()] for name in FONT_PREFERENCE
         if name.casefold() in installed),
        None,
    )
    if family is None:
        raise RuntimeError(
            "C34 failed: none of the review fonts are installed "
            "(Segoe UI, Noto Sans, DejaVu Sans, Arial)."
        )

    font = QFont(family)
    font.setPointSize(10)
    if not font_covers_text(font):
        raise RuntimeError(
            f"C34 failed: {family} does not contain every sample glyph."
        )

    image = QImage(480, 32, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setFont(font)
    painter.setPen(QColor("black"))
    painter.drawText(2, 22, SAMPLE_TEXT)
    painter.end()
    if not any(
        image.pixelColor(x, y) != QColor("white")
        for y in range(image.height())
        for x in range(image.width())
    ):
        raise RuntimeError("C34 failed: review sample text rendered blank.")

    app.setFont(font)
    return family


def _register_system_fonts() -> None:
    windows_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    font_paths = {
        "Segoe UI": (windows_fonts / "segoeui.ttf",),
        "Arial": (windows_fonts / "arial.ttf",),
        "Noto Sans": (
            Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/noto/NotoSans[wdth,wght].ttf"),
        ),
        "DejaVu Sans": (
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        ),
    }
    for candidate in FONT_PREFERENCE:
        for path in font_paths.get(candidate, ()):
            if path.is_file():
                QFontDatabase.addApplicationFont(str(path))
                if any(
                    family.casefold() == candidate.casefold()
                    for family in QFontDatabase.families()
                ):
                    return
