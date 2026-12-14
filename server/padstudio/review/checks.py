from __future__ import annotations

from collections import Counter
from math import isqrt, pow

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractSlider, QComboBox, QLineEdit, QSpinBox, QWidget,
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


def rounded_interior_is_opaque(image: QImage, radius: int) -> bool:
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
    for y in range(1, height - 1):
        left, right = 1, width - 1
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
        opaque += alpha.count(255)
    return total > 0 and opaque / total >= 0.999


def has_transparent_rounded_corners(image: QImage) -> bool:
    if image.isNull():
        return False
    corners = (
        (0, 0), (image.width() - 1, 0),
        (0, image.height() - 1), (image.width() - 1, image.height() - 1),
    )
    center = image.pixelColor(image.width() // 2, image.height() // 2)
    return all(image.pixelColor(x, y).alpha() == 0 for x, y in corners) and center.alpha() == 255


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
            if child.width() < minimum or child.height() < minimum:
                failures.append(
                    f"{child.objectName() or child.metaObject().className()}:"
                    f"{child.width()}x{child.height()}"
                )
    return failures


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
        if timer.isActive() and timer.interval() < minimum_ms
    ]
