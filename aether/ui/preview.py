"""Visor de la composición. Arrastrar mueve la capa. La rueda hace zoom."""

from __future__ import annotations

import copy
import math

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..easing import sample, write_value
from ..motion import entrance
from ..paint import content_rect, hit_content, layer_visible, render_image, screen_point

_IMAGE_SUFFIXES = (".gif", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff")


class Preview(QWidget):
    selected = Signal(object)
    changed = Signal()
    edit_started = Signal()
    edit_finished = Signal()
    zoom_changed = Signal(float)
    text_edit = Signal(str)
    files_dropped = Signal(list)
    action_requested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.project = None
        self.time = 0.0
        self.selected_id = None
        self.auto_key = False
        self.ease = "easeOut"
        self.hand_tool = False
        self.presentation_mode = False
        self.user_zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self._drag = None
        self._guides = None
        self._hover_id = None
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setMinimumSize(320, 180)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

    def fit(self) -> None:
        self.user_zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.zoom_changed.emit(self.user_zoom)
        self.update()

    def geometry_fit(self):
        project = self.project
        if not project:
            return 0, 0, 1
        pad = 0 if self.presentation_mode else 36
        base = min(
            (self.width() - pad * 2) / project["width"],
            (self.height() - pad * 2) / project["height"],
        )
        base = max(0.02, base)
        fit = base * self.user_zoom
        dest_w = project["width"] * fit
        dest_h = project["height"] * fit
        ox = (self.width() - dest_w) / 2 + self.pan_x
        oy = (self.height() - dest_h) / 2 + self.pan_y
        return ox, oy, fit

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0c0d11"))
        project = self.project
        if not project:
            painter.end()
            return
        ox, oy, fit = self.geometry_fit()
        dpr = self.devicePixelRatioF()
        scale = max(0.08, min(2.0, fit * dpr))
        image = render_image(project, self.time, scale)
        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(dpr)
        dest = QRectF(ox, oy, project["width"] * fit, project["height"] * fit)
        painter.drawPixmap(dest, pixmap, QRectF(0, 0, image.width(), image.height()))
        if not self.presentation_mode:
            painter.setPen(QPen(QColor("#000000"), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(dest)
            if self._guides:
                painter.setPen(QPen(QColor("#3ddec0"), 1))
                if self._guides[0]:
                    painter.drawLine(int(ox + project["width"] * fit / 2), int(oy), int(ox + project["width"] * fit / 2), int(oy + dest.height()))
                if self._guides[1]:
                    painter.drawLine(int(ox), int(oy + project["height"] * fit / 2), int(ox + dest.width()), int(oy + project["height"] * fit / 2))
            hover = self._layer(self._hover_id)
            if hover is not None and hover["id"] != self.selected_id:
                self._draw_box(painter, hover, ox, oy, fit, QColor("#9bb6dd"))
            layer = self._selected_layer()
            if layer is not None and layer_visible(layer, self.time):
                self._draw_box(painter, layer, ox, oy, fit, QColor("#4c8dff"))
            if self._drag is None and self.user_zoom <= 1.05 and abs(self.pan_x) < 4 and abs(self.pan_y) < 4:
                font = QFont(painter.font())
                font.setPixelSize(11)
                painter.setFont(font)
                painter.setPen(QColor("#8e95a3"))
                painter.drawText(
                    QRectF(0, self.height() - 28, self.width(), 20),
                    Qt.AlignmentFlag.AlignCenter,
                    "Tiradores escalan · círculo gira · ⇧ proporciones / 15° · ⌥ arrastrar mueve el lienzo",
                )
        painter.end()

    def event(self, event):
        if event.type() == QEvent.Type.NativeGesture and self.project:
            if event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
                self.zoom_at(event.position(), math.exp(event.value()))
                event.accept()
                return True
        return super().event(event)

    def wheelEvent(self, event) -> None:
        if not self.project:
            event.ignore()
            return
        pixels = event.pixelDelta()
        zoom = event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier)
        if not pixels.isNull() and not zoom:
            self.pan_x += pixels.x()
            self.pan_y += pixels.y()
            self.update()
        else:
            amount = pixels.y() if not pixels.isNull() else event.angleDelta().y()*.18
            self.zoom_at(event.position(), math.exp(amount*.012))
        event.accept()

    def zoom_at(self, point, factor):
        if not self.project:
            return
        mx, my = point.x(), point.y()
        ox, oy, fit = self.geometry_fit()
        cx, cy = (mx-ox)/fit, (my-oy)/fit
        self.user_zoom = max(.2, min(8., self.user_zoom*factor))
        _ox, _oy, new_fit = self.geometry_fit()
        self.pan_x = mx-cx*new_fit-(self.width()-self.project['width']*new_fit)/2
        self.pan_y = my-cy*new_fit-(self.height()-self.project['height']*new_fit)/2
        self.zoom_changed.emit(self.user_zoom)
        self.update()

    def mousePressEvent(self, event) -> None:
        if not self.project or event.button() not in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            return
        if self.hand_tool or event.button() == Qt.MouseButton.MiddleButton or event.modifiers() & Qt.KeyboardModifier.AltModifier:
            self._drag = ("pan", event.position().x(), event.position().y(), self.pan_x, self.pan_y)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        handle = self._handle_at(event.position())
        layer = self._selected_layer()
        if handle is not None and layer is not None:
            self.edit_started.emit()
            cx, cy = self._comp_pos(event.position())
            transform = copy.deepcopy(layer['transform'])
            self._drag = ('transform', {'id':layer['id'], 'handle':handle, 'original':transform,
                           'angle': math.atan2(cy-sample(transform['y'],self.time), cx-sample(transform['x'],self.time)), 'turn':0.})
            return
        comp_x, comp_y = self._comp_pos(event.position())
        if event.modifiers() & Qt.KeyboardModifier.AltModifier or self._over_empty(comp_x, comp_y):
            hit = None if event.modifiers() & Qt.KeyboardModifier.AltModifier else self._hit(comp_x, comp_y)
        else:
            hit = self._hit(comp_x, comp_y)
        if hit is None:
            self._drag = ("pan", event.position().x(), event.position().y(), self.pan_x, self.pan_y)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.selected.emit(None)
            return
        self.selected.emit(hit["id"])
        self.edit_started.emit()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self._drag = (
            "move", hit["id"], comp_x, comp_y,
            sample(hit["transform"]["x"], self.time), sample(hit["transform"]["y"], self.time),
            event.position().x(), event.position().y(), False,
        )

    def mouseMoveEvent(self, event) -> None:
        if not self.project:
            return
        if not self._drag:
            self._update_hover(event.position())
            return
        if self._drag[0] == "pan":
            _kind, x0, y0, px, py = self._drag
            self.pan_x = px + (event.position().x() - x0)
            self.pan_y = py + (event.position().y() - y0)
            self.update()
            return
        if self._drag[0] == 'transform':
            self._transform_drag(event)
            return
        _kind, layer_id, x0, y0, origin_x, origin_y, press_x, press_y, started = self._drag
        if not started:
            if abs(event.position().x() - press_x) + abs(event.position().y() - press_y) < 3:
                return
            self._drag = ("move", layer_id, x0, y0, origin_x, origin_y, press_x, press_y, True)
        comp_x, comp_y = self._comp_pos(event.position())
        layer = self._layer(layer_id)
        if layer is None or layer.get("locked"):
            return
        _ox, _oy, fit = self.geometry_fit()
        snap = 8 / max(fit, 0.05)
        x = origin_x + (comp_x - x0)
        y = origin_y + (comp_y - y0)
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            if abs(comp_x-x0) >= abs(comp_y-y0):
                y = origin_y
            else:
                x = origin_x
        guide_x = abs(x - self.project["width"] / 2) <= snap
        guide_y = abs(y - self.project["height"] / 2) <= snap
        if guide_x:
            x = self.project["width"] / 2
        if guide_y:
            y = self.project["height"] / 2
        self._guides = (guide_x, guide_y)
        fps = self.project["fps"]
        layer["transform"]["x"] = write_value(layer["transform"]["x"], self.time, x, fps, self.auto_key, self.ease)
        layer["transform"]["y"] = write_value(layer["transform"]["y"], self.time, y, fps, self.auto_key, self.ease)
        self.changed.emit()
        self.update()

    def mouseReleaseEvent(self, _event) -> None:
        if self._drag and self._drag[0] in ("move", "transform"):
            self.edit_finished.emit()
        self._drag = None
        self._guides = None
        self.unsetCursor()
        self.update()

    def leaveEvent(self, _event) -> None:
        if self._hover_id is not None:
            self._hover_id = None
            self.update()
        if not self._drag:
            self.unsetCursor()

    def mouseDoubleClickEvent(self, event) -> None:
        if not self.project or event.button() != Qt.MouseButton.LeftButton:
            return
        comp_x, comp_y = self._comp_pos(event.position())
        hit = self._hit(comp_x, comp_y)
        if hit is not None and hit.get("type") == "text" and not hit.get("locked"):
            self.text_edit.emit(hit["id"])
            return
        if hit is None:
            self.fit()

    def dragEnterEvent(self, event) -> None:
        if self._image_paths(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if self._image_paths(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        paths = self._image_paths(event)
        if not paths:
            event.ignore()
            return
        self.files_dropped.emit(paths)
        event.acceptProposedAction()

    def _image_paths(self, event) -> list[str]:
        mime = event.mimeData()
        if not mime.hasUrls():
            return []
        paths = []
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if path.lower().endswith(_IMAGE_SUFFIXES):
                paths.append(path)
        return paths

    def _draw_box(self, painter: QPainter, layer, ox: float, oy: float, fit: float, color: QColor) -> None:
        rect = content_rect(layer)
        corners = (
            (rect.left(), rect.top()),
            (rect.right(), rect.top()),
            (rect.right(), rect.bottom()),
            (rect.left(), rect.bottom()),
        )
        points = []
        for px, py in corners:
            sx, sy = screen_point(layer, self.time, px, py)
            points.append(QPointF(ox + sx * fit, oy + sy * fit))
        painter.setPen(QPen(color, 1.25))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for start, end in zip(points, points[1:] + points[:1]):
            painter.drawLine(start, end)
        if layer['id'] == self.selected_id and not layer.get('locked'):
            handles = self._handle_positions(layer)
            painter.setBrush(QColor('#f4f8ff'))
            for point in handles[:8]:
                painter.drawRoundedRect(QRectF(point.x()-3.5,point.y()-3.5,7,7),1.5,1.5)
            painter.drawLine(handles[1], handles[8])
            painter.drawEllipse(handles[8],4.5,4.5)
            width = abs(rect.width()*sample(layer['transform']['scaleX'],self.time)/100)
            height = abs(rect.height()*sample(layer['transform']['scaleY'],self.time)/100)
            bottom = handles[5]
            chip = QRectF(bottom.x()-48, bottom.y()+12,96,22)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor('#285fba'))
            painter.drawRoundedRect(chip,6,6)
            painter.setPen(QColor('#ffffff'))
            font=QFont(painter.font());font.setPixelSize(10);painter.setFont(font)
            painter.drawText(chip,Qt.AlignmentFlag.AlignCenter,f'{width:.0f} × {height:.0f}')

    def _local_handles(self, layer):
        r = content_rect(layer)
        return [(r.left(),r.top()),(r.center().x(),r.top()),(r.right(),r.top()),
                (r.right(),r.center().y()),(r.right(),r.bottom()),(r.center().x(),r.bottom()),
                (r.left(),r.bottom()),(r.left(),r.center().y())]

    def _handle_positions(self, layer):
        ox, oy, fit = self.geometry_fit()
        points=[]
        for x,y in self._local_handles(layer):
            x,y=screen_point(layer,self.time,x,y)
            points.append(QPointF(ox+x*fit,oy+y*fit))
        vx,vy=points[2].x()-points[0].x(),points[2].y()-points[0].y()
        length=max(.01,math.hypot(vx,vy))
        points.append(points[1]+QPointF(vy/length*26,-vx/length*26))
        return points

    def _handle_at(self, point):
        layer=self._selected_layer()
        if layer is None or layer.get('locked') or not layer_visible(layer,self.time):
            return None
        for index,handle in enumerate(self._handle_positions(layer)):
            if math.hypot(point.x()-handle.x(),point.y()-handle.y()) <= 9:
                return index
        return None

    def _transform_drag(self, event):
        data=self._drag[1]
        layer=self._layer(data['id'])
        if layer is None or layer.get('locked'):
            return
        original=data['original']
        cx,cy=self._comp_pos(event.position())
        values={key:sample(value,self.time) for key,value in original.items()}
        handle=data['handle']
        shift=event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        if handle == 8:
            angle=math.atan2(cy-values['y'],cx-values['x'])
            delta=angle-data['angle']
            data['turn']+=math.atan2(math.sin(delta),math.cos(delta))
            data['angle']=angle
            rotation=values['rotation']+math.degrees(data['turn'])
            changes={'rotation':round(rotation/15)*15 if shift else rotation}
        else:
            handles=self._local_handles(layer)
            hx,hy=handles[handle];ax,ay=handles[(handle+4)%8]
            # Keep the opposite handle fixed in composition coordinates.
            snapshot={**layer,'transform':original}
            fx,fy=screen_point(snapshot,self.time,ax,ay)
            angle=math.radians(values['rotation']);cos=math.cos(angle);sin=math.sin(angle)
            dx=(cx-fx)*cos+(cy-fy)*sin
            dy=-(cx-fx)*sin+(cy-fy)*cos
            mdx,mdy,mscale,_=entrance(layer,self.time)
            sx=dx/((hx-ax)*mscale)*100 if abs(hx-ax)>.001 else values['scaleX']
            sy=dy/((hy-ay)*mscale)*100 if abs(hy-ay)>.001 else values['scaleY']
            if shift:
                ratios=[sx/values['scaleX'] if abs(values['scaleX'])>.001 else 1,sy/values['scaleY'] if abs(values['scaleY'])>.001 else 1]
                ratio=max(ratios,key=lambda r:abs(r-1))
                sx,sy=values['scaleX']*ratio,values['scaleY']*ratio
            sx=max(-400,min(400,sx));sy=max(-400,min(400,sy))
            sx=sx if abs(sx)>=.5 else math.copysign(.5,sx or values['scaleX'])
            sy=sy if abs(sy)>=.5 else math.copysign(.5,sy or values['scaleY'])
            lx=((ax-values['anchorX'])*mscale+mdx)*sx/100;ly=((ay-values['anchorY'])*mscale+mdy)*sy/100
            changes={'scaleX':sx,'scaleY':sy,'x':fx-lx*cos+ly*sin,'y':fy-lx*sin-ly*cos}
        layer['transform']=copy.deepcopy(original)
        for field,value in changes.items():
            layer['transform'][field]=write_value(layer['transform'][field],self.time,value,self.project['fps'],self.auto_key,self.ease)
        self.changed.emit();self.update()

    def _update_hover(self, point) -> None:
        handle = self._handle_at(point)
        if handle is not None:
            self.setCursor(Qt.CursorShape.CrossCursor if handle == 8 else Qt.CursorShape.SizeFDiagCursor if handle % 2 == 0 else Qt.CursorShape.SizeVerCursor if handle in (1,5) else Qt.CursorShape.SizeHorCursor)
            return
        comp_x, comp_y = self._comp_pos(point)
        hit = self._hit(comp_x, comp_y)
        new_id = hit["id"] if hit is not None else None
        if hit is not None and not hit.get("locked"):
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        if new_id != self._hover_id:
            self._hover_id = new_id
            self.update()

    def _comp_pos(self, point) -> tuple[float, float]:
        ox, oy, fit = self.geometry_fit()
        return (point.x() - ox) / fit, (point.y() - oy) / fit

    def _hit(self, comp_x: float, comp_y: float):
        if not self.project:
            return None
        if comp_x < 0 or comp_y < 0 or comp_x > self.project["width"] or comp_y > self.project["height"]:
            return None
        for layer in self.project["layers"]:
            if hit_content(layer, self.time, comp_x, comp_y):
                return layer
        return None

    def _over_empty(self, comp_x: float, comp_y: float) -> bool:
        return self._hit(comp_x, comp_y) is None

    def _selected_layer(self):
        return self._layer(self.selected_id)

    def _layer(self, layer_id):
        if not self.project or not layer_id:
            return None
        for layer in self.project["layers"]:
            if layer["id"] == layer_id:
                return layer
        return None
