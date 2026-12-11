from __future__ import annotations

import sys


class ScreenInfo:
    def __init__(self, name: str, width: int, height: int, scale: float) -> None:
        self.name = name
        self.width = width
        self.height = height
        self.scale = scale


def list_monitors() -> list[ScreenInfo]:
    if sys.platform != "win32":
        return [ScreenInfo("Primary", 1920, 1080, 1.0)]
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        return [
            ScreenInfo(screen.name(), screen.size().width(),
                       screen.size().height(), screen.devicePixelRatio())
            for screen in app.screens()
        ]
    except ImportError:
        return [ScreenInfo("Primary", 1920, 1080, 1.0)]
