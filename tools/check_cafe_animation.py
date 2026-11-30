import os
os.environ['QT_QPA_PLATFORM']='offscreen'
from pathlib import Path
from time import perf_counter
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QRect
from aether.project_io import load_project_file
from aether.animated import gif_frame,clear_animation
from aether.paint import render_image
from aether.ui.main_window import MainWindow
from aether.ui.app import STYLE
app=QApplication([]);app.setStyle('Fusion');app.setStyleSheet(STYLE)
p=load_project_file('data/projects/Lofi Chill for Inspiration HQ.aether')
path=next(l['image']['path'] for l in p['layers'] if l['type']=='image' and 'Escena' in l['name'])
t0=perf_counter()
a=gif_frame(path,0).copy()
closed=gif_frame(path,2.833).copy()
opened=gif_frame(path,3.2).copy()
assert (a.width(),a.height())==(1600,900)
eye=QRect(790,375,50,50)
assert closed.copy(eye)!=a.copy(eye)
def difference(frame):
    total=0
    for y in range(eye.top(),eye.bottom()+1):
        for x in range(eye.left(),eye.right()+1):
            a1=a.pixelColor(x,y);b1=frame.pixelColor(x,y)
            total+=abs(a1.red()-b1.red())+abs(a1.green()-b1.green())+abs(a1.blue()-b1.blue())
    return total
print('Eye differences, closed/open:',difference(closed),difference(opened))
assert difference(closed)>difference(opened)*3, 'eyes should reopen' 
assert gif_frame(path,8)==a, 'seamless time loop'
assert gif_frame(path,352)==a, 'long seek loops'
image=render_image(p,2.833);assert not image.isNull()
image.save('data/exports/creative-cafe-hq-preview.png')
w=MainWindow();w.project=p;w.bind();w.resize(1440,900);w.show();app.processEvents()
assert w.project['duration']==360
assert sum(l['type']=='text' for l in w.project['layers'])==2
w.close()
print(f'HQ blink / reopen / loop / long seek / packaged project OK ({perf_counter()-t0:.2f}s)')
