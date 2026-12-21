import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPalette
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import (
        QApplication, QPushButton, QScrollArea, QVBoxLayout, QWidget,
    )
except ImportError:
    QApplication = None
    QTest = None


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class ReviewHarnessGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_opaque_interior_rejects_translucent_paint(self):
        from padstudio.review.checks import rounded_interior_is_opaque

        image = QImage(100, 60, QImage.Format.Format_ARGB32)
        image.fill(QColor(0, 0, 0, 0))
        painter = QPainter(image)
        path = QPainterPath()
        path.addRoundedRect(image.rect(), 12, 12)
        painter.fillPath(path, QColor(12, 16, 20, 200))
        painter.end()
        self.assertFalse(rounded_interior_is_opaque(image, 12))

    def test_opaque_interior_accepts_fully_opaque_shape(self):
        from padstudio.review.checks import rounded_interior_is_opaque

        image = QImage(100, 60, QImage.Format.Format_RGBA8888)
        image.fill(QColor(0, 0, 0, 0))
        painter = QPainter(image)
        path = QPainterPath()
        path.addRoundedRect(image.rect(), 12, 12)
        painter.fillPath(path, QColor(12, 16, 20, 255))
        painter.end()
        self.assertTrue(rounded_interior_is_opaque(image, 12))

    def test_window_shape_rejects_window_larger_than_rendered_bounds(self):
        from padstudio.review.checks import window_matches_shape

        window = QWidget()
        window.setFixedSize(110, 60)
        image = QImage(100, 60, QImage.Format.Format_ARGB32)
        image.fill(QColor(0, 0, 0, 0))
        painter = QPainter(image)
        path = QPainterPath()
        path.addRoundedRect(image.rect(), 12, 12)
        painter.fillPath(path, QColor(12, 16, 20, 255))
        painter.end()
        self.assertFalse(window_matches_shape(window, image))
        window.close()

    def test_window_shape_accepts_translucent_glass_interior(self):
        from padstudio.review.checks import window_matches_shape

        window = QWidget()
        window.setFixedSize(100, 60)
        image = QImage(100, 60, QImage.Format.Format_ARGB32)
        image.fill(QColor(0, 0, 0, 0))
        painter = QPainter(image)
        path = QPainterPath()
        path.addRoundedRect(image.rect(), 12, 12)
        painter.fillPath(path, QColor(12, 16, 20, 200))
        painter.end()
        self.assertTrue(window_matches_shape(window, image))
        window.close()

    def test_review_reports_every_existing_visual_check(self):
        from padstudio.review.render import _check_window

        window = QWidget()
        window.resize(100, 60)
        window.show()
        self.app.processEvents()
        result = _check_window(
            window, window.grab().toImage(), 1.0, 28, include_shape=True,
        )
        self.assertEqual(set(result["checks"]), {
            "C1_opaque_interior",
            "C2_window_matches_shape",
            "C4_no_clipping",
            "C5_no_overlap",
            "C6_readable_text",
            "C7_hit_areas",
            "C8_focus_ring_and_tab_order",
            "C11_idle_timers",
            "C12_build_paint_under_250ms",
        })
        self.assertTrue(all(
            isinstance(value, bool) for value in result["checks"].values()
        ))
        window.close()

    def test_idle_timer_check_ignores_short_single_shot_alignment(self):
        from padstudio.review.checks import active_fast_timers

        window = QWidget()
        alignment = QTimer(window)
        alignment.setSingleShot(True)
        alignment.setInterval(250)
        polling = QTimer(window)
        polling.setInterval(500)
        alignment.start()
        polling.start()
        self.assertEqual(active_fast_timers(window), [500])
        alignment.stop()
        polling.stop()
        window.close()

    def test_review_font_covers_sample_and_rejects_missing_glyph(self):
        from PySide6.QtGui import QFont
        from padstudio.review.fonts import (
            FONT_PREFERENCE, SAMPLE_TEXT, configure_review_font,
            font_covers_text,
        )

        family = configure_review_font(self.app)
        self.assertIn(family, FONT_PREFERENCE)
        self.assertTrue(font_covers_text(QFont(family), SAMPLE_TEXT))
        self.assertFalse(font_covers_text(QFont(family), "\U0010ffff"))

    def test_focus_check_requires_accent_ring_on_every_tab_stop(self):
        from padstudio.review.checks import focus_ring_and_tab_order

        window = QWidget()
        layout = QVBoxLayout(window)
        first = QPushButton("First")
        second = QPushButton("Second")
        first.setObjectName("first")
        second.setObjectName("second")
        layout.addWidget(first)
        layout.addWidget(second)
        window.setStyleSheet(
            "QPushButton:focus { border: 2px solid #ff0000; }"
        )
        window.show()
        self.app.processEvents()

        result = focus_ring_and_tab_order(window, QColor("#ff0000"))

        self.assertTrue(result["passed"], result["failures"])
        self.assertEqual(result["tab_order"], ["first", "second"])
        self.assertEqual(result["visual_order"], ["first", "second"])
        self.assertTrue(all(
            count >= 40 for count in result["focus_ring_pixels"].values()
        ))
        window.close()

    def test_focus_check_clears_focus_when_none_existed(self):
        from padstudio.review.checks import focus_ring_and_tab_order

        window = QWidget()
        layout = QVBoxLayout(window)
        button = QPushButton("Tab")
        layout.addWidget(button)
        window.setStyleSheet(
            "QPushButton:focus { border: 2px solid #ff0000; }"
        )
        window.show()
        self.app.processEvents()
        focused = self.app.focusWidget()
        if focused is not None:
            focused.clearFocus()
        window.clearFocus()
        self.app.processEvents()
        self.assertIsNone(self.app.focusWidget())

        result = focus_ring_and_tab_order(window, QColor("#ff0000"))

        self.assertTrue(result["passed"], result["failures"])
        self.assertIsNone(self.app.focusWidget())
        window.close()

    def test_segmented_control_uses_arrow_navigation_with_one_tab_stop(self):
        from padstudio.review.checks import focus_ring_and_tab_order
        from padstudio.ui.kit.segmented import SegmentedControl

        window = QWidget()
        layout = QVBoxLayout(window)
        control = SegmentedControl(["Solid", "Glass", "Acrylic"])
        layout.addWidget(control)
        palette = control.buttons[0].palette()
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ff0000"))
        control.buttons[0].setPalette(palette)
        window.setStyleSheet(
            "QPushButton[role=\"segment\"]:focus:checked "
            "{ border: 4px solid #ff0000; }"
        )
        window.show()
        self.app.processEvents()

        result = focus_ring_and_tab_order(window, QColor("#ff0000"))

        self.assertTrue(result["passed"], result["failures"])
        self.assertEqual(result["tab_order"], ["Solid"])
        self.assertEqual(
            control.buttons[0].focusPolicy(), Qt.FocusPolicy.StrongFocus,
        )
        self.assertEqual(
            control.buttons[1].focusPolicy(), Qt.FocusPolicy.NoFocus,
        )
        QTest.keyClick(control.buttons[0], Qt.Key.Key_Right)
        self.assertTrue(control.buttons[1].isChecked())
        self.assertTrue(control.buttons[1].hasFocus())
        self.assertEqual(
            control.buttons[0].focusPolicy(), Qt.FocusPolicy.NoFocus,
        )
        self.assertEqual(
            control.buttons[1].focusPolicy(), Qt.FocusPolicy.StrongFocus,
        )
        QTest.keyClick(control.buttons[1], Qt.Key.Key_Space)
        self.assertTrue(control.buttons[1].isChecked())
        window.close()

    def test_focus_check_fails_without_ring_and_for_visual_order_mismatch(self):
        from padstudio.review.checks import focus_ring_and_tab_order

        window = QWidget()
        layout = QVBoxLayout(window)
        first = QPushButton("First")
        second = QPushButton("Second")
        third = QPushButton("Third")
        first.setObjectName("first")
        second.setObjectName("second")
        third.setObjectName("third")
        layout.addWidget(first)
        layout.addWidget(second)
        layout.addWidget(third)
        window.show()
        self.app.processEvents()
        window.setTabOrder(first, third)
        window.setTabOrder(third, second)
        self.app.processEvents()

        result = focus_ring_and_tab_order(window, QColor("#ff0000"))

        self.assertFalse(result["passed"])
        self.assertIn("tab order differs from visual order", result["failures"])
        self.assertTrue(any(
            count < 40 for count in result["focus_ring_pixels"].values()
        ))
        window.close()

    def test_clipping_check_allows_overflow_in_scrollable_content(self):
        from padstudio.review.checks import clipped_children

        window = QWidget()
        layout = QVBoxLayout(window)
        scroll = QScrollArea()
        content = QWidget()
        content.setFixedSize(100, 400)
        child = QPushButton("Inside content", content)
        child.setGeometry(0, 350, 100, 40)
        scroll.setWidget(content)
        layout.addWidget(scroll)
        window.resize(120, 100)
        window.show()
        self.app.processEvents()

        self.assertEqual(clipped_children(window), [])
        window.close()

    def test_clipping_check_rejects_overflow_outside_scrollable_content(self):
        from padstudio.review.checks import clipped_children

        window = QWidget()
        window.resize(100, 60)
        child = QPushButton("Outside", window)
        child.setGeometry(80, 40, 40, 30)
        window.show()
        self.app.processEvents()

        self.assertIn("QPushButton", clipped_children(window))
        window.close()

    def test_focus_check_restores_scroll_position_after_testing_offscreen_controls(self):
        from padstudio.review.checks import focus_ring_and_tab_order

        window = QWidget()
        layout = QVBoxLayout(window)
        scroll = QScrollArea()
        content = QWidget()
        content.setFixedSize(100, 400)
        content_layout = QVBoxLayout(content)
        content_layout.addWidget(QPushButton("First"))
        content_layout.addStretch(1)
        content_layout.addWidget(QPushButton("Last"))
        scroll.setWidget(content)
        layout.addWidget(scroll)
        window.setStyleSheet(
            "QPushButton:focus { border: 2px solid #ff0000; }"
        )
        window.resize(120, 120)
        window.show()
        self.app.processEvents()
        original_scroll = scroll.verticalScrollBar().value()

        result = focus_ring_and_tab_order(window, QColor("#ff0000"))

        self.assertTrue(result["passed"], result["failures"])
        self.assertEqual(scroll.verticalScrollBar().value(), original_scroll)
        window.close()

    def test_focus_check_activates_target_window_and_restores_previous_window(self):
        from padstudio.review.checks import focus_ring_and_tab_order

        target = QWidget()
        target_layout = QVBoxLayout(target)
        target_layout.addWidget(QPushButton("First"))
        target_layout.addWidget(QPushButton("Second"))
        target.setStyleSheet(
            "QPushButton:focus { border: 2px solid #ff0000; }"
        )
        previous = QWidget()
        target.show()
        previous.show()
        self.app.processEvents()
        previous.activateWindow()
        self.app.processEvents()

        result = focus_ring_and_tab_order(target, QColor("#ff0000"))

        self.assertTrue(result["passed"], result["failures"])
        self.assertIs(self.app.activeWindow(), previous)
        target.close()
        previous.close()


if __name__ == "__main__":
    unittest.main()
