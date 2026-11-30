"""Línea de tiempo: barras de capa, zoom, playhead y fotogramas clave."""

from __future__ import annotations

import copy
import math

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QInputDialog, QMenu, QWidget

from ..easing import shift_keys

BAR_COLORS = ("#e15a5a", "#4c8dff", "#46b37a", "#e0a045", "#b07cff", "#3ec7c2", "#d36aa3")
TYPE_COLORS = {'text':'#8d80d8','image':'#418eab','shape':'#ad8650','solid':'#ad8650','audio':'#4c9c81'}
FIELDS = ("x", "y", "scaleX", "scaleY", "rotation", "opacity", "anchorX", "anchorY")
KEY_HIT = 14
TRIM_HIT = 12
PLAY_HIT = 11
LAYER_KINDS = (
    ("Texto", "text"),
    ("Rectángulo", "rect"),
    ("Elipse", "ellipse"),
    ("Anillo", "ring"),
    ("Sólido", "solid"),
    ("Imagen…", "image"),
)


class Timeline(QWidget):
    seek = Signal(float)
    select = Signal(str)
    changed = Signal()
    edit_started = Signal()
    edit_finished = Signal()
    add_layer = Signal(str)
    action_requested = Signal(str, str, float)
    view_changed = Signal(float, float)
    files_dropped = Signal(list, float)

    GUTTER = 210
    RULER = 34
    ROW = 44

    def __init__(self) -> None:
        super().__init__()
        self.project = None
        self.time = 0.0
        self.selected_id = None
        self.view_start = 0.0
        self.view_span = None
        self._drag = None
        self._hover_row = None
        self._hover_add = False
        self._snap_guide = None
        self.e_active = False
        self.setAcceptDrops(True)
        self.setMinimumHeight(self.RULER + self.ROW * 2)
        self.setMouseTracking(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.DefaultContextMenu)
        self.setToolTip("Pellizca para ampliar · dos dedos desplazan · ⌘ + scroll amplía · doble clic en una capa abre opciones")

    def refresh_height(self) -> None:
        count = len(self.project["layers"]) if self.project else 1
        self.setMinimumHeight(self.RULER + (max(1, count) + 1) * self.ROW + 12)

    def reset_view(self) -> None:
        self.view_start = 0.0
        self.view_span = None
        self._view_updated()

    def zoom_intro(self) -> None:
        self.view_start = 0.0
        self.view_span = min(30.0, self._duration())
        self._view_updated()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#14161b"))
        project = self.project
        if not project:
            painter.end()
            return
        font = QFont(painter.font())
        font.setPixelSize(11)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        painter.fillRect(0,0,self.width(),self.RULER,QColor('#202631'))
        painter.fillRect(0,self.RULER,self.GUTTER,self.height(),QColor('#191e27'))
        painter.setPen(QColor('#a8b6ca'))
        painter.drawText(QRectF(12,0,self.GUTTER-24,self.RULER),Qt.AlignmentFlag.AlignVCenter,'CAPAS / DURACIÓN')
        painter.setPen(QColor("#2c3038"))
        painter.drawLine(self.GUTTER, 0, self.GUTTER, self.height())
        step = self._tick_step()
        start = self.visible_start()
        end = start + self.visible_span()
        second = math.floor(start / step) * step
        while second <= end + 1e-6:
            if second >= start - 1e-4:
                x = self._x_of(second)
                painter.setPen(QColor("#282f3b"))
                painter.drawLine(int(x), self.RULER-8, int(x), self.height())
                painter.setPen(QColor("#b3c1d5"))
                label = f'{int(second)//60}:{int(second)%60:02d}' if step>=1 else f'{second:.1f}s'
                painter.drawText(int(x) + 4, 18, label)
            second += step
        for index, layer in enumerate(project["layers"]):
            top = self.RULER + index * self.ROW
            selected = layer["id"] == self.selected_id
            if selected:
                painter.fillRect(0, top, self.width(), self.ROW, QColor("#243044"))
            elif index == self._hover_row:
                painter.fillRect(0, top, self.width(), self.ROW, QColor("#1c222c"))
            painter.setPen(QColor("#242830"))
            painter.drawLine(0, top + self.ROW - 1, self.width(), top + self.ROW - 1)
            painter.setPen(QColor("#d5dbe6") if selected else QColor("#c5cad3"))
            color = QColor(TYPE_COLORS.get(layer['type'],'#418eab'))
            painter.fillRect(8,top+10,3,self.ROW-20,color)
            gutter = QRectF(20, top+2, self.GUTTER - 30, 23)
            name = metrics.elidedText(layer["name"], Qt.TextElideMode.ElideRight, int(gutter.width()))
            painter.drawText(gutter, Qt.AlignmentFlag.AlignVCenter, name)
            painter.setPen(QColor('#8a9ab1'))
            length=float(layer['out'])-float(layer['in'])
            kind={'text':'Texto','image':'Animación','shape':'Forma','solid':'Fondo','audio':'Audio'}.get(layer['type'],'Capa')
            painter.drawText(QRectF(20,top+23,self.GUTTER-30,17),Qt.AlignmentFlag.AlignVCenter,f'{kind} · {length:g} s')
            painter.save()
            painter.setClipRect(QRectF(self.GUTTER, top, max(0, self.width()-self.GUTTER), self.ROW))
            x0 = self._x_of(layer["in"])
            x1 = self._x_of(layer["out"])
            bar = QRectF(x0, top + 7, max(8, x1 - x0), self.ROW - 14)
            if not layer.get("visible", True):
                color.setAlpha(80)
            painter.setPen(QPen(color.lighter(150) if selected else color,1))
            painter.setBrush(color.darker(170))
            painter.drawRoundedRect(bar, 5, 5)
            if layer.get('type') == 'audio' and bar.width() > 16:
                painter.save()
                painter.setClipRect(bar.adjusted(4, 2, -4, -2))
                painter.setPen(QPen(QColor('#6ee7b7' if selected else '#34d399'), 1.2))
                mid_y = bar.center().y()
                max_h = (bar.height() - 8) * 0.42
                step_x = 4.0
                curr_x = bar.left() + 6.0
                while curr_x < bar.right() - 6.0:
                    phase = (curr_x - bar.left()) * 0.12
                    amp = (math.sin(phase) * 0.35 + math.sin(phase * 2.3) * 0.25 + math.cos(phase * 0.7) * 0.2 + 0.38)
                    amp = max(0.12, min(1.0, amp))
                    h = max_h * amp
                    painter.drawLine(QPointF(curr_x, mid_y - h), QPointF(curr_x, mid_y + h))
                    curr_x += step_x
                painter.restore()
            if self.e_active and layer.get('effects'):
                painter.save()
                painter.setPen(QPen(QColor('#22c55e'), 2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(bar.adjusted(-1, -1, 1, 1), 6, 6)
                if bar.width() > 44:
                    fx_rect = QRectF(bar.right() - 24, bar.top() + 3, 18, 14)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor('#052e16'))
                    painter.drawRoundedRect(fx_rect, 3, 3)
                    painter.setPen(QPen(QColor('#22c55e'), 1))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(fx_rect, 3, 3)
                    f_fx = QFont(painter.font())
                    f_fx.setPixelSize(9)
                    f_fx.setBold(True)
                    painter.setFont(f_fx)
                    painter.setPen(QColor('#4ade80'))
                    painter.drawText(fx_rect, Qt.AlignmentFlag.AlignCenter, "fx")
                painter.restore()
            if bar.width() > 28:
                cap = 3.0
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color.lighter(150))
                painter.drawRoundedRect(QRectF(bar.left(), bar.top(), cap, bar.height()), 3, 3)
                painter.drawRoundedRect(QRectF(bar.right() - cap, bar.top(), cap, bar.height()), 3, 3)
            if bar.width() > 56:
                label = metrics.elidedText(layer["name"], Qt.TextElideMode.ElideRight, int(bar.width()) - 28)
                text_rect = bar.adjusted(14, 0, -12, 0)
                painter.setPen(QColor(0, 0, 0, 150))
                painter.drawText(text_rect.translated(0, 1), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
                painter.setPen(QColor("#f7f9fc"))
                painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
            if selected or index == self._hover_row:
                for key_time in _key_times(layer):
                    here = abs(key_time - self.time) <= 0.49 / max(project["fps"], 1)
                    self._diamond(
                        painter,
                        self._x_of(key_time),
                        top + self.ROW / 2,
                        QColor("#e2b15a") if here else QColor("#f4f7fb"),
                        7 if selected else 5,
                    )
            painter.restore()
        self._paint_add_row(painter, len(project["layers"]))
        if self._snap_guide is not None:
            guide = self._x_of(self._snap_guide)
            painter.setPen(QPen(QColor("#3ddec0"), 1))
            painter.drawLine(QPointF(guide, self.RULER), QPointF(guide, self.height()))
        painter.save()
        painter.setClipRect(QRectF(self.GUTTER, 0, max(0, self.width()-self.GUTTER), self.height()))
        play = self._x_of(self.time)
        painter.setPen(QPen(QColor("#7aabff"), 2))
        painter.drawLine(QPointF(play, 0), QPointF(play, self.height()))
        head = QPainterPath()
        head.moveTo(play - 8, 0)
        head.lineTo(play + 8, 0)
        head.lineTo(play, 13)
        head.closeSubpath()
        painter.fillPath(head, QColor("#4c8dff"))
        painter.restore()
        painter.end()

    def event(self, event):
        if event.type() == QEvent.Type.NativeGesture and self.project:
            if event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
                self._zoom_at(event.position().x(), math.exp(-event.value()))
                event.accept()
                return True
        return super().event(event)

    def wheelEvent(self, event) -> None:
        if not self.project:
            event.ignore()
            return
        pixels = event.pixelDelta()
        angles = event.angleDelta()
        modifiers = event.modifiers()
        zoom = modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier)
        if zoom:
            amount = pixels.y() if not pixels.isNull() else angles.y() * .18
            self._zoom_at(event.position().x(), math.exp(-amount * .012))
        elif (not pixels.isNull() and abs(pixels.x()) > abs(pixels.y()) * .7) or modifiers & Qt.KeyboardModifier.ShiftModifier or abs(angles.x()) > abs(angles.y()):
            dx = pixels.x() or pixels.y() if not pixels.isNull() else angles.x() or angles.y()
            self.pan_by_pixels(dx)
        elif not pixels.isNull():
            # Let the surrounding scroll area scroll vertically through layers.
            event.ignore()
            return
        elif angles.y():
            self._zoom_at(event.position().x(), math.exp(-angles.y() * .0018))
        else:
            event.ignore()
            return
        event.accept()

    def pan_by_pixels(self, dx):
        self.view_start = self.visible_start() - dx / max(1, self.width()-self.GUTTER) * self.visible_span()
        self._view_updated()

    def zoom_by(self, factor):
        anchor = self._x_of(self.time)
        if not self.GUTTER <= anchor <= self.width():
            anchor = (self.GUTTER+self.width()) / 2
        self._zoom_at(anchor, factor)

    def zoom_selection(self):
        layer = self._layer(self.selected_id)
        if layer is None:
            return
        length = max(.35, layer['out']-layer['in'])
        self.view_span = min(self._duration(), length*1.25)
        self.view_start = layer['in']-length*.125
        self._view_updated()

    def _view_updated(self):
        self.view_start = self.visible_start()
        self.view_changed.emit(self.view_start, self.visible_span())
        self.update()

    def mousePressEvent(self, event) -> None:
        if not self.project or event.button() != Qt.MouseButton.LeftButton:
            return
        x = event.position().x()
        y = event.position().y()
        if y < self.RULER:
            self._emit_seek(x)
            self._drag = ("seek",)
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            return
        layers = self.project["layers"]
        row = int((y - self.RULER) // self.ROW)
        if row == len(layers):
            self._open_add_menu(event.globalPosition().toPoint())
            return
        if row < 0 or row >= len(layers):
            self._emit_seek(max(x, self.GUTTER))
            self._drag = ("seek",)
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            return
        layer = layers[row]
        self.select.emit(layer["id"])
        if layer.get("locked"):
            return
        if x < self.GUTTER:
            return
        kind, key_time = self._target(x, layer)
        if kind == "keys":
            self.edit_started.emit()
            self._drag = ("keys", layer["id"], key_time, copy.deepcopy(layer["transform"]), x)
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            return
        if kind in ("in", "out", "move"):
            self.edit_started.emit()
            self._drag = (kind, layer["id"], float(layer["in"]), float(layer["out"]), x)
            self.setCursor(Qt.CursorShape.SplitHCursor if kind in ("in", "out") else Qt.CursorShape.SizeHorCursor)
            return
        self._emit_seek(x)
        self._drag = ("seek",)
        self.setCursor(Qt.CursorShape.SizeHorCursor)

    def mouseMoveEvent(self, event) -> None:
        if not self.project:
            return
        if not self._drag:
            self._hover_cursor(event.position())
            return
        if self._drag[0] == "seek":
            self._emit_seek(event.position().x())
            return
        layer = self._layer(self._drag[1])
        if layer is None:
            return
        duration = self._duration()
        fps = max(1, int(self.project["fps"]))
        frame = 1 / fps
        if self._drag[0] == "keys":
            _mode, layer_id, origin_t, snapshot, x0 = self._drag
            delta = self._time_at(event.position().x()) - self._time_at(x0)
            dest = max(0.0, min(duration, origin_t + delta))
            dest = self._snap_moment(dest, layer_id)
            layer["transform"] = copy.deepcopy(snapshot)
            for field in FIELDS:
                shift_keys(layer["transform"][field], origin_t, dest, fps)
            self._snap_guide = dest
            self.changed.emit()
            self.update()
            return
        _mode, layer_id, origin_in, origin_out, x0 = self._drag
        delta = self._time_at(event.position().x()) - self._time_at(x0)
        if self._drag[0] == "move":
            length = max(frame, origin_out - origin_in)
            new_in = max(0.0, min(duration - length, origin_in + delta))
            in_snap = self._snap_moment(new_in, layer_id)
            out_snap = self._snap_moment(new_in + length, layer_id) - length
            if abs(out_snap - new_in) < abs(in_snap - new_in):
                new_in = out_snap
            else:
                new_in = in_snap
            new_in = max(0.0, min(duration - length, new_in))
            layer["in"] = new_in
            layer["out"] = new_in + length
            self._snap_guide = new_in
        elif self._drag[0] == "in":
            proposed = max(0.0, min(origin_out - frame, origin_in + delta))
            layer["in"] = min(origin_out - frame, self._snap_moment(proposed, layer_id))
            self._snap_guide = layer["in"]
        else:
            proposed = max(origin_in + frame, min(duration, origin_out + delta))
            layer["out"] = max(origin_in + frame, self._snap_moment(proposed, layer_id))
            self._snap_guide = layer["out"]
        self.changed.emit()
        self.update()

    def mouseReleaseEvent(self, _event) -> None:
        if self._drag and self._drag[0] != "seek":
            self.edit_finished.emit()
        self._drag = None
        self._snap_guide = None
        self.unsetCursor()
        self.update()

    def leaveEvent(self, _event) -> None:
        self._hover_row = None
        self._hover_add = False
        if not self._drag:
            self.unsetCursor()
            self.update()

    def contextMenuEvent(self, event) -> None:
        if not self.project:
            return
        row = int((event.pos().y()-self.RULER)//self.ROW)
        if 0 <= row < len(self.project['layers']):
            layer = self.project['layers'][row]
            self.select.emit(layer['id'])
            moment = self._menu_time(event.pos().x(), layer)
            self._layer_menu(layer, moment).exec(event.globalPos())
        else:
            self._open_add_menu(event.globalPos())

    def mouseDoubleClickEvent(self, event) -> None:
        if not self.project or event.button() != Qt.MouseButton.LeftButton:
            return
        if self._drag and self._drag[0] != 'seek':
            self.edit_finished.emit()
        self._drag = None
        self._snap_guide = None
        if event.position().y() < self.RULER:
            self.reset_view()
            return
        row = int((event.position().y()-self.RULER)//self.ROW)
        if 0 <= row < len(self.project['layers']):
            layer = self.project['layers'][row]
            self.select.emit(layer['id'])
            moment = self._menu_time(event.position().x(), layer)
            self._layer_menu(layer, moment).exec(event.globalPosition().toPoint())

    def _menu_time(self, x, layer):
        moment = self.time if x < self.GUTTER else self._time_at(x)
        return max(layer['in'], min(layer['out']-1/self.project['fps'], round(moment*self.project['fps'])/self.project['fps']))

    def _layer_menu(self, layer, moment):
        menu = QMenu(self)
        heading = menu.addAction(layer['name'])
        heading.setEnabled(False)
        def action(label, key, parent=menu, editing=False):
            item = parent.addAction(label)
            item.setEnabled(not (editing and layer.get('locked')))
            item.triggered.connect(lambda _checked=False, key=key: self.action_requested.emit(key, layer['id'], moment))
            return item
        keys = QMenu('◆ Agregar fotograma clave', menu)
        keys_action = menu.addMenu(keys)
        for label, key in (('Transformación completa','all'),('Posición X','x'),('Posición Y','y'),('Escala X','scaleX'),('Escala Y','scaleY'),('Rotación','rotation'),('Opacidad','opacity')):
            action(label, 'key:'+key, keys, True)
        action('Quitar fotogramas en este instante', 'remove_keys', editing=True)
        menu.addSeparator()
        action('Animación de entrada…', 'animation')
        action('Propiedades…', 'properties')
        action('Ver esta capa en el tiempo', 'zoom_layer')
        menu.addSeparator()
        action('Entrada en el cabezal', 'trim_in', editing=True)
        action('Salida en el cabezal', 'trim_out', editing=True)
        action('Renombrar…', 'rename', editing=True)
        action('Duplicar', 'duplicate')
        action('Mostrar' if not layer.get('visible', True) else 'Ocultar', 'visibility')
        action('Desbloquear' if layer.get('locked') else 'Bloquear', 'lock')
        menu.addSeparator()
        action('Eliminar capa', 'delete', editing=True)
        menu._submenus = (keys, keys_action)
        return menu

    def _emit_seek(self, x: float) -> None:
        raw = self._time_at(x)
        snapped = self._snap_seek(raw)
        self._snap_guide = snapped if abs(snapped - raw) > 1e-3 else None
        self.seek.emit(snapped)

    def _paint_add_row(self, painter: QPainter, count: int) -> None:
        top = self.RULER + count * self.ROW
        if self._hover_add:
            painter.fillRect(0, top, self.width(), self.ROW, QColor("#17241f"))
        painter.setPen(QColor("#3ddec0"))
        painter.drawText(QRectF(10, top, self.GUTTER - 16, self.ROW), Qt.AlignmentFlag.AlignVCenter, "+  Nueva capa")
        painter.setPen(QPen(QColor("#1d6a60"), 1, Qt.PenStyle.DashLine))
        mid = top + self.ROW / 2
        painter.drawLine(int(self.GUTTER + 10), int(mid), self.width() - 16, int(mid))

    def _open_add_menu(self, global_pos) -> None:
        menu = QMenu(self)
        title = menu.addAction("Nueva capa")
        title.setEnabled(False)
        menu.addSeparator()
        for label, kind in LAYER_KINDS:
            action = menu.addAction(label)
            action.triggered.connect(lambda _checked=False, kind=kind: self.add_layer.emit(kind))
        menu.exec(global_pos)

    def _target(self, x: float, layer: dict) -> tuple[str, float | None]:
        key_time = None
        key_dist = KEY_HIT + 1
        for moment in _key_times(layer):
            distance = abs(x - self._x_of(moment))
            if distance <= KEY_HIT and distance < key_dist:
                key_time = moment
                key_dist = distance
        x0 = self._x_of(float(layer["in"]))
        x1 = self._x_of(float(layer["out"]))
        trim = None
        trim_dist = TRIM_HIT + 1
        if abs(x - x0) <= TRIM_HIT:
            trim, trim_dist = "in", abs(x - x0)
        if abs(x - x1) <= TRIM_HIT and abs(x - x1) < trim_dist:
            trim, trim_dist = "out", abs(x - x1)
        play_dist = abs(x - self._x_of(self.time))
        if key_time is not None and key_dist <= trim_dist and key_dist <= play_dist:
            return "keys", key_time
        if trim is not None and trim_dist <= play_dist:
            return trim, None
        if play_dist <= PLAY_HIT:
            return "seek", None
        if x0 <= x <= x1:
            return "move", None
        return "seek", None

    def _duration(self) -> float:
        if not self.project:
            return 0.1
        return max(0.1, float(self.project["duration"]))

    def visible_span(self) -> float:
        duration = self._duration()
        if self.view_span is None:
            return duration
        return max(0.35, min(duration, float(self.view_span)))

    def visible_start(self) -> float:
        duration = self._duration()
        span = self.visible_span()
        return max(0.0, min(max(0.0, duration - span), float(self.view_start)))

    def _zoom_at(self, x: float, factor: float) -> None:
        duration = self._duration()
        old_span = self.visible_span()
        old_start = self.visible_start()
        new_span = max(0.35, min(duration, old_span * factor))
        if new_span >= duration - 0.02:
            self.view_span = None
            self.view_start = 0.0
            self._view_updated()
            return
        track = max(1.0, self.width() - self.GUTTER)
        frac = min(1.0, max(0.0, (x - self.GUTTER) / track))
        cursor_t = old_start + frac * old_span
        self.view_span = new_span
        self.view_start = cursor_t - frac * new_span
        self._view_updated()

    def _tick_step(self) -> float:
        track = max(1.0, self.width() - self.GUTTER)
        pixels = track / max(0.01, self.visible_span())
        for step in (0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 15.0, 30.0, 60.0, 120.0, 300.0):
            if step * pixels >= 64:
                return step
        return 600.0

    def _snap_seek(self, moment: float) -> float:
        duration = self._duration()
        track = max(1.0, self.width() - self.GUTTER)
        tolerance = 10.0 / track * self.visible_span()
        points = [0.0, duration]
        for layer in self.project["layers"]:
            points.append(float(layer["in"]))
            points.append(float(layer["out"]))
        selected = self._layer(self.selected_id) if self.selected_id else None
        if selected is not None:
            points.extend(_key_times(selected))
        best = moment
        best_distance = tolerance
        for point in points:
            distance = abs(point - moment)
            if distance < best_distance:
                best = point
                best_distance = distance
        return max(0.0, min(duration, best))

    def _snap_moment(self, moment: float, layer_id: str) -> float:
        """Acerca un borde o un rombo al cabezal, al inicio, al final o a otra capa."""
        duration = self._duration()
        track = max(1.0, self.width() - self.GUTTER)
        tolerance = 10.0 / track * self.visible_span()
        points = [0.0, duration, float(self.time)]
        for layer in self.project["layers"]:
            if layer["id"] == layer_id:
                continue
            points.append(float(layer["in"]))
            points.append(float(layer["out"]))
        best = moment
        best_distance = tolerance
        for point in points:
            distance = abs(point - moment)
            if distance < best_distance:
                best = point
                best_distance = distance
        return max(0.0, min(duration, best))

    def _time_at(self, x: float) -> float:
        duration = self._duration()
        track = max(1.0, self.width() - self.GUTTER)
        unit = (x - self.GUTTER) / track
        moment = self.visible_start() + unit * self.visible_span()
        return max(0.0, min(duration, moment))

    def _x_of(self, time: float) -> float:
        track = max(1.0, self.width() - self.GUTTER)
        span = self.visible_span()
        return self.GUTTER + ((float(time) - self.visible_start()) / span) * track

    def _hover_cursor(self, pos) -> None:
        x = pos.x()
        y = pos.y()
        layers = self.project["layers"]
        row = int((y - self.RULER) // self.ROW) if y >= self.RULER else -1
        hover_row = row if 0 <= row < len(layers) else None
        hover_add = row == len(layers)
        changed = hover_row != self._hover_row or hover_add != self._hover_add
        self._hover_row = hover_row
        self._hover_add = hover_add
        near_play = x >= self.GUTTER and abs(x - self._x_of(self.time)) <= PLAY_HIT
        if y < self.RULER:
            self.setCursor(Qt.CursorShape.SizeHorCursor if near_play else Qt.CursorShape.ArrowCursor)
        elif hover_add:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        elif hover_row is None or x < self.GUTTER:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        else:
            kind, _key = self._target(x, layers[hover_row])
            if kind in ("in", "out"):
                self.setCursor(Qt.CursorShape.SplitHCursor)
            elif kind in ("keys", "move") or (kind == "seek" and near_play):
                self.setCursor(Qt.CursorShape.SizeHorCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
        if changed:
            self.update()

    def _layer(self, layer_id):
        if not self.project or not layer_id:
            return None
        for layer in self.project["layers"]:
            if layer["id"] == layer_id:
                return layer
        return None

    def _diamond(self, painter: QPainter, x: float, y: float, color: QColor, radius: float = 6) -> None:
        path = QPainterPath()
        path.moveTo(x, y - radius)
        path.lineTo(x + radius, y)
        path.lineTo(x, y + radius)
        path.lineTo(x - radius, y)
        path.closeSubpath()
        painter.setPen(QPen(QColor("#14161b"), 1.2))
        painter.setBrush(color)
        painter.drawPath(path)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        if not event.mimeData().hasUrls():
            event.ignore()
            return
        paths = []
        for url in event.mimeData().urls():
            local = url.toLocalFile()
            if local:
                paths.append(local)
        if paths:
            drop_time = self._time_at(event.position().x()) if event.position().x() >= self.GUTTER else self.time
            self.files_dropped.emit(paths, drop_time)
            event.acceptProposedAction()


def _key_times(layer: dict) -> list[float]:
    found = []
    transform = layer.get("transform") or {}
    for field in FIELDS:
        prop = transform.get(field)
        if isinstance(prop, dict):
            for key in prop.get("keys") or []:
                found.append(float(key.get("t", 0)))
    found.sort()
    unique = []
    for item in found:
        if not unique or abs(item - unique[-1]) > 1e-3:
            unique.append(item)
    return unique
