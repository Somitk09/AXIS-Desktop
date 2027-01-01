"""Small animation toolkit. Everything here is built on QVariantAnimation, which only ticks while an
animation is actually running, so a resting interface costs nothing."""
from PySide6.QtCore import QEasingCurve, QObject, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsOpacityEffect

OUT = QEasingCurve.OutCubic
IN_OUT = QEasingCurve.InOutCubic
SOFT = QEasingCurve.OutQuart
POP = QEasingCurve.OutBack
MAXH = 16777215


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_color(c1, c2, t):
    a, b = QColor(c1), QColor(c2)
    return QColor(int(lerp(a.red(), b.red(), t)), int(lerp(a.green(), b.green(), t)),
                  int(lerp(a.blue(), b.blue(), t)), int(lerp(a.alpha(), b.alpha(), t)))


def curve(easing=OUT, overshoot=None):
    c = QEasingCurve(easing)
    if overshoot is not None:
        c.setOvershoot(overshoot)
    return c


class AnimatedFloat(QObject):
    """A number that glides to its target (hover, focus, checked, progress...). `changed` drives update()."""
    changed = Signal(float)

    def __init__(self, value=0.0, duration=180, easing=OUT, parent=None):
        super().__init__(parent)
        self._v = float(value)
        self._duration = duration
        self._easing = easing
        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(self._on)

    def _on(self, v):
        self._v = float(v)
        self.changed.emit(self._v)

    @property
    def value(self):
        return self._v

    def set(self, v):
        self._anim.stop()
        self._v = float(v)
        self.changed.emit(self._v)

    def to(self, target, duration=None, easing=None):
        if abs(target - self._v) < 1e-4:
            return
        self._anim.stop()
        self._anim.setDuration(duration if duration is not None else self._duration)
        self._anim.setEasingCurve(curve(easing or self._easing))
        self._anim.setStartValue(self._v)
        self._anim.setEndValue(float(target))
        self._anim.start()

    def running(self):
        return self._anim.state() == QVariantAnimation.Running


def tween(parent, start, end, ms, fn, easing=OUT, done=None, delay=0):
    """Run fn(value) for value start->end over ms. Returns the animation (parented, so it lives long enough)."""
    a = QVariantAnimation(parent)
    a.setStartValue(float(start))
    a.setEndValue(float(end))
    a.setDuration(ms)
    a.setEasingCurve(curve(easing))
    def on_value(v):
        try:
            fn(float(v))
        except RuntimeError:        # the widget (or its effect) was deleted mid-animation: just stop quietly
            try:
                a.stop()
            except RuntimeError:
                pass

    def on_finished():
        if done:
            try:
                done()
            except RuntimeError:    # its widget is gone: nothing left to finish
                pass
        try:
            a.deleteLater()
        except RuntimeError:
            pass
    a.valueChanged.connect(on_value)
    a.finished.connect(on_finished)
    if delay:
        QTimer.singleShot(delay, a.start)
    else:
        a.start()
    return a


def _effect(widget):
    eff = QGraphicsOpacityEffect(widget)
    eff.setOpacity(0.0)
    widget.setGraphicsEffect(eff)
    return eff


def fade_in(widget, ms=240, delay=0, done=None):
    eff = _effect(widget)

    def finish():
        widget.setGraphicsEffect(None)
        if done:
            done()
    tween(widget, 0, 1, ms, eff.setOpacity, OUT, finish, delay)


def fade_to(widget, target, ms=200, done=None):
    """Fade a widget to `target` opacity (0..1) via an effect."""
    eff = widget.graphicsEffect()
    if not isinstance(eff, QGraphicsOpacityEffect):
        eff = QGraphicsOpacityEffect(widget)
        eff.setOpacity(1.0)
        widget.setGraphicsEffect(eff)
    tween(widget, eff.opacity(), target, ms, eff.setOpacity, OUT, done)


def reveal(widget, ms=260, delay=0, done=None):
    """Grow a layout-managed widget open from zero height while fading it in."""
    target = widget.sizeHint().height() if widget.sizeHint().height() > 0 else 40
    widget.setMaximumHeight(1)          # never 0: an effect cannot render a zero-height source
    eff = _effect(widget)

    def step(t):
        widget.setMaximumHeight(int(target * t) + 1)
        eff.setOpacity(min(1.0, t * 1.4))

    def finish():
        widget.setMaximumHeight(MAXH)
        widget.setGraphicsEffect(None)
        if done:
            done()
    tween(widget, 0, 1, ms, step, SOFT, finish, delay)


def collapse(widget, ms=240, done=None):
    """Fold a widget away (height to zero, fading), then call done (usually deleteLater)."""
    start = widget.height()
    eff = _effect(widget)
    eff.setOpacity(1.0)

    def step(t):
        widget.setMaximumHeight(max(1, int(start * (1 - t))))
        eff.setOpacity(max(0.0, 1 - t * 1.3))
    tween(widget, 0, 1, ms, step, IN_OUT, done)
