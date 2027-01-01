from PySide6.QtWidgets import QWidget

from gui import anim


class ViewStack(QWidget):
    """Holds the views. Switching fades the old one out and lets the new one rise into place."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pages, self.current, self._moving = {}, None, None

    def add(self, name, page):
        page.setParent(self)
        page.hide()
        self.pages[name] = page

    def resizeEvent(self, e):
        for page in self.pages.values():
            if page is not self._moving:
                page.setGeometry(0, 0, self.width(), self.height())

    def go(self, name, animate=True):
        new = self.pages[name]
        if name == self.current:
            return
        old = self.pages.get(self.current)
        self.current = name
        new.setGraphicsEffect(None)
        new.setGeometry(0, 14 if animate else 0, self.width(), self.height())
        new.show()
        new.raise_()
        if not animate:
            if old:
                old.hide()
            return
        self._moving = new
        anim.fade_in(new, 260)
        anim.tween(self, 14, 0, 300, lambda v: new.move(0, int(v)), anim.SOFT, done=lambda: self._settle(new))
        if old and old is not new:
            anim.fade_to(old, 0.0, 140, done=old.hide)

    def _settle(self, page):
        page.setGeometry(0, 0, self.width(), self.height())
        self._moving = None
