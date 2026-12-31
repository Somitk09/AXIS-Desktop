"""Shared drawing helpers. Glow is faked with 2 translucent wider strokes under the real one:
much cheaper than a blur effect, which matters for an always-on app."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen

from gui import theme
from gui.theme import qcolor


def pen(color, width=1.0, alpha=255, cap=Qt.RoundCap):
    p = QPen(qcolor(color, alpha), width)
    p.setCapStyle(cap)
    p.setJoinStyle(Qt.RoundJoin)
    return p


def glow_path(p, path, color, width=1.6, strength=1.0, wide=True):
    p.setBrush(Qt.NoBrush)  # a leftover fill brush would paint the path as a closed shape
    for mult, alpha in (((4.2, 14), (2.4, 38)) if wide else ((2.6, 40),)):
        p.setPen(pen(color, width * mult, int(alpha * strength)))
        p.drawPath(path)
    p.setPen(pen(color, width))
    p.drawPath(path)


def glow_line(p, x1, y1, x2, y2, color, width=1.4):
    path = QPainterPath(QPointF(x1, y1))
    path.lineTo(x2, y2)
    glow_path(p, path, color, width)


def brackets(p, r, color, length=9.0, width=1.2, alpha=170):
    p.setPen(pen(color, width, alpha, Qt.FlatCap))
    l, t, rr, b = r.left(), r.top(), r.right(), r.bottom()
    for (x, y, dx, dy) in ((l, t, 1, 1), (rr, t, -1, 1), (l, b, 1, -1), (rr, b, -1, -1)):
        p.drawLine(QPointF(x, y), QPointF(x + dx * length, y))
        p.drawLine(QPointF(x, y), QPointF(x, y + dy * length))


def text(p, x, y, s, color=theme.TEXT, font=None, align=Qt.AlignLeft, width=0):
    """Draw text with its baseline-ish top at y. width>0 enables alignment inside [x, x+width]."""
    p.setPen(qcolor(color))
    p.setFont(font or theme.mono(9))
    fm = p.fontMetrics()
    if width:
        p.drawText(QRectF(x, y, width, fm.height() + 2), int(align | Qt.AlignVCenter), s)
    else:
        p.drawText(QPointF(x, y + fm.ascent()), s)


def elide(p, s, width, font=None):
    if font is not None:
        p.setFont(font)
    return p.fontMetrics().elidedText(s, Qt.ElideRight, int(max(width, 8)))


def frame(p, r, title, index=None, accent=theme.CYAN):
    """Draw a quiet panel surface and title."""
    p.setPen(pen(theme.BORDER, 1))
    p.setBrush(qcolor(theme.SURFACE, 255))
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
    f = theme.ui(8, True, 0.6)
    text(p, r.left() + 16, r.top() + 11, title.upper(), theme.DIM, f)
    if index:
        text(p, r.right() - 46, r.top() + 11, f"{index:02d}", theme.FAINT, theme.mono(7.5), Qt.AlignRight, 30)


def sparkline(p, r, values, color, vmax=100.0, vmin=0.0, fill=True):
    if len(values) < 2:
        return
    span = max(vmax - vmin, 1e-9)
    n = len(values)
    pts = [QPointF(r.left() + r.width() * i / (n - 1),
                   r.bottom() - r.height() * min(max((v - vmin) / span, 0.0), 1.0)) for i, v in enumerate(values)]
    path = QPainterPath(pts[0])
    for pt in pts[1:]:
        path.lineTo(pt)
    if fill:
        area = QPainterPath(path)
        area.lineTo(r.right(), r.bottom())
        area.lineTo(r.left(), r.bottom())
        area.closeSubpath()
        g = QLinearGradient(0, r.top(), 0, r.bottom())
        g.setColorAt(0, qcolor(color, 60))
        g.setColorAt(1, qcolor(color, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawPath(area)
    p.setBrush(Qt.NoBrush)
    glow_path(p, path, color, 1.3, 0.8)
    p.setPen(Qt.NoPen)
    p.setBrush(qcolor(color))
    p.drawEllipse(pts[-1], 2.2, 2.2)


def ring_gauge(p, center, radius, value01, color, width=5.0, track=theme.GRID, start_deg=225, span_deg=270):
    """Open-bottom ring gauge. Angles in degrees, clockwise from start."""
    rect = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
    p.setBrush(Qt.NoBrush)
    p.setPen(pen(track, width, 255))
    p.drawArc(rect, int(start_deg * 16), int(-span_deg * 16))
    v = min(max(value01, 0.0), 1.0)
    if v > 0.004:
        path = QPainterPath()
        path.arcMoveTo(rect, start_deg)
        path.arcTo(rect, start_deg, -span_deg * v)
        glow_path(p, path, color, width * 0.9, 0.9)


def pct_color(v):
    return theme.GREEN if v < 60 else theme.GOLD if v < 85 else theme.RED
