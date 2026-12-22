from __future__ import annotations

from PySide6.QtWidgets import QApplication

from .island.window import IslandWindow
from .studio import StudioWindow


def run(
    island: bool = False, page: str | None = None, safe: bool = False,
) -> int:
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(True)
    window = (
        IslandWindow(safe_mode=safe) if island else StudioWindow(page)
    )
    if not island or window.settings.get("island_enabled") is True:
        window.show()
    return app.exec()
