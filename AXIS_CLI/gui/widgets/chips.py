from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from gui import theme

def chip_css():
    return (f"QPushButton {{ background: transparent; color: {theme.TEXT}; border: 1px solid {theme.FAINT};"
            f" border-radius: 12px; padding: 3px 12px; font-family: '{theme.ui_family()}'; font-size: 11px; }}"
        f"QPushButton:hover {{ border-color: {theme.CYAN}; color: {theme.CYAN}; }}"
        f"QPushButton[primary='true'] {{ border-color: {theme.GREEN}; color: {theme.GREEN}; }}"
        f"QPushButton[primary='true']:hover {{ background: rgba(70,230,160,30); }}"
        f"QPushButton[quiet='true'] {{ color: {theme.DIM}; border-color: {theme.BORDER}; }}")


class ChipBar(QWidget):
    """Clickable answers to AXIS's questions: [Yes] [No] or [1] [2] [3] [Cancel]."""
    chosen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(8)
        self.setVisible(False)

    def set_options(self, options):
        """options: [(reply_text, label)]"""
        while self._lay.count():
            item = self._lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for reply, label in options:
            b = QPushButton(label if len(label) <= 30 else label[:28] + "…")
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(chip_css())
            b.setProperty("primary", reply in ("yes", "1"))
            b.setProperty("quiet", reply in ("cancel",))
            b.clicked.connect(lambda _=False, r=reply: self.chosen.emit(r))
            self._lay.addWidget(b)
        self._lay.addStretch(1)
        self.setVisible(bool(options))
