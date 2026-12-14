import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
    from PySide6.QtWidgets import QApplication, QWidget
except ImportError:
    QApplication = None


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
            "C11_idle_timers",
            "C12_build_paint_under_250ms",
        })
        self.assertTrue(all(
            isinstance(value, bool) for value in result["checks"].values()
        ))
        window.close()


if __name__ == "__main__":
    unittest.main()
