from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from ...core.settings import SettingsStore
from ...core.theme.library import LookLibrary
from ...core.theme.model import Overrides
from ...ui.theme_manager import ThemeManager
from ...ui.metrics import ISLAND_OFFSET_DP, ISLAND_PERCENT_SCALE
from ...winapi.windowstyle import apply_island_window_style
from padserver import config as server_config

from .geometry import island_size
from .state import IslandState, IslandStateMachine
from .surface import IslandSurface
from ..strings import text
from .controller import IslandController


class IslandWindow(QWidget):
    def __init__(
        self,
        theme_manager: ThemeManager | None = None,
        settings: SettingsStore | None = None,
        style_applier: Callable[[QWidget], bool] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings or SettingsStore(server_config.SETTINGS_PATH)
        self.theme_manager = theme_manager or self._theme_manager()
        self.machine = IslandStateMachine(
            idle_style=self.settings.get("island_idle_style"),
            modules=self.settings.get("island_modules"),
            open_on=self.settings.get("island_open_on"),
            hover_delay_ms=self.settings.get("island_hover_delay_ms"),
            close_delay_ms=self.settings.get("island_close_delay_ms"),
        )
        self.surface = IslandSurface(self.theme_manager, self)
        self.surface.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.surface)
        self.setAccessibleName(text("island_accessible_name"))
        self.setAccessibleDescription(text("island_accessible_description"))
        size = island_size(
            self.machine.state,
            scale=self.settings.get("island_scale"),
        )
        self.resize(size.width, size.height)
        layout.activate()
        self.surface.set_corner_radius(self._corner_radius(self.machine.state))
        (style_applier or apply_island_window_style)(self)
        self.controller = IslandController(self)

    def _corner_radius(self, state: IslandState) -> float:
        if state in {IslandState.MINIMAL, IslandState.COMPACT}:
            return min(self.height() / 2, self.width() / 2)
        return self.theme_manager.theme.shape.island

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_position()

    def _sync_position(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        bounds = screen.availableGeometry()
        scale = self.settings.get("island_scale")
        offset_dp = self.settings.get("island_offset_dp")
        if isinstance(offset_dp, bool) or not isinstance(offset_dp, int):
            offset_dp = ISLAND_OFFSET_DP
        offset = round(
            max(0, offset_dp) * scale / ISLAND_PERCENT_SCALE
        )
        self.move(
            bounds.center().x() - self.width() // 2,
            bounds.top() + offset,
        )

    def _theme_manager(self) -> ThemeManager:
        manager = ThemeManager.instance()
        if manager is not None:
            return manager
        package_root = Path(__file__).resolve().parents[2]
        manager = ThemeManager(
            LookLibrary(
                package_root / "data" / "looks",
                server_config.DATA_DIR / "looks",
            )
        )
        application = QApplication.instance()
        if application is not None:
            manager.attach(application)
        overrides = Overrides(
            accent=self.settings.get("look_accent"),
            material=self.settings.get("look_material"),
            roundness=self.settings.get("look_roundness"),
        )
        look_id = self.settings.get("look_id")
        result = manager.apply(
            look_id if isinstance(look_id, str) else "midnight",
            overrides,
        )
        if result.rejected:
            manager.apply("midnight")
        return manager
