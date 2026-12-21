from __future__ import annotations

from collections import Counter
from math import isqrt, pow

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPalette
from PySide6.QtWidgets import (
    QApplication, QAbstractButton, QAbstractScrollArea, QAbstractSlider,
    QComboBox, QLineEdit, QScrollBar, QSpinBox, QWidget,
)

from ..ui.focus import (
    interactive_controls, tab_focusable_controls, visual_order,
)


def _luminance(color: QColor) -> float:
    values = []
    for channel in (color.red(), color.green(), color.blue()):
        value = channel / 255.0
        values.append(
            value / 12.92 if value <= 0.04045
            else pow((value + 0.055) / 1.055, 2.4)
        )
    return 0.2126 * values[0] + 0.7152 * values[1] + 0.0722 * values[2]


def contrast_ratio(foreground: QColor, background: QColor) -> float:
    high, low = sorted(
        (_luminance(foreground), _luminance(background)), reverse=True
    )
    return (high + 0.05) / (low + 0.05)


def rounded_interior_is_opaque(
    image: QImage, radius: int, minimum_alpha: int = 255,
) -> bool:
    if image.isNull() or image.width() < radius * 2 or image.height() < radius * 2:
        return False
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    pixels = memoryview(image.constBits()).cast("B")
    stride = image.bytesPerLine()
    width = image.width()
    height = image.height()
    opaque = 0
    total = 0
    corner_radius = radius - 2
    for y in range(2, height - 2):
        left, right = 2, width - 2
        if y < radius or y >= height - radius:
            cy = radius if y < radius else height - radius - 1
            extent = isqrt(max(0, corner_radius ** 2 - (y - cy) ** 2))
            left = max(left, radius - extent)
            right = min(right, width - radius + extent)
        if left >= right:
            continue
        start = y * stride + left * 4 + 3
        end = y * stride + right * 4 + 3
        alpha = bytes(pixels[start:end:4])
        total += len(alpha)
        opaque += sum(value >= minimum_alpha for value in alpha)
    return total > 0 and opaque / total >= 0.999


def has_transparent_rounded_corners(image: QImage) -> bool:
    if image.isNull():
        return False
    corners = (
        (0, 0), (image.width() - 1, 0),
        (0, image.height() - 1), (image.width() - 1, image.height() - 1),
    )
    center = image.pixelColor(image.width() // 2, image.height() // 2)
    return all(image.pixelColor(x, y).alpha() == 0 for x, y in corners) and center.alpha() > 0


def window_matches_shape(window: QWidget, image: QImage) -> bool:
    rect = window.rect()
    scale = image.devicePixelRatio()
    return (
        image.width() == round(rect.width() * scale)
        and image.height() == round(rect.height() * scale)
        and rect == QRect(0, 0, rect.width(), rect.height())
        and has_transparent_rounded_corners(image)
    )


def clipped_children(root: QWidget) -> list[str]:
    failures: list[str] = []
    stack = [root]
    while stack:
        parent = stack.pop()
        bounds = parent.rect()
        for child in parent.findChildren(
            QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly
        ):
            stack.append(child)
            if not child.isVisible() or child.width() <= 0 or child.height() <= 0:
                continue
            scroll_area = parent.parentWidget()
            if (
                isinstance(scroll_area, QAbstractScrollArea)
                and scroll_area.viewport() is parent
                and scroll_area.widget() is child
            ):
                continue
            if not bounds.contains(child.geometry()):
                failures.append(child.objectName() or child.metaObject().className())
    return failures


def overlapping_siblings(root: QWidget) -> list[tuple[str, str]]:
    failures: list[tuple[str, str]] = []
    stack = [root]
    while stack:
        parent = stack.pop()
        children = [
            child for child in parent.findChildren(
                QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly
            )
            if child.isVisible() and child.width() > 0 and child.height() > 0
            and _has_text_or_action(child)
        ]
        stack.extend(parent.findChildren(
            QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly
        ))
        for index, first in enumerate(children):
            for second in children[index + 1:]:
                if first.geometry().intersects(second.geometry()):
                    failures.append((
                        first.objectName() or first.metaObject().className(),
                        second.objectName() or second.metaObject().className(),
                    ))
    return failures


def _has_text_or_action(widget: QWidget) -> bool:
    if isinstance(widget, (QAbstractButton, QComboBox, QLineEdit, QSpinBox, QAbstractSlider)):
        return True
    return bool(getattr(widget, "text", lambda: "")())


def small_hit_areas(root: QWidget, minimum: int) -> list[str]:
    failures = []
    stack = [root]
    while stack:
        parent = stack.pop()
        children = parent.findChildren(
            QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly
        )
        stack.extend(children)
        for child in children:
            if not child.isVisible() or not isinstance(
                child, (QAbstractButton, QComboBox, QLineEdit, QSpinBox, QAbstractSlider)
            ):
                continue
            if isinstance(child, QScrollBar):
                continue
            required_height = 24 if child.metaObject().className() == "Toggle" else minimum
            if child.width() < minimum or child.height() < minimum:
                segment_hit_area = (
                    child.property("role") == "segment"
                    and child.width() >= minimum
                    and child.height() >= 30
                )
                if segment_hit_area or (
                    child.width() >= 44 and child.height() >= required_height
                ):
                    continue
                failures.append(
                    f"{child.objectName() or child.metaObject().className()}:"
                    f"{child.width()}x{child.height()}"
                )
    return failures


def focus_ring_and_tab_order(
    root: QWidget, accent: QColor, minimum_pixels: int = 40,
) -> dict:
    controls = [
        control for control in interactive_controls(root)
        if control.property("role") != "segment" or control.isChecked()
    ]
    tab_controls = tab_focusable_controls(controls)
    tab_order = _focus_chain_order(root, tab_controls)
    visual_controls = visual_order(root, tab_controls)
    pixel_counts: dict[str, int] = {}
    non_tab_stops = [
        _widget_label(control) for control in controls
        if not control.focusPolicy() & Qt.FocusPolicy.TabFocus
    ]
    failures: list[str] = [
        f"{name}: interactive widget is not reachable by Tab"
        for name in non_tab_stops
    ]
    app = QApplication.instance()
    if app is None:
        failures.append("QApplication is unavailable")
        controls = []
        tab_order = []
    if app is not None:
        original_focus = app.focusWidget()
        original_active_window = app.activeWindow()
        target_window = root.window()
        target_window.activateWindow()
        target_window.raise_()
        app.processEvents()
        original_policies = [
            (control, control.focusPolicy()) for control in controls
        ]
        scroll_positions = [
            (
                area, area.horizontalScrollBar().value(),
                area.verticalScrollBar().value(),
            )
            for area in root.findChildren(QAbstractScrollArea)
        ]
        measurement_order = (
            *tab_order,
            *(candidate for candidate in controls if candidate not in tab_controls),
        )
        try:
            for control in measurement_order:
                name = _widget_label(control)
                control.clearFocus()
                app.processEvents()
                unfocused = control.grab().toImage()
                control.setFocus(Qt.FocusReason.TabFocusReason)
                app.processEvents()
                if not control.hasFocus():
                    target_window.activateWindow()
                    target_window.raise_()
                    control.setFocus(Qt.FocusReason.TabFocusReason)
                    app.processEvents()
                focused = control.grab().toImage()
                ring_color = (
                    control.palette().color(QPalette.ColorRole.HighlightedText)
                    if control.property("role") in {"segment", "icon-chip"}
                    and control.isChecked()
                    else accent
                )
                pixel_counts[name] = _accent_border_changes(
                    unfocused, focused, ring_color,
                )
                if pixel_counts[name] < minimum_pixels:
                    failures.append(
                        f"{name}: {pixel_counts[name]} changed border pixels"
                    )
        finally:
            if (
                original_focus is not None
                and original_focus.isVisible()
                and original_focus.isEnabled()
            ):
                original_focus.setFocus(Qt.FocusReason.OtherFocusReason)
            else:
                current_focus = app.focusWidget()
                if current_focus is not None:
                    current_focus.clearFocus()
            if (
                original_active_window is not None
                and original_active_window.isVisible()
            ):
                original_active_window.activateWindow()
            for control, policy in original_policies:
                control.setFocusPolicy(policy)
            for area, horizontal, vertical in scroll_positions:
                area.horizontalScrollBar().setValue(horizontal)
                area.verticalScrollBar().setValue(vertical)
            app.processEvents()

    tab_names = [_widget_label(control) for control in tab_order]
    visual_names = [_widget_label(control) for control in visual_controls]
    if tab_names != visual_names:
        failures.append("tab order differs from visual order")
    return {
        "passed": not failures,
        "tab_order": tab_names,
        "visual_order": visual_names,
        "focus_ring_pixels": pixel_counts,
        "not_tab_stops": non_tab_stops,
        "failures": failures,
    }


def _focus_chain_order(
    root: QWidget, controls: list[QWidget],
) -> list[QWidget]:
    control_ids = {id(control) for control in controls}
    ordered = []
    current = root.nextInFocusChain()
    while current is not root and current is not None:
        if id(current) in control_ids:
            ordered.append(current)
        current = current.nextInFocusChain()
    ordered_ids = {id(control) for control in ordered}
    ordered.extend(
        control for control in controls if id(control) not in ordered_ids
    )
    return ordered


def _widget_label(widget: QWidget) -> str:
    return (
        widget.objectName()
        or widget.accessibleName()
        or getattr(widget, "text", lambda: "")()
        or widget.metaObject().className()
    )


def _accent_border_changes(
    before: QImage, focused: QImage, accent: QColor,
) -> int:
    if before.isNull() or focused.isNull() or before.size() != focused.size():
        return 0
    before = before.convertToFormat(QImage.Format.Format_RGBA8888)
    focused = focused.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = before.width(), before.height()
    band = max(3, round(4 * focused.devicePixelRatio()))
    accent_rgb = (accent.red(), accent.green(), accent.blue())

    def distance(color: QColor) -> int:
        return sum(
            (channel - target) ** 2
            for channel, target in zip(
                (color.red(), color.green(), color.blue()), accent_rgb
            )
        )

    changed = 0
    for y in range(height):
        for x in range(width):
            if x >= band and x < width - band and y >= band and y < height - band:
                continue
            old = before.pixelColor(x, y)
            new = focused.pixelColor(x, y)
            if distance(old) - distance(new) >= 400:
                changed += 1
    return changed


def low_contrast_text(
    root: QWidget, image: QImage, minimum: float = 4.5,
) -> list[str]:
    failures = []
    stack = [root]
    scale = image.devicePixelRatio()
    while stack:
        parent = stack.pop()
        children = parent.findChildren(
            QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly
        )
        stack.extend(children)
        for child in children:
            if not child.isVisible() or not _has_text_or_action(child):
                continue
            palette = child.palette()
            foreground = palette.color(child.foregroundRole())
            if foreground.alpha() < 255:
                continue
            direct_background = palette.color(child.backgroundRole())
            if direct_background.alpha() == 255:
                if contrast_ratio(foreground, direct_background) >= minimum:
                    continue
            origin = child.mapTo(root, QPoint(0, 0))
            left = max(0, round(origin.x() * scale))
            top = max(0, round(origin.y() * scale))
            right = min(image.width(), round((origin.x() + child.width()) * scale))
            bottom = min(image.height(), round((origin.y() + child.height()) * scale))
            pixels = Counter(
                image.pixelColor(x, y).rgba()
                for y in range(top, bottom, max(1, round(2 * scale)))
                for x in range(left, right, max(1, round(2 * scale)))
                if image.pixelColor(x, y).alpha() == 255
            )
            if not pixels:
                continue
            background = QColor.fromRgba(pixels.most_common(1)[0][0])
            if contrast_ratio(foreground, background) < minimum:
                failures.append(child.objectName() or child.metaObject().className())
    return failures


def active_fast_timers(root: QWidget, minimum_ms: int = 1000) -> list[int]:
    return [
        timer.interval()
        for timer in root.findChildren(QTimer)
        if (
            timer.isActive()
            and not timer.isSingleShot()
            and timer.interval() < minimum_ms
        )
    ]
