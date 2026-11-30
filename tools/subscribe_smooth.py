"""Continuous, restrained motion for the 60 fps engagement bar."""
import math
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen


def ease(u):
    """Quintic easing: zero velocity and acceleration at each end."""
    u = max(0.0, min(1.0, u))
    return u*u*u*(10 + u*(-15 + 6*u))


def blend(a, b, u):
    u = ease(u)
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x+(y-x)*u) for x,y in zip(a.getRgb(),b.getRgb())))


def pulse(t, at, depth=.04):
    if t < at:
        return 1.0
    if t < at+.14:
        return 1-depth*ease((t-at)/.14)
    return 1-depth*(1-ease((t-at-.14)/.25))


def bezier(a, b, c, d, u):
    v=1-u
    return (v*v*v*a[0]+3*v*v*u*b[0]+3*v*u*u*c[0]+u*u*u*d[0],
            v*v*v*a[1]+3*v*v*u*b[1]+3*v*u*u*c[1]+u*u*u*d[1])


def cursor_position(t):
    if t < 2.65:
        return bezier((-320,105),(-330,60),(-315,18),(-285,10),ease((t-.7)/1.1))
    if t < 4.65:
        return bezier((-285,10),(-180,58),(-25,60),(50,12),ease((t-2.65)/1.15))
    return bezier((50,12),(120,50),(242,47),(289,10),ease((t-4.65)/1.25))


def bell_angle(t):
    dt=t-6.2
    if not 0<dt<1.8:
        return 0.0
    # Gentle oscillation; the smooth envelope avoids an impulse at activation.
    envelope=math.sin(math.pi*dt/1.8)**2
    return 10*math.sin(2*math.pi*1.8*dt)*envelope*math.exp(-dt*.8)


def draw_subscribe(t):
    # Render icons and type at twice the display size for clean 4K compositing.
    image=QImage(1600,480,QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    p=QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.scale(2,2);p.translate(400,120)
    p.setPen(Qt.PenStyle.NoPen)
    for r in range(10,0,-2):
        p.setBrush(QColor(0,0,0,5))
        p.drawRoundedRect(QRectF(-380-r,-85-r+6,760+2*r,170+2*r),48+r,48+r)
    p.setBrush(QColor('#fafafa'))
    p.drawRoundedRect(QRectF(-380,-85,760,170),48,48)

    p.save();p.translate(-285,0);s=pulse(t,2,.045);p.scale(s,s)
    p.setBrush(blend('#171717','#ff0000',(t-2.08)/.24))
    p.drawRoundedRect(QRectF(-42,-9,15,48),4,4)
    thumb=QPainterPath();thumb.moveTo(-22,-7);thumb.lineTo(0,-31)
    thumb.cubicTo(12,-48,22,-37,17,-23);thumb.lineTo(12,-9);thumb.lineTo(37,-9)
    thumb.cubicTo(48,-9,48,0,44,10);thumb.lineTo(31,35)
    thumb.quadTo(28,40,20,40);thumb.lineTo(-22,40);thumb.closeSubpath();p.drawPath(thumb);p.restore()

    p.save();s=pulse(t,4,.035);p.scale(s,s)
    p.setBrush(blend('#ff0000','#292929',(t-4.12)/.28))
    p.drawRoundedRect(QRectF(-202,-49,404,98),35,35)
    f=QFont('Helvetica Neue');f.setPixelSize(43);f.setWeight(QFont.Weight.DemiBold);p.setFont(f)
    mix=ease((t-4.12)/.24)
    for text,alpha in (('Subscribe',1-mix),('Subscribed',mix)):
        if alpha>0:
            p.save();p.setOpacity(alpha);p.setPen(QColor('#ffffff'))
            p.drawText(QRectF(-202,-49,404,98),Qt.AlignmentFlag.AlignCenter,text);p.restore()
    p.restore()

    p.save();p.translate(289,-33);p.rotate(bell_angle(t))
    p.setPen(QPen(QColor('#171717'),4.5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    bell=QPainterPath();bell.moveTo(-30,51);bell.lineTo(-22,37);bell.lineTo(-22,20)
    bell.cubicTo(-22,-8,22,-8,22,20);bell.lineTo(22,37);bell.lineTo(30,51);bell.closeSubpath();p.drawPath(bell)
    p.setBrush(QColor('#171717'));p.drawEllipse(QRectF(-6,58,12,7));p.drawLine(QPointF(0,-7),QPointF(0,-1));p.restore()
    dt=t-6.2
    if 0<dt<1.9:
        p.save();p.setOpacity(ease(dt/.3)*(1-ease((dt-.8)/1.1)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor('#171717'),2.5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(248,-46,82,90),-30*16,60*16)
        p.drawArc(QRectF(248,-46,82,90),150*16,60*16);p.restore()

    if .7<t<7.3:
        x,y=cursor_position(t)
        p.save();p.setOpacity(ease((t-.7)/.3)*(1-ease((t-6.8)/.5)))
        p.translate(x,y)
        click=min(pulse(t,2,.09),pulse(t,4,.09),pulse(t,6.2,.09));p.scale(click,click)
        p.setPen(QPen(QColor('#ffffff'),3.5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor('#101010'))
        pointer=QPainterPath();pointer.moveTo(0,0);pointer.lineTo(0,31);pointer.lineTo(9,24)
        pointer.lineTo(17,39);pointer.lineTo(25,34);pointer.lineTo(17,20);pointer.lineTo(31,19);pointer.closeSubpath();p.drawPath(pointer);p.restore()
    p.end()
    return image
