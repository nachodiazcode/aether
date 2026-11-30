"""Cozy, modern subscribe notification animation in the lower-right corner with transparent background."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import math
from pathlib import Path
import subprocess

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QRectF, QPointF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QColor, QPen, QFont, QLinearGradient, QRadialGradient, QBrush

root = Path(__file__).resolve().parents[1]
folder = root / 'data/media/subscribe-cozy'
frames = folder / 'frames'
frames.mkdir(parents=True, exist_ok=True)
app = QApplication([])
W, H = 1600, 900
fps = 24


def smooth(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def spring(u):
    u = max(0.0, min(1.0, u))
    return 1.0 - math.exp(-6 * u) * math.cos(u * 7)


def draw_bell(p, t):
    p.save()
    p.translate(210, 0)
    # Bell ringing animation around t = 4.8s
    angle = 14 * math.sin((t - 4.8) * 26) * math.exp(-(t - 4.8) * 3.0) if 4.8 < t < 6.8 else 0
    p.rotate(angle)

    rang = t >= 4.9
    p.setPen(QPen(QColor('#f59e0b') if rang else QColor('#a88467'), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor('#fbbf24') if rang else QColor('#fff8e7'))

    path = QPainterPath()
    path.moveTo(-14, 10)
    path.lineTo(-10, 3)
    path.lineTo(-10, -5)
    path.cubicTo(-10, -20, 10, -20, 10, -5)
    path.lineTo(10, 3)
    path.lineTo(14, 10)
    path.closeSubpath()
    p.drawPath(path)
    p.drawArc(QRectF(-4, 10, 8, 7), 180 * 16, 180 * 16)
    p.drawLine(QPointF(0, -19), QPointF(0, -16))

    # Vibration rings when ringing
    if 4.85 < t < 6.2:
        u = (t - 4.85) / 1.35
        p.setOpacity(p.opacity() * max(0.0, 1.0 - u))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor('#f59e0b'), 2.0))
        p.drawArc(QRectF(-26, -26, 52, 52), -30 * 16, 60 * 16)
        p.drawArc(QRectF(-26, -26, 52, 52), 150 * 16, 60 * 16)
    p.restore()


def draw_coffee_avatar(p):
    # Coffee cup logo in circular badge
    p.save()
    p.translate(-205, 0)

    # Circle background
    grad = QLinearGradient(-26, -26, 26, 26)
    grad.setColorAt(0.0, QColor('#d97706'))
    grad.setColorAt(1.0, QColor('#78350f'))
    p.setPen(QPen(QColor('#fcd34d'), 1.8))
    p.setBrush(QBrush(grad))
    p.drawEllipse(QPointF(0, 0), 28, 28)

    # Cup body
    p.setPen(QPen(QColor('#fffbeb'), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(QColor('#fffbeb'))
    cup = QPainterPath()
    cup.moveTo(-11, -4)
    cup.lineTo(11, -4)
    cup.lineTo(9, 10)
    cup.cubicTo(6, 15, -6, 15, -9, 10)
    cup.closeSubpath()
    p.drawPath(cup)

    # Cup handle
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawArc(QRectF(7, -2, 9, 10), -70 * 16, 160 * 16)

    # Steam waves
    p.drawLine(QPointF(-4, -9), QPointF(-3, -15))
    p.drawLine(QPointF(3, -9), QPointF(4, -15))
    p.restore()


print("Rendering 240 frames of improved subscribe banner in lower-right corner...")
for i in range(240):
    t = i / fps
    image = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)

    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

    # Transitions
    enter = spring(t / 0.8)
    leave = smooth((t - 9.1) / 0.8)
    opacity = min(1.0, enter) * (1.0 - leave)

    if opacity <= 0.001:
        p.end()
        image.save(str(frames / f'{i:04d}.png'))
        continue

    p.setOpacity(opacity)

    # Lower-right position: Center of banner is (1220, 755)
    base_x = 1220
    base_y = 755 + 50 * (1.0 - enter) + 30 * leave
    p.translate(base_x, base_y)

    # 1. Soft multi-layer Drop Shadow
    p.setPen(Qt.PenStyle.NoPen)
    for r in range(8, 0, -1):
        p.setBrush(QColor(15, 10, 6, int(6 + (8 - r) * 3)))
        p.drawRoundedRect(QRectF(-260 - r, -46 - r + 5, 520 + 2 * r, 92 + 2 * r), 28 + r, 28 + r)

    # 2. Main Frosted Card Body
    card_grad = QLinearGradient(0, -46, 0, 46)
    card_grad.setColorAt(0.0, QColor(36, 25, 20, 240))
    card_grad.setColorAt(1.0, QColor(20, 14, 11, 248))
    p.setBrush(card_grad)
    p.setPen(QPen(QColor(245, 158, 11, 110), 1.6))
    p.drawRoundedRect(QRectF(-260, -46, 520, 92), 26, 26)

    # 3. Avatar
    draw_coffee_avatar(p)

    # 4. Channel Titles
    f_title = QFont('Helvetica Neue', 16, QFont.Weight.Bold)
    p.setFont(f_title)
    p.setPen(QColor('#fff7ed'))
    p.drawText(QRectF(-165, -34, 180, 26), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Creative Café")

    f_sub = QFont('Helvetica Neue', 11, QFont.Weight.Medium)
    p.setFont(f_sub)
    p.setPen(QColor('#fdba74'))
    p.drawText(QRectF(-165, -8, 180, 22), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Lofi Chill & Focus")

    # 5. Subscribe Button
    subscribed = t >= 3.25
    btn_w = 152
    btn_h = 44
    btn_x = 22
    btn_y = -22

    # Button click squash & stretch
    btn_scale = 1.0
    if 3.15 < t < 3.45:
        btn_scale = 1.0 - 0.08 * math.sin((t - 3.15) / 0.3 * math.pi)

    p.save()
    p.translate(btn_x + btn_w / 2, btn_y + btn_h / 2)
    p.scale(btn_scale, btn_scale)

    if not subscribed:
        # Pre-click: warm red/terracotta
        b_grad = QLinearGradient(0, -btn_h / 2, 0, btn_h / 2)
        b_grad.setColorAt(0.0, QColor('#e11d48'))
        b_grad.setColorAt(1.0, QColor('#be123c'))
        p.setBrush(b_grad)
        p.setPen(QPen(QColor('#fda4af'), 1.2))
        p.drawRoundedRect(QRectF(-btn_w / 2, -btn_h / 2, btn_w, btn_h), 18, 18)

        p.setPen(QColor('#ffffff'))
        f_btn = QFont('Helvetica Neue', 13, QFont.Weight.Bold)
        p.setFont(f_btn)
        p.drawText(QRectF(-btn_w / 2, -btn_h / 2, btn_w, btn_h), Qt.AlignmentFlag.AlignCenter, "Subscribe")
    else:
        # Post-click: sleek forest green
        b_grad = QLinearGradient(0, -btn_h / 2, 0, btn_h / 2)
        b_grad.setColorAt(0.0, QColor('#166534'))
        b_grad.setColorAt(1.0, QColor('#14532d'))
        p.setBrush(b_grad)
        p.setPen(QPen(QColor('#86efac'), 1.2))
        p.drawRoundedRect(QRectF(-btn_w / 2, -btn_h / 2, btn_w, btn_h), 18, 18)

        # Checkmark
        p.setPen(QPen(QColor('#86efac'), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(-48, 1), QPointF(-42, 7))
        p.drawLine(QPointF(-42, 7), QPointF(-32, -6))

        p.setPen(QColor('#dcfce7'))
        f_btn = QFont('Helvetica Neue', 12.5, QFont.Weight.Bold)
        p.setFont(f_btn)
        p.drawText(QRectF(-24, -btn_h / 2, btn_w - 38, btn_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Subscribed")

    p.restore()

    # 6. Click Sparkle Particles (t = 3.25 to 3.7)
    if 3.25 < t < 3.75:
        u_p = (t - 3.25) / 0.5
        p.save()
        p.translate(btn_x + btn_w / 2, 0)
        p.setOpacity(opacity * (1.0 - u_p))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#fbbf24'))
        for ang_i in range(8):
            a_rad = ang_i * math.pi / 4.0
            dist = 28 + 42 * u_p
            px = dist * math.cos(a_rad)
            py = dist * math.sin(a_rad)
            p.drawEllipse(QPointF(px, py), 2.5 * (1.0 - u_p), 2.5 * (1.0 - u_p))
        p.restore()

    # 7. Notification Bell
    draw_bell(p, t)

    # 8. Natural Mouse Cursor
    # Cursor moves from bottom-right (t=1.4 to 3.2) -> clicks Subscribe -> moves to Bell (t=3.8 to 4.8) -> clicks Bell -> glides out
    if 1.4 < t < 6.5:
        if t < 3.5:
            u_c = smooth((t - 1.4) / 1.5)
            cx = (btn_x + 95) + 80 * (1.0 - u_c)
            cy = 8 + 80 * (1.0 - u_c)
        elif t < 4.8:
            u_c = smooth((t - 3.5) / 1.1)
            cx = (btn_x + 95) + (210 - (btn_x + 95)) * u_c
            cy = 8 + (8 - 8) * u_c
        else:
            u_c = smooth((t - 5.2) / 1.1) if t > 5.2 else 0
            cx = 210 + 60 * u_c
            cy = 8 + 70 * u_c

        # Draw Cursor Pointer
        p.save()
        p.translate(cx, cy)
        p.setBrush(QColor('#ffffff'))
        p.setPen(QPen(QColor('#1e1b18'), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))

        cpath = QPainterPath()
        cpath.moveTo(0, 0)
        cpath.lineTo(0, 24)
        cpath.lineTo(6.5, 18)
        cpath.lineTo(12.5, 29)
        cpath.lineTo(17.5, 26)
        cpath.lineTo(12, 15)
        cpath.lineTo(21, 14)
        cpath.closeSubpath()
        p.drawPath(cpath)
        p.restore()

    p.end()
    image.save(str(frames / f'{i:04d}.png'))

print('All 240 frames generated successfully. Compiling WebP and transparent MOV...')
command = ['/opt/homebrew/bin/img2webp', '-loop', '0', '-lossless', '-m', '2']
for i, file in enumerate(sorted(frames.glob('*.png'))):
    command += ['-d', str((42, 41, 42)[i % 3]), str(file)]
command += ['-o', str(folder / 'subscribe-cozy-10s.webp')]
subprocess.run(command, check=True)

# Transparent ProRes 4444 video
subprocess.run([
    '/opt/homebrew/bin/ffmpeg', '-y',
    '-framerate', '24',
    '-i', str(frames / '%04d.png'),
    '-c:v', 'prores_ks', '-profile:v', '4',
    '-pix_fmt', 'yuva444p10le', '-an',
    str(root / 'data/exports/subscribe-cozy-transparent-10s.mov'),
    '-loglevel', 'error'
], check=True)

print('WebP and transparent MOV ready!')
