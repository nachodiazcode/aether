"""Interaction checks for trackpad navigation, keyframes and direct canvas editing."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import copy,math
from PySide6.QtCore import QPointF,QPoint,Qt,QEvent
from PySide6.QtWidgets import QApplication
from aether.model import blank_project,make_shape
from aether.easing import sample,key_at
from aether.paint import screen_point
from aether.ui.main_window import MainWindow
from aether.ui.app import STYLE

app=QApplication([]);app.setStyle('Fusion');app.setStyleSheet(STYLE)
class Mouse:
 def __init__(self,pos,mods=Qt.KeyboardModifier.NoModifier):self.pos=QPointF(pos);self.mods=mods
 def position(self):return self.pos
 def button(self):return Qt.MouseButton.LeftButton
 def modifiers(self):return self.mods
class Wheel(Mouse):
 def __init__(self,pos,pixel=(0,0),angle=(0,0),mods=Qt.KeyboardModifier.NoModifier):super().__init__(pos,mods);self.pixel=QPoint(*pixel);self.angle=QPoint(*angle);self.accepted=None
 def pixelDelta(self):return self.pixel
 def angleDelta(self):return self.angle
 def accept(self):self.accepted=True
 def ignore(self):self.accepted=False
class Pinch(Mouse):
 def type(self):return QEvent.Type.NativeGesture
 def gestureType(self):return Qt.NativeGestureType.ZoomNativeGesture
 def value(self):return .15
 def accept(self):pass

w=MainWindow();p=blank_project();p.update(width=640,height=360,duration=8)
p['layers']=[make_shape('Shape','rect',320,180,200,80,0,8,fill='#73aaff')]
p['layers'][0]['transform']['rotation']=25
p['layers'][0]['transform']['anchorX']=10
w.project=p;w.selected_id=p['layers'][0]['id'];w.time=2;w.bind();w.resize(1440,900);w.show();app.processEvents();w.preview.setFocus()
v=w.preview;t=w.timeline
# Zoom is anchored to the same time beneath the cursor, then scroll pans.
x=t.GUTTER+(t.width()-t.GUTTER)*.4
before=t._time_at(x);t._zoom_at(x,.5)
assert abs(t._time_at(x)-before)<1e-6
span=t.visible_span();start=t.visible_start()
t.wheelEvent(Wheel(QPointF(x,20),pixel=(-40,0)))
assert t.visible_span()==span and t.visible_start()>start
vertical=Wheel(QPointF(x,20),pixel=(0,20));t.wheelEvent(vertical);assert vertical.accepted is False
pinch=Pinch(QPointF(x,20));t.event(pinch);assert t.visible_span()<span
# Trackpad panning doesn't unexpectedly zoom the scene.
z=v.user_zoom;v.wheelEvent(Wheel(QPointF(300,200),pixel=(12,18)))
assert v.user_zoom==z and v.pan_x==12 and v.pan_y==18
ox,oy,fit=v.geometry_fit();point=QPointF(330,220);comp=((point.x()-ox)/fit,(point.y()-oy)/fit)
v.event(Pinch(point));ox,oy,fit=v.geometry_fit()
assert abs((point.x()-ox)/fit-comp[0])<1e-6
assert abs((point.y()-oy)/fit-comp[1])<1e-6
v.fit()
# Resize a rotated, non-default-anchor shape, keeping its opposite corner fixed.
layer=w.current_layer();fixed=screen_point(layer,w.time,-100,40)
handles=v._handle_positions(layer);press=handles[2]
n=len(w.undo);v.mousePressEvent(Mouse(press));v.mouseMoveEvent(Mouse(press+QPointF(35,-20)));v.mouseReleaseEvent(Mouse(press))
now=screen_point(w.current_layer(),w.time,-100,40)
assert math.dist(fixed,now)<1e-6,'opposite corner moved'
assert len(w.undo)==n+1,'resize should be one undo operation'
w.undo_action();assert sample(w.current_layer()['transform']['scaleX'],2)==100
# Rotation control snaps to 15° with Shift.
layer=w.current_layer();press=v._handle_positions(layer)[8]
ox,oy,fit=v.geometry_fit();pivot=QPointF(ox+320*fit,oy+180*fit)
d=press-pivot;a=math.radians(38)
target=pivot+QPointF(d.x()*math.cos(a)-d.y()*math.sin(a),d.x()*math.sin(a)+d.y()*math.cos(a))
v.mousePressEvent(Mouse(press));v.mouseMoveEvent(Mouse(target,Qt.KeyboardModifier.ShiftModifier));v.mouseReleaseEvent(Mouse(target))
assert sample(w.current_layer()['transform']['rotation'],2)==60
w.undo_action()
# Context-menu actions add keys without changing values, and undo/redo work.
layer=w.current_layer();menu=t._layer_menu(layer,2)
keys=next(a.menu() for a in menu.actions() if a.menu())
keys.actions()[0].trigger()
assert all(key_at(prop,2,24) for prop in w.current_layer()['transform'].values())
count=len(w.undo);w._layer_action('key:all',layer['id'],2);assert len(w.undo)==count
w.undo_action();assert not isinstance(w.current_layer()['transform']['x'],dict)
w.redo_action();assert key_at(w.current_layer()['transform']['x'],2,24)
w._layer_action('remove_keys',layer['id'],2);assert not isinstance(w.current_layer()['transform']['x'],dict)
w.current_layer()['locked']=True
assert v._handle_at(v._handle_positions(w.current_layer())[0]) is None
count=len(w.undo);w._layer_action('key:x',layer['id'],3);assert len(w.undo)==count
w.current_layer()['locked']=False
w.inspector_tabs.setCurrentIndex(2)
for width in (1440,1280):
 w.resize(width,800);app.processEvents();assert w.width()==width,(width,w.width())
app.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()
w.resize(1440,900);app.processEvents();w.grab().save('/tmp/aether-editor-ux.png')
w.close()
print('Trackpad, pinch anchors, resize/rotate, one-step undo, keyframe menus, locks and window sizes OK')
