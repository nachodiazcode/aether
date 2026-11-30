"""Controles que se arrastran con el mouse."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QPushButton, QStyle, QStyleOptionButton, QStylePainter


class LayerNameButton(QPushButton):
    """Keep long layer names readable instead of clipping a single line."""

    def paintEvent(self, event):
        painter = QStylePainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ''
        painter.drawControl(QStyle.ControlElement.CE_PushButton, option)
        painter.setPen(self.palette().buttonText().color())
        painter.drawText(self.rect().adjusted(8, 4, -8, -4),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter |
                         Qt.TextFlag.TextWordWrap, self.text())


class ScrubTime(QLabel):
    """Arrastrar a los lados mueve el cabezal. El texto lo actualiza la ventana."""

    dragged = Signal(float)

    def __init__(self, text: str = "0:00:00:00") -> None:
        super().__init__(text)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setToolTip("Arrastra para mover el tiempo. Con Shift avanza más rápido.")
        self.setMinimumWidth(118)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._last = None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._last = event.globalPosition().x()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._last is None:
            return
        x = event.globalPosition().x()
        delta = x - self._last
        if abs(delta) >= 1:
            self._last = x
            self.dragged.emit(delta)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._last = None
        super().mouseReleaseEvent(event)


class ScrubLabel(QLabel):
    """Arrastrar la etiqueta cambia el número de al lado."""

    dragged = Signal(float)
    released = Signal()

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setToolTip("Arrastra para cambiar el valor")
        self._last = None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._last = event.globalPosition().x()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._last is None:
            return
        x = event.globalPosition().x()
        delta = x - self._last
        if abs(delta) >= 1:
            self._last = x
            self.dragged.emit(delta)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._last is not None:
            self._last = None
            self.released.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


def visibility_icon(kind):
    """Crisp line icons that remain legible on dark layer cards."""
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
    pixmap=QPixmap(32,32);pixmap.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pixmap);painter.setRenderHint(QPainter.RenderHint.Antialiasing);painter.scale(2,2)
    painter.setPen(QPen(QColor('#b9cceb'),1.25,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if kind in ('eye','eye-off'):
        path=QPainterPath();path.moveTo(1,8);path.cubicTo(4,2,12,2,15,8);path.cubicTo(12,14,4,14,1,8);painter.drawPath(path)
        painter.drawEllipse(QPointF(8,8),2,2)
        if kind == 'eye-off':painter.drawLine(QPointF(2,2),QPointF(14,14))
    else:
        painter.drawRoundedRect(QRectF(3,7,10,7),2,2)
        if kind == 'lock':painter.drawArc(QRectF(5,1,6,10),0,180*16)
        else:painter.drawArc(QRectF(7,1,6,10),0,180*16)
        painter.drawLine(QPointF(8,10),QPointF(8,12))
    painter.end()
    return QIcon(pixmap)
