"""A cohesive, antialiased subscribe animation with one shared transform."""
import math
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen

def smooth(value):
    u=max(0,min(1,value))
    return u*u*(3-2*u)

def draw_subscribe(t):
    image=QImage(800,240,QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    p=QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    enter=smooth(t/.8)
    tap=math.sin(math.pi*max(0,min(1,(t-3)/.32)))**2
    scale=(.96+.04*enter)*(1-.035*tap)
    p.translate(400,120+12*(1-enter))
    p.scale(scale,scale)
    p.setPen(Qt.PenStyle.NoPen)
    for radius in range(12,0,-2):
        p.setBrush(QColor(0,0,0,5))
        p.drawRoundedRect(QRectF(-350-radius,-64-radius+8,700+radius*2,128+radius*2),24+radius,24+radius)
    p.setBrush(QColor('#ff0000' if t<3.2 else '#e60000'))
    p.drawRoundedRect(QRectF(-350,-64,700,128),24,24)
    p.setPen(QPen(QColor(255,255,255,65),1))
    p.drawLine(QPointF(211,-32),QPointF(211,32))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor('#ffffff'))
    if t<3.2:
        p.drawRoundedRect(QRectF(-310,-20,58,40),10,10)
        p.setBrush(QColor('#ff0000'))
        play=QPainterPath();play.moveTo(-287,-10);play.lineTo(-287,10);play.lineTo(-270,0);play.closeSubpath();p.drawPath(play)
    else:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor('#ffffff'),5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
        check=QPainterPath();check.moveTo(-304,0);check.lineTo(-289,14);check.lineTo(-260,-17);p.drawPath(check)
    p.setPen(QColor('#ffffff'))
    font=QFont('Helvetica Neue');font.setPixelSize(43);font.setWeight(QFont.Weight.DemiBold)
    p.setFont(font)
    p.drawText(QRectF(-236,-50,424,100),Qt.AlignmentFlag.AlignCenter,'SUBSCRIBE' if t<3.2 else 'SUBSCRIBED')
    # Rotate around the top of the bell, so it swings like a hanging bell.
    p.save();p.translate(275,-28)
    dt=t-4.8
    angle=17*math.sin(dt*24)*math.exp(-dt*2.5) if 0<dt<2 else 0
    p.rotate(angle)
    p.setPen(QPen(QColor('#ffffff'),2.5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor('#ffffff'))
    bell=QPainterPath();bell.moveTo(-23,46);bell.lineTo(-17,35);bell.lineTo(-17,20)
    bell.cubicTo(-17,-3,17,-3,17,20);bell.lineTo(17,35);bell.lineTo(23,46);bell.closeSubpath()
    p.drawPath(bell);p.drawEllipse(QRectF(-5,51,10,7));p.drawLine(QPointF(0,0),QPointF(0,5))
    p.restore()
    if 0<dt<1.5:
        p.save();p.setOpacity(1-smooth(dt/1.5));p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor('#ffffff'),2.5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(239,-40,72,80),-30*16,60*16);p.drawArc(QRectF(239,-40,72,80),150*16,60*16);p.restore()
    # Ease the pointer in, pause over the button, then click the bell.
    if 1.5<t<5.45:
        arrival=smooth((t-1.5)/1)
        travel=smooth((t-3.65)/.85)
        cx=80+195*travel
        cy=24+70*(1-arrival)-18*travel
        p.save();p.setOpacity(smooth((t-1.5)/.25)*(1-smooth((t-5.1)/.35)))
        p.translate(cx,cy)
        p.setPen(QPen(QColor('#292d36'),2,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor('#ffffff'))
        hand=QPainterPath();hand.moveTo(0,0);hand.lineTo(0,29);hand.lineTo(8,22);hand.lineTo(15,36)
        hand.lineTo(22,32);hand.lineTo(15,18);hand.lineTo(28,18);hand.closeSubpath();p.drawPath(hand)
        p.restore()
    for click,cx,cy in ((3.02,80,24),(4.8,275,6)):
        u=(t-click)/.4
        if 0<u<1:
            p.save();p.setOpacity((1-u)*.65);p.setPen(QPen(QColor('#ffffff'),2));p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx,cy),8+20*u,8+20*u);p.restore()
    p.end()
    return image
