import sys
import math
from pathlib import Path
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import (
    QPainter, QImage, QColor, QPen, QBrush, QLinearGradient, QRadialGradient,
    QPainterPath, QPolygonF
)
from PySide6.QtWidgets import QApplication

def create_squircle(rect: QRectF, radius: float) -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(rect, radius, radius)
    return p

def render_aether_icon(size: int = 1024) -> QImage:
    canvas = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(Qt.GlobalColor.transparent)
    
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    
    s = size / 1024.0
    
    # 1. Soft Realistic Multi-layered Ambient Shadow (NO white border anywhere)
    for i in range(16):
        spread = (16 - i) * 2.8 * s
        alpha = int(3 + i * 2.0)
        y_offset = (112 + spread * 0.45) * s
        s_rect = QRectF(108 * s - spread/2, y_offset, (808 + spread) * s, (808 + spread) * s)
        s_path = create_squircle(s_rect, (180 + spread * 0.22) * s)
        painter.fillPath(s_path, QColor(0, 0, 0, alpha))
        
    # Squircle frame
    sq_rect = QRectF(108 * s, 108 * s, 808 * s, 808 * s)
    sq_radius = 180 * s
    sq_path = create_squircle(sq_rect, sq_radius)
    
    # 2. Rich Deep Midnight/Cosmic Base Gradient
    bg_grad = QLinearGradient(QPointF(512 * s, 108 * s), QPointF(512 * s, 916 * s))
    bg_grad.setColorAt(0.0, QColor(24, 28, 44))    # Deep midnight indigo
    bg_grad.setColorAt(0.4, QColor(14, 17, 28))
    bg_grad.setColorAt(1.0, QColor(9, 11, 18))     # Cosmic obsidian
    painter.fillPath(sq_path, bg_grad)
    
    # Inner elements clipped strictly to squircle
    painter.save()
    painter.setClipPath(sq_path)
    
    # 3. Ambient Radiant Glow behind the central mark
    core_glow = QRadialGradient(QPointF(512 * s, 490 * s), 440 * s)
    core_glow.setColorAt(0.0, QColor(0, 245, 212, 55))   # Mint cyan bloom
    core_glow.setColorAt(0.35, QColor(59, 130, 246, 40)) # Electric blue
    core_glow.setColorAt(0.7, QColor(139, 92, 246, 25))  # Violet
    core_glow.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.fillPath(sq_path, core_glow)
    
    # 4. Subtle Studio Keyframe Grid
    grid_pen = QPen(QColor(255, 255, 255, 8), 1.2 * s)
    painter.setPen(grid_pen)
    for x in range(int(108 * s), int(916 * s), int(44 * s)):
        painter.drawLine(x, 108 * s, x, 916 * s)
    for y in range(int(108 * s), int(916 * s), int(44 * s)):
        painter.drawLine(108 * s, y, 916 * s, y)

    # 5. Background Orbit Ribbon
    orbit_path = QPainterPath()
    orbit_path.moveTo(210 * s, 680 * s)
    orbit_path.cubicTo(260 * s, 810 * s, 760 * s, 810 * s, 810 * s, 680 * s)
    orbit_path.cubicTo(840 * s, 590 * s, 780 * s, 440 * s, 680 * s, 430 * s)
    
    orbit_pen = QPen(QColor(139, 92, 246, 45), 28 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(orbit_pen)
    painter.drawPath(orbit_path)
    
    # 6. HERO "A" MOTION EMBLEM (Thick, fluid, luminous velocity curves)
    left_leg = QPainterPath()
    left_leg.moveTo(270 * s, 740 * s)
    left_leg.cubicTo(310 * s, 560 * s, 410 * s, 360 * s, 512 * s, 260 * s)
    
    right_leg = QPainterPath()
    right_leg.moveTo(512 * s, 260 * s)
    right_leg.cubicTo(614 * s, 360 * s, 714 * s, 560 * s, 754 * s, 740 * s)
    
    crossbar = QPainterPath()
    crossbar.moveTo(330 * s, 590 * s)
    crossbar.cubicTo(430 * s, 520 * s, 594 * s, 640 * s, 694 * s, 570 * s)

    # Soft glowing halos
    glow_left = QPen(QColor(0, 245, 212, 80), 54 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(glow_left)
    painter.drawPath(left_leg)
    
    glow_right = QPen(QColor(236, 72, 153, 80), 54 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(glow_right)
    painter.drawPath(right_leg)
    
    glow_cross = QPen(QColor(59, 130, 246, 85), 42 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(glow_cross)
    painter.drawPath(crossbar)
    
    # Main Strokes
    left_grad = QLinearGradient(QPointF(270 * s, 740 * s), QPointF(512 * s, 260 * s))
    left_grad.setColorAt(0.0, QColor(0, 245, 212))    # Mint
    left_grad.setColorAt(0.5, QColor(14, 165, 233))  # Azure
    left_grad.setColorAt(1.0, QColor(99, 102, 241))   # Indigo apex
    
    left_pen = QPen(QBrush(left_grad), 34 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(left_pen)
    painter.drawPath(left_leg)

    right_grad = QLinearGradient(QPointF(512 * s, 260 * s), QPointF(754 * s, 740 * s))
    right_grad.setColorAt(0.0, QColor(99, 102, 241))   # Indigo apex
    right_grad.setColorAt(0.4, QColor(168, 85, 247))   # Purple
    right_grad.setColorAt(0.8, QColor(244, 63, 94))    # Pink
    right_grad.setColorAt(1.0, QColor(251, 146, 60))   # Coral
    
    right_pen = QPen(QBrush(right_grad), 34 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(right_pen)
    painter.drawPath(right_leg)
    
    cross_grad = QLinearGradient(QPointF(330 * s, 590 * s), QPointF(694 * s, 570 * s))
    cross_grad.setColorAt(0.0, QColor(56, 189, 248))
    cross_grad.setColorAt(0.5, QColor(139, 92, 246))
    cross_grad.setColorAt(1.0, QColor(244, 63, 94))
    cross_pen = QPen(QBrush(cross_grad), 26 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(cross_pen)
    painter.drawPath(crossbar)
    
    # 7. Core White Filament Highlights
    core_pen = QPen(QColor(255, 255, 255, 230), 7 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(core_pen)
    painter.drawPath(left_leg)
    painter.drawPath(right_leg)
    painter.drawPath(crossbar)
    
    # 8. Dimensional Glowing Keyframe Diamonds
    def draw_glowing_diamond(cx, cy, dsize, col):
        rb = QRadialGradient(QPointF(cx, cy), dsize * 3.0)
        rb.setColorAt(0.0, QColor(col.red(), col.green(), col.blue(), 220))
        rb.setColorAt(0.4, QColor(col.red(), col.green(), col.blue(), 90))
        rb.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(rb)
        painter.drawEllipse(QPointF(cx, cy), dsize * 3.0, dsize * 3.0)
        
        poly = QPolygonF([
            QPointF(cx, cy - dsize),
            QPointF(cx + dsize * 0.92, cy),
            QPointF(cx, cy + dsize),
            QPointF(cx - dsize * 0.92, cy)
        ])
        
        d_grad = QLinearGradient(QPointF(cx, cy - dsize), QPointF(cx, cy + dsize))
        d_grad.setColorAt(0.0, QColor(255, 255, 255))
        d_grad.setColorAt(0.5, col)
        d_grad.setColorAt(1.0, QColor(15, 23, 42))
        
        painter.setBrush(d_grad)
        painter.setPen(QPen(QColor(255, 255, 255, 240), 2.5 * s))
        painter.drawPolygon(poly)
        
        painter.setBrush(QColor(255, 255, 255))
        painter.drawEllipse(QPointF(cx, cy), dsize * 0.32, dsize * 0.32)

    draw_glowing_diamond(512 * s, 570 * s, 32 * s, QColor(0, 245, 212))
    draw_glowing_diamond(512 * s, 260 * s, 22 * s, QColor(255, 255, 255))
    
    # 9. Ambient Sparkle Particles
    particles = [
        (380 * s, 420 * s, 4 * s, QColor(0, 245, 212, 220)),
        (650 * s, 440 * s, 4.5 * s, QColor(244, 63, 94, 220)),
        (430 * s, 680 * s, 3.5 * s, QColor(56, 189, 248, 200)),
        (590 * s, 690 * s, 3.5 * s, QColor(168, 85, 247, 200)),
        (320 * s, 330 * s, 3 * s, QColor(255, 255, 255, 180)),
        (700 * s, 330 * s, 3 * s, QColor(255, 255, 255, 180)),
    ]
    for px, py, pr, pcol in particles:
        painter.setPen(Qt.PenStyle.NoPen)
        pg = QRadialGradient(QPointF(px, py), pr * 3)
        pg.setColorAt(0.0, pcol)
        pg.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(pg)
        painter.drawEllipse(QPointF(px, py), pr * 3, pr * 3)
        painter.setBrush(QColor(255, 255, 255))
        painter.drawEllipse(QPointF(px, py), pr * 0.8, pr * 0.8)

    painter.restore() # End clip
    
    # NO WHITE BORDER! Absolutely no white outer rim.
    # Just a very subtle dark perimeter stroke to separate cleanly from light wallpapers.
    dark_rim = QPen(QColor(0, 0, 0, 75), 1.5 * s)
    painter.setPen(dark_rim)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(sq_path)
    
    painter.end()
    return canvas

def export_icns():
    app = QApplication.instance() or QApplication(sys.argv)
    iconset = Path("Aether.iconset")
    iconset.mkdir(exist_ok=True)
    
    sizes = [
        (16, "icon_16x16.png"),
        (32, "icon_16x16@2x.png"),
        (32, "icon_32x32.png"),
        (64, "icon_32x32@2x.png"),
        (128, "icon_128x128.png"),
        (256, "icon_128x128@2x.png"),
        (256, "icon_256x256.png"),
        (512, "icon_256x256@2x.png"),
        (512, "icon_512x512.png"),
        (1024, "icon_512x512@2x.png"),
    ]
    
    img_1024 = render_aether_icon(1024)
    img_1024.save("build/cool_icon_preview.png")
    
    for px, name in sizes:
        scaled = img_1024.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        scaled.save(str(iconset / name))
        
    import subprocess
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", "Aether.icns"], check=True)
    print("Aether.icns successfully generated (without white border)!")

if __name__ == "__main__":
    export_icns()
