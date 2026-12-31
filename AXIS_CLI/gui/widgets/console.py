from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTextBrowser

from gui import formatting, theme
from gui.widgets.panel import Panel

def browser_css():
    return (f"QTextBrowser {{ background: transparent; border: none; color: {theme.TEXT};"
        f" font-family: '{theme.mono_family()}'; font-size: 11px; selection-background-color: {theme.CYAN};"
        f" selection-color: {theme.BG}; }}"
        f"QScrollBar:vertical {{ background: transparent; width: 6px; margin: 0; }}"
        f"QScrollBar::handle:vertical {{ background: {theme.FAINT}; border-radius: 3px; min-height: 24px; }}"
        f"QScrollBar::handle:vertical:hover {{ background: {theme.DIM}; }}"
        f"QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}"
        f"QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}")


def make_browser(parent):
    b = QTextBrowser(parent)
    b.setOpenExternalLinks(True)
    b.setFrameShape(QTextBrowser.NoFrame)
    b.setStyleSheet(browser_css())
    b.document().setMaximumBlockCount(1500)
    return b


class ConsolePanel(Panel):
    title = "Console"
    index = 6

    def __init__(self, parent=None):
        super().__init__(parent)
        self.view = make_browser(self)

    def resizeEvent(self, e):
        r = self.content_rect()
        self.view.setGeometry(int(r.left()) - 2, int(r.top()) - 2, int(r.width()) + 4, int(r.height()) + 2)

    def _append(self, html_text):
        self.view.append(html_text)
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())

    def add_exchange(self, command, result):
        self._append(formatting.render_exchange(command, result))

    def add_info(self, text, color=None):
        self._append(formatting.render_info(text, color))
