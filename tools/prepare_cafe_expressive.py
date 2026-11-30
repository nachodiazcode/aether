"""Package and visually check the expressive café revision."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QRect
from PySide6.QtGui import QImage, QPainter
from aether.animated import gif_frame
from aether.project_io import load_project_file, save_project_file

root = Path(__file__).resolve().parents[1]
app = QApplication([])
natural = os.environ.get('AETHER_CAFE_VERSION') == '3'
media = root / ('data/media/creative-cafe-natural' if natural else 'data/media/creative-cafe-expressive')
path = str(media / 'cafe-expressive.webp')
p = load_project_file(root / 'data/exports/lofi-4k/Cafe-lofi-4K-6min.aether')
p['name'] = 'Café lofi · Expresión y escritura v2 · 4K'
p['layers'][0]['name'] = 'Escritura alternada · sonrisa · respiración · parpadeos'
p['layers'][0]['image']['path'] = path
if natural:
    p['name'] = 'Café lofi · Escritura natural v3 · 4K'
    p['layers'][0]['name'] = 'Chica escribiendo · gestos y pausas'
save_project_file(root / ('data/projects/Cafe-lofi-natural-4K.aether' if natural else 'data/projects/Cafe-lofi-expresivo-4K.aether'), p)
a = gif_frame(path, 0).copy()
b = gif_frame(path, 6.125).copy()
assert a.copy(QRect(790,435,45,35)) != b.copy(QRect(790,435,45,35)), 'Mouth must move'
assert a.copy(QRect(560,650,150,100)) != b.copy(QRect(560,650,150,100)), 'Hands must move'
assert a.copy(QRect(1300,550,200,200)) == b.copy(QRect(1300,550,200,200)), 'Room must stay stable'
sheet = QImage(900,300,QImage.Format.Format_RGB32)
painter = QPainter(sheet)
for i,t in enumerate((0,3,6)):
    frame = gif_frame(path,t)
    painter.drawImage(QRect(i*300,0,300,300),frame,QRect(760,390,100,100))
painter.end()
sheet.save(str(media/'expresiones.png'))
print('Proyecto y cambios de boca/manos verificados',flush=True)
