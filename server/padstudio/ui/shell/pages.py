from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtWidgets import QVBoxLayout, QWidget


@dataclass(frozen=True)
class PageSpec:
    id: str
    title_key: str
    subtitle_key: str
    icon: str
    factory: Callable[[], QWidget]
    pinned_bottom: bool = False


class Page(QWidget):
    def __init__(self, page_id: str, parent=None) -> None:
        super().__init__(parent)
        self.page_id = page_id
        self.setObjectName(f"page-{page_id}")
        self.setProperty("role", "background")
        self.setAccessibleName(page_id)
        self.setLayout(QVBoxLayout())

    def on_show(self) -> None:
        pass

    def on_hide(self) -> None:
        pass


class LegacyPage(Page):
    def __init__(self, page_id: str, content: QWidget, parent=None) -> None:
        super().__init__(page_id, parent)
        self.content = content
        self.content.setProperty("role", "card")
        self.layout().addWidget(content)


def create_page_specs(
    factories: dict[str, Callable[[], QWidget]],
) -> tuple[PageSpec, ...]:
    definitions = (
        ("home", "home_title", "home_subtitle", "house", False),
        ("phone", "phone_title", "phone_subtitle", "smartphone", False),
        ("island", "island_title", "island_subtitle", "circle-dot", False),
        ("looks", "looks_title", "looks_subtitle", "palette", False),
        ("widgets", "widgets_title", "widgets_subtitle", "layout-grid", False),
        ("wallpapers", "wallpapers_title", "wallpapers_subtitle", "image", False),
        ("tools", "tools_title", "tools_subtitle", "wrench", False),
        ("scenes", "scenes_title", "scenes_subtitle", "clapperboard", False),
        ("settings", "settings_title", "settings_subtitle", "settings", True),
    )
    return tuple(
        PageSpec(
            page_id, title_key, subtitle_key, icon, factories[page_id],
            pinned_bottom,
        )
        for page_id, title_key, subtitle_key, icon, pinned_bottom in definitions
    )
