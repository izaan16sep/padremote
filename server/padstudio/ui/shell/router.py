from __future__ import annotations

from PySide6.QtCore import Signal, QPropertyAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QStackedWidget, QWidget

from ..metrics import FAST_MS
from .pages import Page, PageSpec


class Router(QStackedWidget):
    page_changed = Signal(str, object)

    def __init__(self, specs: tuple[PageSpec, ...], reduced_motion: bool = False,
                 parent=None) -> None:
        super().__init__(parent)
        self.specs = {spec.id: spec for spec in specs}
        self._pages: dict[str, QWidget] = {}
        self._history: list[str] = []
        self._current_id = ""
        self.reduced_motion = reduced_motion
        self._suppress_history = False
        self._animation: QPropertyAnimation | None = None
        self._effect: QGraphicsOpacityEffect | None = None

    @property
    def current_id(self) -> str:
        return self._current_id

    @property
    def page_ids(self) -> tuple[str, ...]:
        return tuple(self.specs)

    def page(self, page_id: str) -> QWidget | None:
        return self._pages.get(page_id)

    def preload(self, page_id: str) -> QWidget:
        spec = self.specs.get(page_id)
        if spec is None:
            raise KeyError(page_id)
        page = self._pages.get(page_id)
        if page is None:
            page = spec.factory()
            self._pages[page_id] = page
            self.addWidget(page)
        return page

    def navigate(self, page_id: str) -> QWidget:
        spec = self.specs.get(page_id)
        if spec is None:
            raise KeyError(page_id)
        page = self._pages.get(page_id)
        if page is None:
            page = spec.factory()
            self._pages[page_id] = page
            self.addWidget(page)
        if page_id == self._current_id:
            return page
        self.hide_current()
        if self._current_id and not self._suppress_history:
            self._history.append(self._current_id)
        self._current_id = page_id
        self.setCurrentWidget(page)
        if isinstance(page, Page):
            page.on_show()
        if self.isVisible() and not self.reduced_motion:
            self._fade_in(page)
        self.page_changed.emit(page_id, page)
        return page

    def hide_current(self) -> None:
        page = self._pages.get(self._current_id)
        if isinstance(page, Page):
            page.on_hide()

    def go_back(self) -> QWidget | None:
        if not self._history:
            return None
        page_id = self._history.pop()
        self._suppress_history = True
        try:
            return self.navigate(page_id)
        finally:
            self._suppress_history = False

    def _fade_in(self, page: QWidget) -> None:
        if self._animation is not None:
            self._animation.stop()
        if self._effect is not None:
            previous_page = self._effect.parent()
            if isinstance(previous_page, QWidget):
                previous_page.setGraphicsEffect(None)
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(FAST_MS)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.finished.connect(lambda: page.setGraphicsEffect(None))
        self._effect = effect
        self._animation = animation
        animation.start()
