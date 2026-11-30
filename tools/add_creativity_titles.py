"""Editable title and watercolor subscribe sequence for the six-minute café."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import math
from pathlib import Path
import subprocess
import sys
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QRectF, QPointF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen, QColor
from aether.model import make_text, make_image, make_shape, kf
from aether.paint import render_image, tight_bytes
from aether.project_io import load_project_file, save_project_file

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = os.environ.get('AETHER_SUBSCRIBE_STYLE') == 'reference'
POLISHED = REFERENCE or os.environ.get('AETHER_SUBSCRIBE_STYLE') == 'polished'
RED = POLISHED or os.environ.get('AETHER_SUBSCRIBE_STYLE') == 'youtube'
OUT = ROOT / ('data/exports/lofi-creativity-polished' if POLISHED else 'data/exports/lofi-creativity-red' if RED else 'data/exports/lofi-creativity')
MEDIA = ROOT / ('data/media/subscribe-polished' if POLISHED else 'data/media/subscribe-youtube' if RED else 'data/media/subscribe-watercolor')
if REFERENCE:
    OUT = ROOT / 'data/exports/lofi-creativity-engagement'
    MEDIA = ROOT / 'data/media/subscribe-engagement'
FF = '/opt/homebrew/bin/ffmpeg'

def fade(layer, start, end, peak=100):
    layer['transform']['opacity'] = kf([(start,0),(start+1,peak),(end-1,peak),(end,0)], 'easeInOut')
    return layer

def main():
    app = QApplication([])
    OUT.mkdir(parents=True,exist_ok=True)
    frames = MEDIA / 'frames'
    frames.mkdir(parents=True,exist_ok=True)
    brush = QImage(8,8,QImage.Format.Format_ARGB32) if RED else QImage(sys.argv[1])
    if RED:
        brush.fill(QColor('#ff0000'))
    if brush.isNull():
        raise ValueError('No se pudo leer la acuarela')
    # Crop transparent margins while retaining the soft pigment edges.
    minx,miny,maxx,maxy = brush.width(),brush.height(),0,0
    for y in range(brush.height()):
        for x in range(brush.width()):
            if brush.pixelColor(x,y).alpha()>8:
                minx,miny,maxx,maxy=min(minx,x),min(miny,y),max(maxx,x),max(maxy,y)
    brush=brush.copy(minx,miny,maxx-minx+1,maxy-miny+1)
    brush.save(str(MEDIA/'watercolor-brush.png'))
    for i in range(240):
        t=i/24
        if POLISHED:
            if REFERENCE:
                from subscribe_reference import draw_subscribe
            else:
                from subscribe_design import draw_subscribe
            draw_subscribe(t).save(str(frames/f'{i:04d}.png'))
            continue
        image=QImage(800,240,QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        p=QPainter(image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        press=1-.025*max(0,math.sin((t-3)*math.pi/.3)) if 3<t<3.3 else 1
        p.translate(400,120)
        p.scale(press,press)
        if RED:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0,0,0,45))
            p.drawRoundedRect(QRectF(-380,-78,760,168),22,22)
            p.setBrush(QColor('#ff0000'))
            p.drawRoundedRect(QRectF(-380,-84,760,168),22,22)
            p.setPen(QPen(QColor(255,255,255,60),1))
            p.drawLine(QPointF(196,-48),QPointF(196,48))
        else:
            p.drawImage(QRectF(-390,-95,780,190),brush)
        p.save()
        p.translate(273,-4)
        angle=13*math.sin((t-4)*26)*math.exp(-(t-4)*1.8) if 4<t<7 else 0
        p.rotate(angle)
        p.setBrush(QColor('#ffffff'))
        p.setPen(QPen(QColor('#ffffff'),3,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
        bell=QPainterPath()
        bell.moveTo(-27,23);bell.lineTo(-20,10);bell.lineTo(-20,-12)
        bell.cubicTo(-20,-41,20,-41,20,-12)
        bell.lineTo(20,10);bell.lineTo(27,23);bell.closeSubpath()
        p.drawPath(bell)
        p.drawEllipse(QRectF(-6,28,12,9))
        p.drawLine(QPointF(0,-43),QPointF(0,-35))
        if 4<t<6:
            p.setOpacity(1-(t-4)/2)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(-42,-49,84,90),-30*16,60*16)
            p.drawArc(QRectF(-42,-49,84,90),150*16,60*16)
        p.restore()
        if 1.7<t<4.7:
            u=min(1,(t-1.7)/1.1)
            cx=100+150*max(0,min(1,(t-3.3)/.7))
            cy=20+90*(1-u)**3
            p.translate(cx,cy)
            p.setPen(QPen(QColor('#594435'),2.5))
            p.setBrush(QColor('#fff8e9'))
            cursor=QPainterPath();cursor.moveTo(0,0);cursor.lineTo(0,38)
            cursor.lineTo(11,28);cursor.lineTo(21,46);cursor.lineTo(29,41)
            cursor.lineTo(20,23);cursor.lineTo(35,22);cursor.closeSubpath()
            p.drawPath(cursor)
        p.end()
        image.save(str(frames/f'{i:04d}.png'))
    command=['/opt/homebrew/bin/img2webp','-loop','0','-lossless','-m','2']
    for i,frame in enumerate(sorted(frames.glob('*.png'))):
        command += ['-d',str((42,41,42)[i%3]),str(frame)]
    asset=MEDIA/'subscribe-watercolor-10s.webp'
    subprocess.run(command+['-o',str(asset)],check=True)
    project=load_project_file(ROOT/'data/projects/Cafe-lofi-natural-4K.aether')
    project['name']='Chill Lofi for Creativity · Lofi Acuarela · 4K'
    title=fade(make_text('Título · Chill Lofi','Chill Lofi',230,1770,0,10,size=104,align='left',fill='#fff0d0',font='display'),0,10)
    subtitle=fade(make_text('Título · for Creativity','for Creativity',234,1880,0,10,size=84,align='left',fill='#fff0d0',weight=400),0,10)
    brand=fade(make_text('Canal · Lofi Acuarela','LOFI ACUARELA',238,1980,0,10,size=36,tracking=5,align='left',fill='#e2c392'),0,10)
    plate=fade(make_shape('Sombra del título','rect',810,1860,1320,370,0,10,fill='#241b17',radius=32),0,10,70)
    button=fade(make_image('Subscribe · acuarela y campanita',str(asset),850,1850,800,240,11,21),11,21)
    button['transform'].update(scaleX=150,scaleY=150)
    subscribe=make_text('Botón · Subscribe','Subscribe',760,1844,11,14.25,size=68,fill='#fff3d9')
    subscribe['transform']['opacity']=kf([(11,0),(12,100),(14.1,100),(14.25,0)],'easeInOut')
    subscribed=make_text('Botón · Subscribed','Subscribed',760,1844,14.1,21,size=64,fill='#fff3d9')
    subscribed['transform']['opacity']=kf([(14.1,0),(14.3,100),(20,100),(21,0)],'easeInOut')
    if RED:
        button['name']='Subscribe · rojo y campanita'
        subscribe['text'].update(content='SUBSCRIBE',size=82,fill='#ffffff')
        subscribed['text'].update(content='SUBSCRIBED',size=76,fill='#ffffff')
    project['layers']=[subscribe,subscribed,button,title,subtitle,brand,plate]+project['layers']
    if POLISHED:
        button['name']='Subscribe · clic y campanita refinados'
        project['layers']=project['layers'][2:]
        project['name']='Chill Lofi for Creativity · Subscribe refinado · 4K'
        if REFERENCE:
            button['name']='Like · Subscribe · Campanita'
            project['name']='Chill Lofi for Creativity · Like y Subscribe · 4K'
    save_project_file(OUT/'Chill-Lofi-for-Creativity.aether',project)
    for t,name in ((3,'titulo'),(16,'subscribe')):
        render_image(project,t,scale=.5).save(str(OUT/f'preview-{name}.png'))
    print('Proyecto editable guardado; renderizando introducción',flush=True)
    intro=OUT/'intro-24s-4k.mp4'
    proc=subprocess.Popen([FF,'-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s','3840x2160','-r','24','-i','-',
        '-an','-c:v','libx264','-preset','fast','-crf','18','-pix_fmt','yuv420p',str(intro)],stdin=subprocess.PIPE)
    for i in range(576):
        proc.stdin.write(tight_bytes(render_image(project,i/24)))
        if i%96==0:print(f'Intro: {i}/576',flush=True)
    proc.stdin.close()
    if proc.wait():raise RuntimeError('Falló la introducción')
    playlist=OUT/'sequence.txt'
    loop=ROOT/'data/exports/lofi-4k-v3/bucle-4k.mp4'
    playlist.write_text(f"file '{intro}'\n"+f"file '{loop}'\n"*28)
    subprocess.run([FF,'-y','-loglevel','error','-f','concat','-safe','0','-i',str(playlist),'-i',project['audio'],
        '-map','0:v:0','-map','1:a:0','-t','360','-c:v','copy','-af','apad,afade=t=in:d=2,afade=t=out:st=355:d=5',
        '-c:a','aac','-b:a','320k','-ar','48000','-movflags','+faststart',str(OUT/'Chill-Lofi-for-Creativity-4K-6min.mp4')],check=True)
    print('Vídeo 4K terminado',flush=True)

if __name__=='__main__':main()
