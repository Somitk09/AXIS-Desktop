"""Thin line icons drawn as vector paths (24x24 design grid), so they stay crisp at any size and take
any colour. One stroke weight everywhere."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPen

from gui.theme import qcolor


def _poly(*pts):
    path = QPainterPath(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    return path


def _paths(name):
    P = QPainterPath
    if name == "home":
        a = _poly((4, 11), (12, 4.5), (20, 11))
        a.moveTo(6.5, 9.5), a.lineTo(6.5, 19.5), a.lineTo(17.5, 19.5), a.lineTo(17.5, 9.5)
        return [a]
    if name == "tasks":
        c = P(); c.addEllipse(QRectF(3.5, 3.5, 17, 17))
        return [c, _poly((8, 12.2), (11, 15.2), (16.2, 9.2))]
    if name == "projects":
        a = P(); a.addRoundedRect(QRectF(3.5, 6.5, 17, 12.5), 2.2, 2.2)
        a.moveTo(3.5, 10.5), a.lineTo(20.5, 10.5)
        return [a, _poly((3.5, 6.5), (3.5, 5.5), (9.5, 5.5), (11.2, 7))]
    if name == "lab":
        a = P(); a.moveTo(3, 13)
        a.cubicTo(6, 4, 9, 4, 12, 12), a.cubicTo(15, 20, 18, 20, 21, 11)
        return [a, _poly((3, 20.5), (21, 20.5))]
    if name == "system":
        return [_poly((2.5, 12.5), (7, 12.5), (9.5, 6), (13.5, 19), (16, 12.5), (21.5, 12.5))]
    if name == "pin":
        c = P(); c.addEllipse(QRectF(8.5, 3.5, 7, 7))
        return [c, _poly((12, 10.5), (12, 19.5))]
    if name == "compact":
        return [_poly((6, 14.5), (12, 8.5), (18, 14.5))]
    if name == "expand":
        return [_poly((6, 9.5), (12, 15.5), (18, 9.5))]
    if name == "full":
        return [_poly((4, 9), (4, 4), (9, 4)), _poly((15, 4), (20, 4), (20, 9)),
                _poly((20, 15), (20, 20), (15, 20)), _poly((9, 20), (4, 20), (4, 15))]
    if name == "close":
        return [_poly((6, 6), (18, 18)), _poly((18, 6), (6, 18))]
    if name == "plus":
        return [_poly((12, 5), (12, 19)), _poly((5, 12), (19, 12))]
    if name == "check":
        return [_poly((5, 12.8), (10, 17.5), (19, 7))]
    if name == "trash":
        a = _poly((5, 7), (19, 7)); a.moveTo(9, 7), a.lineTo(9, 4.5), a.lineTo(15, 4.5), a.lineTo(15, 7)
        b = _poly((6.5, 7), (7.5, 19.5), (16.5, 19.5), (17.5, 7))
        return [a, b]
    if name == "undo":
        a = _poly((9, 5.5), (4.5, 10), (9, 14.5))
        b = P(); b.moveTo(4.5, 10), b.cubicTo(14, 8.5, 20, 11, 19.5, 18)
        return [a, b]
    if name == "enter":
        return [_poly((19, 5.5), (19, 12.5), (6, 12.5)), _poly((10, 8.5), (6, 12.5), (10, 16.5))]
    return []


def draw_icon(p, name, rect, color, width=1.5, alpha=255):
    rect = QRectF(rect)
    side = min(rect.width(), rect.height())
    p.save()
    p.translate(rect.center().x() - side / 2, rect.center().y() - side / 2)
    p.scale(side / 24.0, side / 24.0)
    pen = QPen(qcolor(color, alpha), width * 24.0 / side)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    for path in _paths(name):
        p.drawPath(path)
    p.restore()
