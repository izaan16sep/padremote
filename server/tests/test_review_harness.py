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


if __name__ == "__main__":
    unittest.main()
