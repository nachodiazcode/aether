"""Encode a supersampled CTA with exact millisecond timing at 60 fps."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import subprocess
from PySide6.QtWidgets import QApplication
from subscribe_smooth import draw_subscribe

root=Path(__file__).resolve().parents[1]
media=root/'data/media/subscribe-smooth'
frames=media/'frames'
frames.mkdir(parents=True,exist_ok=True)
app=QApplication([])
for i in range(600):
    draw_subscribe(i/60).save(str(frames/f'{i:04d}.png'))
command=['/opt/homebrew/bin/img2webp','-loop','0','-lossless','-m','2']
for i,frame in enumerate(sorted(frames.glob('*.png'))):
    delay=(i+1)*1000//60-i*1000//60
    command+=['-d',str(delay),str(frame)]
subprocess.run(command+['-o',str(media/'subscribe-60fps.webp')],check=True)
print('600 frames · 10 s · 60 fps CTA ready',flush=True)
