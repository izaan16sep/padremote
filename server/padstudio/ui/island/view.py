from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..metrics import (
    ISLAND_COMPACT_HORIZONTAL_MARGIN,
    ISLAND_EXPANDED_HORIZONTAL_MARGIN,
    ISLAND_EXPANDED_VERTICAL_MARGIN,
    ISLAND_PHONE_PEEK_HEIGHT,
    ISLAND_TAB_COLUMNS,
    ISLAND_TAB_NARROW_WIDTH,
    ISLAND_TAB_GAP,
    ISLAND_DOT_SIZE,
    ISLAND_PERCENT_SCALE,
    PRIVACY_DOT_GAP,
    PRIVACY_DOT_INSET,
    PRIVACY_DOT_RADIUS,
    PRIVACY_DOT_SIZE,
    PRIVACY_MINIMAL_DOT_SIZE,
)
from ..focus import set_visual_tab_order
from ..services.models import PrivacySnapshot, Snapshot
from ..strings import text
from ..kit.icon import Icon
from ..kit.icon_chip import IconChip
from .modules import (
    AppsModule,
    ClipboardModule,
    ControlsModule,
    HomeModule,
    NowModule,
    PhoneModule,
    ScenesModule,
    SettingsModule,
    ShelfModule,
    SystemModule,
    TimersModule,
)
from .paint import island_opacity
from .preview import IslandPreview
from .state import IslandState, winning_glance
from .styles import (
    bar_blocks_text,
    bar_fill_blocks,
    bar_fill_segments,
    style_density_margin,
    style_font_family,
    style_for,
    style_label,
)


class _FadeOverlay(QWidget):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._image = QImage()
        self._opacity = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.hide()

    def set_image(self, image: QImage) -> None:
        self._image = image
        self._opacity = 1.0
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.update()

    def set_opacity(self, opacity: float) -> None:
        self._opacity = max(0.0, min(1.0, opacity))
        if self._opacity == 0:
            self.hide()
        else:
            self.update()

    def paintEvent(self, event) -> None:
        del event
        if self._image.isNull() or self._opacity <= 0:
            return
        painter = QPainter(self)
        painter.setOpacity(self._opacity)
        painter.drawImage(self.rect(), self._image)


class _PrivacyOverlay(QWidget):
    def __init__(self, view: "IslandView") -> None:
        super().__init__(view)
        self.view = view
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def paintEvent(self, event) -> None:
        del event
        self.view._draw_privacy_dots(QPainter(self))


class StyleBar(QWidget):
    """Paints the notification/progress bar in the selected style's bar form."""

    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.spec = style_for("float")
        self._value = 0
        self._muted = False
        self.setMinimumWidth(60)
        self.setMinimumHeight(14)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed,
        )
        self.theme_manager.theme_changed.connect(self.update)

    @property
    def value(self) -> int:
        return self._value

    @property
    def muted(self) -> bool:
        return self._muted

    def set_value(self, value: int, muted: bool = False) -> None:
        self._value = max(0, min(100, int(value)))
        self._muted = bool(muted)
        self.setAccessibleName(f"{self._value} percent{' muted' if self._muted else ''}")
        self.update()

    def set_style(self, style_id: object) -> None:
        self.spec = style_for(style_id)
        self.setFixedHeight(max(14, self.spec.bar_height_dp + 10))
        self.update()

    def paintEvent(self, event) -> None:
        del event
        theme = self.theme_manager.theme
        colors = theme.colors
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0, 2, 0, -2)
        value = self._value
        spec = self.spec
        on_island = QColor(colors["on_island"])
        accent = QColor(colors.get("glow", colors["accent"]))
        if spec.bar == "blocks":
            font = QFont("Consolas")
            font.setPixelSize(max(10, min(16, self.height() - 4)))
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.setPen(on_island)
            painter.drawText(
                rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                bar_blocks_text(value),
            )
            return
        if spec.bar == "segments":
            gap = 3.0
            count = 10
            seg_width = max(1.0, (rect.width() - gap * (count - 1)) / count)
            filled = bar_fill_segments(value)
            painter.setPen(Qt.PenStyle.NoPen)
            for index in range(count):
                x = rect.left() + index * (seg_width + gap)
                seg = QRectF(x, rect.top(), seg_width, rect.height())
                color = QColor(accent if index < filled else on_island)
                if index >= filled:
                    color.setAlpha(55)
                painter.setBrush(color)
                radius = min(4.0, seg_width / 2, rect.height() / 2)
                painter.drawRoundedRect(seg, radius, radius)
            return
        height = max(2.0, min(float(spec.bar_height_dp), rect.height()))
        bar_rect = QRectF(
            rect.left(), rect.center().y() - height / 2,
            rect.width(), height,
        )
        radius = (
            height / 2 if spec.bar != "line" and spec.shape != "rect"
            else (0.0 if spec.bar == "line" else min(1.0, height / 2))
        )
        track = QColor(on_island)
        track.setAlpha(60)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(bar_rect, radius, radius)
        fill_width = bar_rect.width() * value / 100.0
        fill = QRectF(bar_rect.left(), bar_rect.top(), fill_width, height)
        if spec.bar == "glow":
            for width, alpha_value in ((6.0, 46), (3.0, 90)):
                glow = QColor(accent)
                glow.setAlpha(alpha_value)
                painter.setPen(QPen(glow, width))
                painter.setBrush(accent)
                if fill_width > 0:
                    painter.drawRoundedRect(fill, radius, radius)
                painter.setPen(Qt.PenStyle.NoPen)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        if fill_width > 0:
            painter.drawRoundedRect(fill, radius, radius)


class _BarPage(QWidget):
    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.spec = style_for("float")
        self.setAccessibleName(text("island_bar_volume"))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        margins = ISLAND_COMPACT_HORIZONTAL_MARGIN
        layout.setContentsMargins(margins, 0, margins, 0)
        layout.setSpacing(10)
        self.icon = Icon("volume-2", 18, "on_island", self, theme_manager)
        layout.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignVCenter)
        self.bar = StyleBar(theme_manager, self)
        layout.addWidget(self.bar, 1, Qt.AlignmentFlag.AlignVCenter)
        self.value_label = QLabel("0%", self)
        self.value_label.setMinimumWidth(54)
        self.value_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        layout.addWidget(self.value_label, 0, Qt.AlignmentFlag.AlignVCenter)
        self._kind = "volume"
        self.set_bar("volume", 0, False, style_for("float"))

    def set_style(self, style_id: object) -> None:
        self.spec = style_for(style_id)
        self.bar.set_style(self.spec.id)
        self._apply_font()
        self._apply_colors()
        margin = style_density_margin(self.spec, ISLAND_COMPACT_HORIZONTAL_MARGIN)
        self.layout().setContentsMargins(margin, 0, margin, 0)

    def _apply_font(self) -> None:
        family = style_font_family(self.spec)
        font = QFont(family) if family else QFont()
        font.setPointSize(12)
        self.value_label.setFont(font)

    def _apply_colors(self) -> None:
        if self.spec.id == "float":
            return
        # Palette role keeps C6 contrast checks happy in custom-painted views.
        palette = self.value_label.palette()
        palette.setColor(
            palette.ColorRole.WindowText,
            QColor(self.theme_manager.theme.colors["on_island"]),
        )
        self.value_label.setPalette(palette)

    def set_bar(self, kind: str, value: int, muted: bool, spec) -> None:
        self._kind = kind
        self.spec = spec
        icon_name = "sun" if kind == "brightness" else (
            "volume-x" if muted else "volume-2"
        )
        self.icon.name = icon_name
        self.icon.setAccessibleName(icon_name)
        self.icon.set_role("on_island")
        self.icon._render()
        self.bar.set_style(spec.id)
        self.bar.set_value(value, muted)
        self.value_label.setText(
            text("island_muted") if muted and kind == "volume"
            else f"{value}%"
        )
        self.value_label.setAccessibleName(self.value_label.text())
        self.setAccessibleName(
            text("island_bar_brightness") if kind == "brightness"
            else text("island_bar_volume")
        )
        self._apply_font()
        self._apply_colors()
        margin = style_density_margin(spec, ISLAND_COMPACT_HORIZONTAL_MARGIN)
        self.layout().setContentsMargins(margin, 0, margin, 0)
        self.update()


class IslandView(QWidget):
    drop_files = Signal(list)
    expand_module_requested = Signal(str)

    def __init__(
        self,
        theme_manager,
        phone: PhoneModule,
        now: NowModule,
        system: SystemModule,
        parent=None,
        additional_modules: dict[str, QWidget] | None = None,
    ) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.modules = {"phone": phone, "now": now, "system": system}
        self.modules.update(additional_modules or {})
        self.setProperty("role", "island-content")
        self._state = IslandState.COMPACT
        self._peek_module: str | None = None
        self._peek_kind: str | None = None
        self._bar_kind: str | None = None
        self._bar_value = 0
        self._bar_muted = False
        self._style_id = "float"
        self._icons_enabled = True
        self._priority_mode = "auto"
        self.spec = style_for("float")
        self._enabled_modules = ("phone", "now", "system")
        self._controller = None
        self._last_media_title = ""
        self._last_snapshot: Snapshot | None = None
        self._privacy_status = PrivacySnapshot()
        self._privacy_dots_enabled = True
        self._module_priorities: dict[str, int] = {}
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.theme_manager.theme_changed.connect(self.update)

        self.glance_icon = QLabel()
        self.glance_label = QLabel()
        self.activity_label = QLabel()
        self.glance_icon.setAccessibleName(text("island_glance_icon"))
        self.glance_label.setAccessibleName(text("island_glance"))
        self.activity_label.setAccessibleName(text("island_glance"))
        for widget in (
            self.glance_icon, self.glance_label, self.activity_label,
        ):
            widget.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
            )
        compact = QWidget()
        self._compact = compact
        compact.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        compact_layout = QHBoxLayout(compact)
        self._compact_layout = compact_layout
        compact_layout.setContentsMargins(
            ISLAND_COMPACT_HORIZONTAL_MARGIN,
            0,
            ISLAND_COMPACT_HORIZONTAL_MARGIN,
            0,
        )
        compact_layout.addWidget(self.glance_icon)
        compact_layout.addWidget(self.glance_label, 1)
        compact_layout.addWidget(self.activity_label, 1)
        self.activity_label.hide()

        self.dot = _IslandDot(theme_manager)
        self.dot.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.dot_page = QWidget()
        self.dot_page.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        dot_layout = QHBoxLayout(self.dot_page)
        dot_layout.setContentsMargins(0, 0, 0, 0)
        dot_layout.addWidget(self.dot, alignment=Qt.AlignmentFlag.AlignCenter)

        self.preview = IslandPreview(theme_manager, self)
        self.preview.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        self.phone_peek_label = QLabel()
        self.phone_peek_label.setAccessibleName(text("island_phone_peek"))
        self.phone_peek_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        self.phone_peek = QWidget()
        self.phone_peek.setFixedHeight(ISLAND_PHONE_PEEK_HEIGHT)
        self.phone_peek.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        phone_layout = QHBoxLayout(self.phone_peek)
        phone_layout.setContentsMargins(16, 0, 16, 0)
        phone_layout.addWidget(self.phone_peek_label)

        self.module_peek_label = QLabel()
        self.module_peek_label.setAccessibleName(text("island_module_peek"))
        self.module_peek_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.module_peek_label.setWordWrap(True)
        self.module_peek_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )

        self.bar_page = _BarPage(theme_manager, self)
        self.tabs = QWidget()
        tabs_layout = QGridLayout(self.tabs)
        tabs_layout.setContentsMargins(0, 0, 0, 0)
        tabs_layout.setHorizontalSpacing(ISLAND_TAB_GAP)
        tabs_layout.setVerticalSpacing(ISLAND_TAB_GAP)
        self.tab_buttons: dict[str, IconChip] = {}
        for module, label_key, icon_name in (
            ("phone", "island_module_phone", "smartphone"),
            ("now", "island_module_now", "music"),
            ("system", "island_module_system", "cpu"),
            ("home", "island_module_home", "house"),
            ("controls", "island_module_controls", "sliders-horizontal"),
            ("apps", "island_module_apps", "app-window"),
            ("settings", "island_module_settings", "settings"),
            ("timers", "island_module_timers", "timer"),
            ("clipboard", "island_module_clipboard", "clipboard"),
            ("shelf", "island_module_shelf", "folder-down"),
            ("scenes", "island_module_scenes", "clapperboard"),
        ):
            button = IconChip(
                icon_name,
                text(label_key),
                theme_manager,
                text("island_tab_description").format(
                    module=text(label_key),
                ),
                self.tabs,
            )
            button.clicked.connect(
                lambda checked=False, selected=module:
                self._select_tab(selected)
            )
            self.tab_buttons[module] = button
        buttons = tuple(self.tab_buttons.values())
        for button in buttons:
            button.set_group_buttons(buttons)
        self._layout_tabs()

        self.module_stack = QStackedWidget()
        for module in self.modules.values():
            self.module_stack.addWidget(module)
        expanded = QWidget()
        self.expanded = expanded
        expanded_layout = QVBoxLayout(expanded)
        expanded_layout.setContentsMargins(
            ISLAND_EXPANDED_HORIZONTAL_MARGIN,
            ISLAND_EXPANDED_VERTICAL_MARGIN,
            ISLAND_EXPANDED_HORIZONTAL_MARGIN,
            ISLAND_EXPANDED_VERTICAL_MARGIN,
        )
        expanded_layout.setSpacing(ISLAND_TAB_GAP)
        expanded_layout.addWidget(self.module_stack, 1)
        expanded_layout.addWidget(self.tabs)

        self.stack = QStackedWidget(self)
        self._pages = (
            compact, self.dot_page, self.preview,
            self.phone_peek, self.module_peek_label,
        )
        for page in (*self._pages, self.bar_page, expanded):
            self.stack.addWidget(page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.stack)
        self._fade = _FadeOverlay(self)
        self._privacy_overlay = _PrivacyOverlay(self)
        self._privacy_overlay.setGeometry(self.rect())
        self._privacy_overlay.raise_()
        self.theme_manager.theme_changed.connect(self._privacy_overlay.update)

    def set_controller(self, controller) -> None:
        self._controller = controller

    def set_style(self, style_id: object) -> None:
        spec = style_for(style_id)
        if spec.id == self._style_id:
            self.spec = spec
            return
        self._style_id = spec.id
        self.spec = spec
        self.preview.set_style(spec.id)
        self.bar_page.set_style(spec.id)
        family = style_font_family(spec)
        for widget in (
            self.glance_label,
            self.activity_label,
            self.phone_peek_label,
            self.bar_page.value_label,
        ):
            font_for = QFont(family) if family else QFont()
            font_for.setPointSize(widget.font().pointSize() or 10)
            widget.setFont(font_for)
        if self._state is IslandState.COMPACT and spec.resting == "pods":
            self.activity_label.show()
        else:
            self.activity_label.hide()
        margin = style_density_margin(spec, ISLAND_COMPACT_HORIZONTAL_MARGIN)
        if self._state is not IslandState.EXPANDED:
            self._compact_layout.setContentsMargins(margin, 0, margin, 0)
        self._layout_tabs()
        self.update()

    def prepare_transition(self) -> None:
        self._fade.hide()
        image = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        self.render(painter, QPoint())
        painter.end()
        self._fade.set_image(image)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fade.setGeometry(self.rect())
        self._privacy_overlay.setGeometry(self.rect())
        self._privacy_overlay.raise_()
        self._layout_tabs()

    def set_tab_icons(self, enabled: bool) -> None:
        self._icons_enabled = enabled
        for button in self.tab_buttons.values():
            button.set_icons_enabled(enabled)
        self._layout_tabs()

    def set_priority_mode(self, mode: object) -> None:
        selected = mode if mode in {"auto", "order"} else "auto"
        if selected == self._priority_mode:
            return
        self._priority_mode = selected
        self.refresh_glance()

    def _layout_tabs(self) -> None:
        if not hasattr(self, "tab_buttons"):
            return
        layout = self.tabs.layout()
        while layout.count():
            layout.takeAt(0)
        buttons = [
            self.tab_buttons[module]
            for module in self._enabled_modules
            if module in self.tab_buttons
        ]
        count = len(buttons)
        if self.width() <= ISLAND_TAB_NARROW_WIDTH:
            if self._icons_enabled:
                columns = 2 if count <= 4 else ISLAND_TAB_COLUMNS
            else:
                columns = 2
        else:
            columns = ISLAND_TAB_COLUMNS if self._icons_enabled else 3
        columns = max(1, min(columns, max(1, count)))
        for index, button in enumerate(buttons):
            layout.addWidget(button, index // columns, index % columns)
        layout.activate()

    def set_transition_opacity(self, opacity: float) -> None:
        self._fade.set_opacity(opacity)

    def finish_transition(self) -> None:
        self._fade.set_opacity(0.0)

    def set_glance(self, module: str, label: str, icon: str) -> None:
        self.glance_icon.setText(icon)
        self.glance_icon.setAccessibleName(icon)
        display = style_label(label, self.spec)
        self.glance_label.setText(display)
        self.glance_label.setToolTip(display)
        self.glance_label.setAccessibleDescription(display)

    def refresh_glance(self) -> None:
        snapshot = self._last_snapshot
        glance_data = {}
        for module in self._enabled_modules:
            widget = self.modules.get(module)
            if widget is None:
                continue
            try:
                if module == "system":
                    if snapshot is None:
                        continue
                    glance_data[module] = widget.glance(snapshot)
                else:
                    glance_data[module] = widget.glance()
            except Exception:
                continue
        self._module_priorities = {
            module: data[1] for module, data in glance_data.items()
        }
        if not glance_data:
            return
        selected = winning_glance(
            self._enabled_modules,
            {module: value[1] for module, value in glance_data.items()},
            self._priority_mode,
        )
        if selected is None or selected not in glance_data:
            selected = next(iter(glance_data))
        label, _priority, icon = glance_data[selected]
        self.set_glance(selected, label, icon)

    def has_active_module_priority(self, threshold: int) -> bool:
        return any(
            priority > threshold
            for priority in self._module_priorities.values()
        )

    def update_snapshot(self, snapshot: Snapshot) -> None:
        self._last_snapshot = snapshot
        privacy_changed = self._privacy_status != snapshot.privacy
        self.dot.set_privacy(
            snapshot.privacy.available,
            snapshot.privacy.camera,
            snapshot.privacy.microphone,
        )
        self._privacy_status = snapshot.privacy
        if privacy_changed:
            self._privacy_overlay.update()
        for module in self.modules.values():
            module.update_snapshot(snapshot)
        self.refresh_glance()
        media = snapshot.media
        self._last_media_title = media.title or text("nothing_playing")
        self.activity_label.setText(
            style_label(self._last_media_title, self.spec)
        )
        self.activity_label.setAccessibleName(self._last_media_title)
        self.preview.set_content(
            media.title,
            media.artist,
            IslandPreview.decode_art(media.art),
            media.position_ms,
            media.duration_ms,
        )
        self.phone_peek_label.setText(
            style_label(self.modules["phone"].glance()[0], self.spec)
        )

    def set_state(
        self,
        state: IslandState,
        *,
        active_module: str,
        peek_module: str | None,
        enabled_modules: tuple[str, ...],
        peek_kind: str | None = None,
        bar_kind: str | None = None,
        bar_value: int = 0,
        bar_muted: bool = False,
        style_id: str = "float",
    ) -> None:
        self.set_style(style_id)
        self._state = state
        self._peek_kind = peek_kind
        self._bar_kind = bar_kind
        self._bar_value = bar_value
        self._bar_muted = bar_muted
        self._peek_module = peek_module
        self._enabled_modules = enabled_modules or ("phone",)
        self.dot.setVisible(state is IslandState.MINIMAL)
        self._privacy_overlay.setVisible(state is not IslandState.MINIMAL)
        for module, button in self.tab_buttons.items():
            button.setVisible(module in self._enabled_modules)
            button.setChecked(module == active_module)
            button.refresh_accessibility()
        if state is IslandState.MINIMAL:
            self.stack.setCurrentWidget(self.dot_page)
        elif state is IslandState.PEEK and peek_kind == "bar":
            self.bar_page.set_bar(
                bar_kind or "volume", bar_value, bar_muted, self.spec,
            )
            self.stack.setCurrentWidget(self.bar_page)
        elif state is IslandState.PEEK:
            if peek_module == "phone":
                self.stack.setCurrentWidget(self.phone_peek)
            elif peek_module == "now":
                self.stack.setCurrentWidget(self.preview)
            else:
                module = self.modules.get(peek_module or "")
                peek_text = getattr(module, "peek_text", None)
                if callable(peek_text):
                    self.module_peek_label.setText(
                        style_label(peek_text(), self.spec)
                    )
                elif module is not None:
                    self.module_peek_label.setText(
                        style_label(module.glance()[0], self.spec)
                    )
                self.stack.setCurrentWidget(self.module_peek_label)
        elif state is IslandState.EXPANDED:
            module = (
                active_module
                if active_module in self._enabled_modules
                else self._enabled_modules[0]
            )
            widget = self.modules.get(module)
            if widget is not None:
                self.module_stack.setCurrentWidget(widget)
            self.stack.setCurrentWidget(self.expanded)
        else:
            self.stack.setCurrentWidget(self._pages[0])
        if state is IslandState.COMPACT and self.spec.resting == "pods":
            self.activity_label.show()
        else:
            self.activity_label.hide()
        self.module_stack.layout().activate()
        self._layout_tabs()
        self.expanded.layout().activate()
        if state is IslandState.EXPANDED:
            set_visual_tab_order(self)
        self._privacy_overlay.update()
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        spec = self.spec
        if spec.shape == "bare":
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            colors = self.theme_manager.theme.colors
            if self._state is IslandState.EXPANDED:
                fill = QColor(colors["island"])
                fill.setAlpha(round(255 * island_opacity(self.theme_manager.theme) * 0.94))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(fill)
                painter.drawRoundedRect(QRectF(self.rect()), 2, 2)
            line = QColor(colors.get("glow", colors["accent"]))
            line.setAlpha(230)
            painter.setPen(QPen(line, 2))
            margin = 10
            y = self.height() - 5 if self._state is not IslandState.EXPANDED else 4
            painter.drawLine(margin, y, self.width() - margin, y)
            painter.end()
        elif spec.id == "notch" and self._state is IslandState.COMPACT:
            # The notch's rounded bottom corners leave the top corners flat.
            pass
    def set_privacy_dots_enabled(self, enabled: bool) -> None:
        self._privacy_dots_enabled = bool(enabled)
        self.dot.set_privacy_enabled(enabled)
        self._privacy_overlay.update()
        self.update()

    def privacy_dot_kinds(self) -> tuple[str, ...]:
        if not getattr(self, "_privacy_dots_enabled", True):
            return ()
        status = getattr(self, "_privacy_status", None)
        if status is None or not status.available:
            return ()
        return tuple(
            kind for kind, active in (
                ("camera", status.camera),
                ("microphone", status.microphone),
            )
            if active
        )

    def privacy_dot_shapes(self) -> tuple[tuple[str, str], ...]:
        return tuple(
            (kind, "circle" if kind == "camera" else "rounded-square")
            for kind in self.privacy_dot_kinds()
        )

    def _draw_privacy_dots(self, painter: QPainter) -> None:
        dots = self.privacy_dot_shapes()
        if not dots or self._state is IslandState.MINIMAL:
            painter.end()
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = PRIVACY_DOT_SIZE
        gap = PRIVACY_DOT_GAP
        total_width = size * len(dots) + gap * (len(dots) - 1)
        if self._state is IslandState.COMPACT:
            x = self.width() - total_width - PRIVACY_DOT_INSET
            y = (self.height() - size) / 2
        else:
            x = self.width() - total_width - PRIVACY_DOT_INSET
            y = PRIVACY_DOT_INSET
        for kind, shape_kind in dots:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self.theme_manager.color(
                "success" if kind == "camera" else "warning",
            ))
            shape = QRectF(x, y, size, size)
            if shape_kind == "circle":
                painter.drawEllipse(shape)
            else:
                painter.drawRoundedRect(shape, PRIVACY_DOT_RADIUS, PRIVACY_DOT_RADIUS)
            x += size + gap
        painter.end()

    def _shelf_accepts_drop(self) -> bool:
        if "shelf" not in self._enabled_modules:
            return False
        module = self.modules.get("shelf")
        return bool(getattr(module, "accepts_drop", False))

    def dragEnterEvent(self, event) -> None:
        if self._shelf_accepts_drop() and event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event) -> None:
        if self._shelf_accepts_drop() and event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        event.ignore()

    def dropEvent(self, event) -> None:
        if not self._shelf_accepts_drop() or not event.mimeData().hasUrls():
            event.ignore()
            return
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile() and url.toLocalFile()
        ]
        if paths:
            self.drop_files.emit(paths)
            self.expand_module_requested.emit("shelf")
        event.acceptProposedAction()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._controller is not None:
            self._controller.click()
            event.accept()
            return
        super().mousePressEvent(event)

    def enterEvent(self, event) -> None:
        if self._controller is not None:
            self._controller.pointer_enter()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if self._controller is not None:
            self._controller.pointer_leave()
        super().leaveEvent(event)

    def _select_tab(self, module: str) -> None:
        for name, button in self.tab_buttons.items():
            button.setChecked(name == module)
        self._select_module(module)

    def _select_module(self, module: str) -> None:
        if self._controller is not None:
            self._controller.select_tab(module)


class _IslandDot(QWidget):
    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.setFixedSize(ISLAND_DOT_SIZE, ISLAND_DOT_SIZE)
        self.privacy_enabled = True
        self.camera = False
        self.microphone = False
        self.theme_manager.theme_changed.connect(self.update)

    def set_privacy(self, available: bool, camera: bool, microphone: bool) -> None:
        self.camera = bool(available and camera)
        self.microphone = bool(available and microphone)
        self.update()

    def set_privacy_enabled(self, enabled: bool) -> None:
        self.privacy_enabled = bool(enabled)
        self.update()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        if not self.privacy_enabled or not (self.camera or self.microphone):
            painter.setBrush(self.theme_manager.color("accent"))
            painter.drawEllipse(self.rect())
            return
        active = []
        if self.camera:
            active.append(("camera", self.theme_manager.color("success")))
        if self.microphone:
            active.append(("microphone", self.theme_manager.color("warning")))
        size = PRIVACY_MINIMAL_DOT_SIZE
        gap = PRIVACY_DOT_GAP
        total_width = size * len(active) + gap * (len(active) - 1)
        x = (self.width() - total_width) / 2
        y = (self.height() - size) / 2
        for kind, color in active:
            painter.setBrush(color)
            shape = QRectF(x, y, size, size)
            if kind == "camera":
                painter.drawEllipse(shape)
            else:
                painter.drawRoundedRect(shape, PRIVACY_DOT_RADIUS, PRIVACY_DOT_RADIUS)
            x += size + gap
