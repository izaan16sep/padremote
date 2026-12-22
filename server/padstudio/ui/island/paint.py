from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

from ..metrics import (
    ISLAND_BORDER_ALPHA,
    ISLAND_BORDER_WIDTH,
    ISLAND_GLASS_MIN_OPACITY,
    ISLAND_PERCENT_SCALE,
)
from .styles import IslandStyleSpec, shape_for


def shell_rect(
    rect: QRectF, spec: IslandStyleSpec, shape_override: str = "auto",
) -> QRectF:
    """Inset a little when a style paints a soft shadow inside its window."""
    if spec.shadow and shape_for(spec, shape_override) != "bare":
        return rect.adjusted(3, 3, -3, -3)
    return QRectF(rect)


def style_path(
    rect: QRectF, spec: IslandStyleSpec, radius: float, *,
    shape_override: str = "auto", edge: str = "top",
) -> QPainterPath:
    path = QPainterPath()
    shape = shape_for(spec, shape_override)
    if shape == "notch":
        left, top = rect.left(), rect.top()
        right, bottom = rect.right(), rect.bottom()
        r = max(0.0, min(radius, rect.width() / 2.0, rect.height() / 2.0))
        if edge == "bottom":
            path.moveTo(left + r, top)
            path.lineTo(right - r, top)
            path.quadTo(right, top, right, top + r)
            path.lineTo(right, bottom)
            path.lineTo(left, bottom)
            path.lineTo(left, top + r)
            path.quadTo(left, top, left + r, top)
        elif edge == "left":
            path.moveTo(left, top)
            path.lineTo(right - r, top)
            path.quadTo(right, top, right, top + r)
            path.lineTo(right, bottom - r)
            path.quadTo(right, bottom, right - r, bottom)
            path.lineTo(left, bottom)
        elif edge == "right":
            path.moveTo(left + r, top)
            path.lineTo(right, top)
            path.lineTo(right, bottom)
            path.lineTo(left + r, bottom)
            path.quadTo(left, bottom, left, bottom - r)
            path.lineTo(left, top + r)
            path.quadTo(left, top, left + r, top)
        else:
            path.moveTo(left, top)
            path.lineTo(right, top)
            path.lineTo(right, bottom - r)
            path.quadTo(right, bottom, right - r, bottom)
            path.lineTo(left + r, bottom)
            path.quadTo(left, bottom, left, bottom - r)
        path.closeSubpath()
        return path
    if shape == "rounded" and radius <= 0:
        path.addRect(rect)
        return path
    path.addRoundedRect(rect, max(0.0, radius), max(0.0, radius))
    return path


def island_opacity(theme) -> float:
    return (
        max(ISLAND_GLASS_MIN_OPACITY, min(1.0, theme.glass_opacity))
        if theme.material in {"glass", "acrylic"}
        else 1.0
    )


def paint_island_shell(
    painter: QPainter,
    rect: QRectF,
    theme,
    spec: IslandStyleSpec,
    radius: float,
    *,
    opacity: float | None = None,
    border_alpha: int = ISLAND_BORDER_ALPHA,
    selected_outline: bool = True,
    shape_override: str = "auto",
    edge: str = "top",
    paint_fill: bool = True,
) -> None:
    """Paint an Island surface/peek/preview shell in the current theme look.

    The Float branch is intentionally the exact painting sequence used before
    M33.3 so today's default Island stays pixel-for-pixel the same.
    """
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    colors = theme.colors

    if spec.id == "float" and shape_override == "auto":
        alpha = island_opacity(theme) if opacity is None else opacity
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        if paint_fill:
            painter.setCompositionMode(
                QPainter.CompositionMode.CompositionMode_Source
            )
            fill = QColor(colors["island"])
            fill.setAlpha(round(255 * alpha))
            painter.fillPath(path, fill)
        border = QColor(colors["on_island"])
        border.setAlpha(
            round(255 * border_alpha / ISLAND_PERCENT_SCALE)
        )
        border_rect = rect.adjusted(
            ISLAND_BORDER_WIDTH / 2,
            ISLAND_BORDER_WIDTH / 2,
            -ISLAND_BORDER_WIDTH / 2,
            -ISLAND_BORDER_WIDTH / 2,
        )
        painter.setPen(QPen(border, ISLAND_BORDER_WIDTH))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(
            border_rect,
            max(0, radius - ISLAND_BORDER_WIDTH / 2),
            max(0, radius - ISLAND_BORDER_WIDTH / 2),
        )
        painter.restore()
        return

    shape = shape_for(spec, shape_override)
    if shape == "bare":
        painter.restore()
        return

    if spec.shadow:
        shadow = QColor(0, 0, 0, 72)
        shadow_path = style_path(
            rect.translated(0, 2), spec, radius,
            shape_override=shape_override, edge=edge,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shadow)
        painter.drawPath(shadow_path)

    path = style_path(
        rect, spec, radius, shape_override=shape_override, edge=edge,
    )
    alpha = island_opacity(theme) if opacity is None else opacity
    if paint_fill:
        fill = QColor(colors["island"])
        fill.setAlpha(round(255 * alpha))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawPath(path)

    if spec.id == "twin":
        # A subtle inner pod split, still drawn from look colour roles.
        inset = rect.adjusted(4, 4, -4, -4)
        gap = 3.0
        mid = inset.center().x()
        pod_color = QColor(colors.get("raised", colors["island"]))
        pod_color.setAlpha(70)
        painter.setBrush(pod_color)
        painter.setPen(Qt.PenStyle.NoPen)
        left = QRectF(inset.left(), inset.top(), mid - gap / 2 - inset.left(), inset.height())
        right = QRectF(mid + gap / 2, inset.top(), inset.right() - mid - gap / 2, inset.height())
        pod_radius = max(0.0, min(left.height() / 2.0, radius - 4))
        painter.drawRoundedRect(left, pod_radius, pod_radius)
        painter.drawRoundedRect(right, pod_radius, pod_radius)

    if spec.outline == "glow" and selected_outline:
        glow = QColor(colors.get("glow", colors["accent"]))
        for width, alpha_value in ((7.0, 36), (4.0, 70), (1.5, 255)):
            pen = QColor(glow)
            pen.setAlpha(alpha_value)
            painter.setPen(QPen(pen, width))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
    elif spec.outline == "thin" and selected_outline:
        thin = QColor(colors.get("glow", colors["on_island"]))
        thin.setAlpha(210)
        painter.setPen(QPen(thin, 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
    elif spec.id in {"notch", "cards"}:
        border = QColor(colors["on_island"])
        border.setAlpha(round(255 * border_alpha / ISLAND_PERCENT_SCALE))
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
    painter.restore()

