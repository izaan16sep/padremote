from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QAbstractSlider, QComboBox,
    QLineEdit, QRadioButton, QScrollBar, QSpinBox, QTabBar, QWidget,
)


def interactive_controls(root: QWidget) -> list[QWidget]:
    interactive = (
        QAbstractButton, QAbstractSlider, QAbstractItemView, QComboBox,
        QLineEdit, QSpinBox, QTabBar, QRadioButton,
    )
    return [
        control for control in root.findChildren(QWidget)
        if isinstance(control, interactive)
        and not isinstance(control, QScrollBar)
        and control.isVisible()
        and control.isEnabled()
    ]


def tab_focusable_controls(controls: list[QWidget]) -> list[QWidget]:
    return [
        control for control in controls
        if control.focusPolicy() & Qt.FocusPolicy.TabFocus
    ]


def visual_order(root: QWidget, controls: list[QWidget]) -> list[QWidget]:
    return sorted(
        controls,
        key=lambda control: (
            control.mapTo(root, QPoint(0, 0)).y(),
            control.mapTo(root, QPoint(0, 0)).x(),
        ),
    )


def set_visual_tab_order(root: QWidget) -> None:
    controls = tab_focusable_controls(interactive_controls(root))
    ordered = visual_order(root, controls)
    for first, second in zip(ordered, ordered[1:]):
        QWidget.setTabOrder(first, second)
