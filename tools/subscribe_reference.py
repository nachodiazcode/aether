"""White engagement bar inspired by the user's Dribbble reference."""
import math
from PySide6.QtCore import QPointF,QRectF,Qt
from PySide6.QtGui import QColor,QFont,QImage,QPainter,QPainterPath,QPen
from subscribe_design import smooth

def draw_subscribe(t):
    image=QImage(800,240,QImage.Format.Format_ARGB32_Premultiplied);image.fill(0)
    p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    enter=smooth(t/.8);p.translate(400,120+10*(1-enter));p.scale(.96+.04*enter,.96+.04*enter)
    p.setPen(Qt.PenStyle.NoPen)
    for r in range(10,0,-2):
        p.setBrush(QColor(0,0,0,5));p.drawRoundedRect(QRectF(-380-r,-85-r+7,760+2*r,170+2*r),48+r,48+r)
    p.setBrush(QColor('#fafafa'));p.drawRoundedRect(QRectF(-380,-85,760,170),48,48)
    # Thumb, with a short spring response after its click.
    p.save();p.translate(-285,0)
    dt=t-2;spring=1+.14*math.sin(dt*15)*math.exp(-dt*5) if 0<dt<.7 else 1
    p.scale(spring,spring);p.setBrush(QColor('#ff0000' if t>=2 else '#171717'))
    p.drawRoundedRect(QRectF(-42,-9,15,48),4,4)
    thumb=QPainterPath();thumb.moveTo(-22,-7);thumb.lineTo(0,-31);thumb.cubicTo(12,-48,22,-37,17,-23)
    thumb.lineTo(12,-9);thumb.lineTo(37,-9);thumb.cubicTo(48,-9,48,0,44,10)
    thumb.lineTo(31,35);thumb.quadTo(28,40,20,40);thumb.lineTo(-22,40);thumb.closeSubpath();p.drawPath(thumb);p.restore()
    p.save();press=math.sin(math.pi*max(0,min(1,(t-4)/.3)))**2;p.scale(1-.035*press,1-.035*press)
    p.setBrush(QColor('#ff0000' if t<4.15 else '#242424'));p.drawRoundedRect(QRectF(-202,-49,404,98),35,35)
    p.setPen(QColor('#ffffff'));font=QFont('Helvetica Neue');font.setPixelSize(43);font.setWeight(QFont.Weight.DemiBold);p.setFont(font)
    p.drawText(QRectF(-202,-49,404,98),Qt.AlignmentFlag.AlignCenter,'Subscribe' if t<4.15 else 'Subscribed');p.restore()
    # Outline bell swings about its hanging point.
    p.save();p.translate(289,-33);dt=t-6.1
    p.rotate(18*math.sin(dt*23)*math.exp(-dt*2.4) if 0<dt<2 else 0)
    p.setPen(QPen(QColor('#171717'),5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor('#171717') if t>=6.1 else Qt.BrushStyle.NoBrush)
    bell=QPainterPath();bell.moveTo(-30,51);bell.lineTo(-22,37);bell.lineTo(-22,20);bell.cubicTo(-22,-8,22,-8,22,20)
    bell.lineTo(22,37);bell.lineTo(30,51);bell.closeSubpath();p.drawPath(bell)
    p.setBrush(QColor('#171717'));p.drawEllipse(QRectF(-6,58,12,7));p.drawLine(QPointF(0,-7),QPointF(0,-1));p.restore()
    if 0<dt<1.7:
        p.save();p.setOpacity(1-smooth(dt/1.7));p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor('#171717'),3,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(248,-46,82,90),-30*16,60*16);p.drawArc(QRectF(248,-46,82,90),150*16,60*16);p.restore()
    if 1<t<7:
        if t<2.5:
            u=smooth((t-1)/.75);x=-285;y=16+90*(1-u)
        elif t<4.6:
            u=smooth((t-2.5)/1);x=-285+345*u;y=16+10*u
        else:
            u=smooth((t-4.6)/1);x=60+229*u;y=26-7*u
        p.save();p.setOpacity(smooth((t-1)/.2)*(1-smooth((t-6.65)/.35)));p.translate(x,y)
        p.setPen(QPen(QColor('#ffffff'),3.5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin));p.setBrush(QColor('#101010'))
        cursor=QPainterPath();cursor.moveTo(0,0);cursor.lineTo(0,31);cursor.lineTo(9,24);cursor.lineTo(17,39);cursor.lineTo(25,34);cursor.lineTo(17,20);cursor.lineTo(31,19);cursor.closeSubpath();p.drawPath(cursor);p.restore()
    p.end();return image
