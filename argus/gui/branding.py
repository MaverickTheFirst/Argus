"""Vector-drawn Argus emblem and window icon using Qt's QPainter."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap


def create_argus_pixmap(size=36):
    """Render a crisp geometric shield-and-eye Argus emblem at 2x device pixel ratio."""
    dpr = 2
    px = size * dpr
    pixmap = QPixmap(px, px)
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.scale(dpr, dpr)

    # Shield silhouette
    s = size
    shield = QPainterPath()
    shield.moveTo(s * 0.50, s * 0.06)
    shield.lineTo(s * 0.88, s * 0.20)
    shield.cubicTo(s * 0.88, s * 0.56, s * 0.72, s * 0.80, s * 0.50, s * 0.94)
    shield.cubicTo(s * 0.28, s * 0.80, s * 0.12, s * 0.56, s * 0.12, s * 0.20)
    shield.closeSubpath()

    grad = QLinearGradient(0, 0, s, s)
    grad.setColorAt(0.0, QColor("#2563eb"))
    grad.setColorAt(1.0, QColor("#0ea5e9"))
    painter.fillPath(shield, grad)

    painter.setPen(QPen(QColor("#93c5fd"), 1.3))
    painter.drawPath(shield)

    # Stylized Argus eye inside the shield
    eye = QPainterPath()
    eye.moveTo(s * 0.25, s * 0.47)
    eye.quadTo(QPointF(s * 0.50, s * 0.26), QPointF(s * 0.75, s * 0.47))
    eye.quadTo(QPointF(s * 0.50, s * 0.68), QPointF(s * 0.25, s * 0.47))
    eye.closeSubpath()
    painter.fillPath(eye, QColor("#090d16"))
    painter.setPen(QPen(QColor("#e0f2fe"), 1.2))
    painter.drawPath(eye)

    # Iris & pupil
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#38bdf8"))
    painter.drawEllipse(QRectF(s * 0.41, s * 0.38, s * 0.18, s * 0.18))
    painter.setBrush(QColor("#f8fafc"))
    painter.drawEllipse(QRectF(s * 0.465, s * 0.435, s * 0.07, s * 0.07))

    painter.end()
    return pixmap


def create_argus_icon():
    """Return a QIcon containing the Argus shield emblem."""
    return QIcon(create_argus_pixmap(40))
