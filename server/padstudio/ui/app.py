from __future__ import annotations

from PySide6.QtWidgets import QApplication

from .island.window import IslandWindow
from .studio import StudioWindow


def run(
    island: bool = False, page: str | None = None, safe: bool = False,
    background: bool = False,
) -> int:
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(island or not background)
    window = (
        IslandWindow(safe_mode=safe)
        if island
        else StudioWindow(page, background=background)
    )
    if island and window.settings.get("island_enabled") is True:
        window.show()
    elif not island and window.instance_primary:
        if background:
            window.start_background()
        else:
            window.show()
    return app.exec()
