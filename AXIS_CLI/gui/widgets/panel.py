from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from gui import paint, theme

HEADER = 30


class Panel(QWidget):
    """Base card: draws the HUD frame, subclasses draw into content_rect()."""
    title = "PANEL"
    index = None
    accent = theme.CYAN

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(__import__("PySide6.QtCore", fromlist=["Qt"]).Qt.WA_OpaquePaintEvent, False)

    def content_rect(self):
        return QRectF(14, HEADER, self.width() - 28, self.height() - HEADER - 12)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        paint.frame(p, QRectF(self.rect()), self.title, self.index, self.accent)
        self.paint_content(p, self.content_rect())

    def paint_content(self, p, r):  # pragma: no cover
        pass
