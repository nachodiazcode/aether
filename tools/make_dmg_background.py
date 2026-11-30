#!/usr/bin/env python3
import os
import subprocess
import sys
from pathlib import Path

# Ensure offscreen Qt platform if running headless
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import (
    QPainter, QImage, QColor, QPen, QBrush, QLinearGradient, QRadialGradient,
    QFont, QPainterPath, QPolygonF
)
from PySide6.QtWidgets import QApplication

def render_dmg_background(width=660, height=440, scale=2) -> QImage:
    w = width * scale
    h = height * scale
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor("#0d111a"))
    
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    
    s = scale
    
    # 1. Background Studio Gradient (Deep navy/slate studio space)
    bg_grad = QLinearGradient(0, 0, w, h)
    bg_grad.setColorAt(0.0, QColor(20, 26, 40))
    bg_grad.setColorAt(0.5, QColor(14, 18, 28))
    bg_grad.setColorAt(1.0, QColor(10, 13, 20))
    painter.fillRect(0, 0, w, h, bg_grad)
    
    # Subtle ambient studio grid
    grid_pen = QPen(QColor(255, 255, 255, 6), 1 * s)
    painter.setPen(grid_pen)
    for x in range(0, w, 32 * s):
        painter.drawLine(x, 0, x, h)
    for y in range(0, h, 32 * s):
        painter.drawLine(0, y, w, y)
        
    # Ambient Light Blooms behind cards
    b_left = QRadialGradient(QPointF(180 * s, 195 * s), 240 * s)
    b_left.setColorAt(0.0, QColor(0, 245, 212, 32))
    b_left.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.fillRect(0, 0, w, h, b_left)
    
    b_right = QRadialGradient(QPointF(480 * s, 195 * s), 240 * s)
    b_right.setColorAt(0.0, QColor(168, 85, 247, 32))
    b_right.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.fillRect(0, 0, w, h, b_right)

    # 2. Top Header - Pill & Typography
    # Pill badge "• MACOS INSTALLER"
    badge_w = 152 * s
    badge_h = 24 * s
    badge_x = (w - badge_w) / 2
    badge_y = 26 * s
    
    bp = QPainterPath()
    bp.addRoundedRect(QRectF(badge_x, badge_y, badge_w, badge_h), 12 * s, 12 * s)
    painter.fillPath(bp, QColor(255, 255, 255, 14))
    painter.setPen(QPen(QColor(255, 255, 255, 30), 1 * s))
    painter.drawPath(bp)
    
    # Orange dot in pill
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#f97316"))
    painter.drawEllipse(QPointF(badge_x + 16 * s, badge_y + 12 * s), 3.5 * s, 3.5 * s)
    
    f_pill = QFont("Helvetica Neue", 9.5 * s, QFont.Weight.Bold)
    painter.setFont(f_pill)
    painter.setPen(QColor("#f97316"))
    painter.drawText(QRectF(badge_x + 22 * s, badge_y, badge_w - 22 * s, badge_h),
                     Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "MACOS INSTALLER")

    # Title: AETHER
    f_title = QFont("Helvetica Neue", 25 * s, QFont.Weight.Bold)
    painter.setFont(f_title)
    t_y = 56 * s
    painter.setPen(QColor("#ffffff"))
    painter.drawText(QRectF(0, t_y, w, 34 * s), Qt.AlignmentFlag.AlignCenter, "A E T H E R")
    
    # Subtitle
    f_sub = QFont("Helvetica Neue", 11.5 * s, QFont.Weight.Normal)
    painter.setFont(f_sub)
    painter.setPen(QColor("#94a3b8"))
    painter.drawText(QRectF(0, 93 * s, w, 20 * s), Qt.AlignmentFlag.AlignCenter,
                     "Estudio de Motion Graphics · Composiciones de Video & Animación")

    # 3. HIGH-CONTRAST FROSTED DROP CARDS
    # Perfect centering around Finder icon positions:
    # Icon 1 center: (180, 195) -> c1_x = 180 - 158/2 = 101
    # Icon 2 center: (480, 195) -> c2_x = 480 - 158/2 = 401
    # Icon size: 96, label height ~20 -> vertical span: y=147 to y=265
    # Card vertical span: y=124 to y=292 (height: 168) -> perfectly balanced margins (~23-27pt)
    card_w = 158 * s
    card_h = 168 * s
    c1_x = 101 * s
    c2_x = 401 * s
    card_y = 124 * s
    radius = 22 * s

    def draw_contrast_card(cx, cy, cw, ch, accent_col):
        # Multi-layer ambient drop shadow
        for i in range(10):
            shadow_rect = QRectF(cx, cy + (2 + i * 1.5) * s, cw, ch)
            s_path = QPainterPath()
            s_path.addRoundedRect(shadow_rect, radius, radius)
            painter.fillPath(s_path, QColor(0, 0, 0, int(18 + (10 - i) * 6)))

        card_rect = QRectF(cx, cy, cw, ch)
        card_path = QPainterPath()
        card_path.addRoundedRect(card_rect, radius, radius)

        # High-contrast bright frosted surface:
        # Crisp off-white / light silver gradient with 90-95% opacity
        card_grad = QLinearGradient(cx, cy, cx, cy + ch)
        card_grad.setColorAt(0.0, QColor(248, 250, 252, 238))   # Crisp light silver-white
        card_grad.setColorAt(0.7, QColor(238, 242, 248, 242))
        card_grad.setColorAt(1.0, QColor(226, 232, 240, 246))
        painter.fillPath(card_path, card_grad)

        # Glowing accent border
        border_grad = QLinearGradient(cx, cy, cx + cw, cy + ch)
        border_grad.setColorAt(0.0, accent_col)
        border_grad.setColorAt(1.0, QColor(accent_col.red(), accent_col.green(), accent_col.blue(), 100))
        painter.setPen(QPen(QBrush(border_grad), 2.2 * s))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(card_path)

        # Subtle inner dashed target guide
        dash_rect = QRectF(cx + 8 * s, cy + 8 * s, cw - 16 * s, ch - 16 * s)
        dash_path = QPainterPath()
        dash_path.addRoundedRect(dash_rect, radius - 6 * s, radius - 6 * s)
        dash_pen = QPen(QColor(accent_col.red(), accent_col.green(), accent_col.blue(), 75), 1.2 * s, Qt.PenStyle.DashLine)
        dash_pen.setDashPattern([6 * s, 4 * s])
        painter.setPen(dash_pen)
        painter.drawPath(dash_path)

    draw_contrast_card(c1_x, card_y, card_w, card_h, QColor("#06b6d4"))   # Cyan accent
    draw_contrast_card(c2_x, card_y, card_w, card_h, QColor("#a855f7"))   # Purple accent

    # 4. Central Motion Path & Arrow (Connecting Cards)
    # Starts cleanly outside card 1 (right edge 259) to before card 2 (left edge 401)
    p1 = QPointF(263 * s, 195 * s)
    p2 = QPointF(395 * s, 195 * s)

    # Glowing orange-to-purple directional motion curve
    motion_curve = QPainterPath()
    motion_curve.moveTo(p1)
    motion_curve.cubicTo(
        QPointF(298 * s, 162 * s),
        QPointF(360 * s, 226 * s),
        p2
    )

    # Glow
    glow_pen = QPen(QColor(249, 115, 22, 55), 14 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(glow_pen)
    painter.drawPath(motion_curve)

    # Main stroke
    curve_grad = QLinearGradient(p1, p2)
    curve_grad.setColorAt(0.0, QColor("#06b6d4"))
    curve_grad.setColorAt(0.5, QColor("#f97316"))
    curve_grad.setColorAt(1.0, QColor("#a855f7"))
    curve_pen = QPen(QBrush(curve_grad), 4.5 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(curve_pen)
    painter.drawPath(motion_curve)

    # Arrow head at p2
    arrow = QPolygonF([
        QPointF(p2.x() + 9 * s, p2.y()),
        QPointF(p2.x() - 7 * s, p2.y() - 7.5 * s),
        QPointF(p2.x() - 7 * s, p2.y() + 7.5 * s),
    ])
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#a855f7"))
    painter.drawPolygon(arrow)

    # 5. Pill Badge: "ARRASTRA PARA INSTALAR"
    # Sized at 134pt to fit strictly in the 142pt gap between cards (x: 263 to 397)
    badge_w2 = 134 * s
    badge_h2 = 24 * s
    badge_x2 = (w - badge_w2) / 2
    badge_y2 = 248 * s

    b2_path = QPainterPath()
    b2_path.addRoundedRect(QRectF(badge_x2, badge_y2, badge_w2, badge_h2), 12 * s, 12 * s)
    painter.fillPath(b2_path, QColor(15, 23, 42, 230))
    painter.setPen(QPen(QColor(255, 255, 255, 35), 1.1 * s))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(b2_path)

    painter.setPen(QColor("#e2e8f0"))
    f_badge2 = QFont("Helvetica Neue", 8.5 * s, QFont.Weight.Bold)
    painter.setFont(f_badge2)
    painter.drawText(QRectF(badge_x2, badge_y2, badge_w2, badge_h2),
                     Qt.AlignmentFlag.AlignCenter, "ARRASTRA PARA INSTALAR")

    # 6. Stylized Labels Under Each Card
    # Left: "AETHER" in Cyan
    f_label = QFont("Helvetica Neue", 11 * s, QFont.Weight.Bold)
    painter.setFont(f_label)
    painter.setPen(QColor("#06b6d4"))
    painter.drawText(QRectF(c1_x, card_y + card_h + 10 * s, card_w, 20 * s),
                     Qt.AlignmentFlag.AlignCenter, "AETHER")

    # Right: "APLICACIONES" in Violet
    painter.setPen(QColor("#a855f7"))
    painter.drawText(QRectF(c2_x, card_y + card_h + 10 * s, card_w, 20 * s),
                     Qt.AlignmentFlag.AlignCenter, "APLICACIONES")

    # 7. Bottom Specs
    f_foot = QFont("Helvetica Neue", 10 * s, QFont.Weight.Normal)
    painter.setFont(f_foot)
    painter.setPen(QColor("#64748b"))
    painter.drawText(QRectF(0, 385 * s, w, 20 * s), Qt.AlignmentFlag.AlignCenter,
                     "Aether Studio 1.0.0 · macOS Universal (Apple Silicon & Intel)")

    painter.end()
    return img

def generate_background_assets():
    app = QApplication.instance() or QApplication(sys.argv)
    root = Path(__file__).resolve().parent.parent
    out_dir = root / "build" / "dmg_assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    
    print("Renderizando fondos 1x y 2x (Retina)...")
    img_1x = render_dmg_background(660, 440, scale=1)
    img_2x = render_dmg_background(660, 440, scale=2)
    
    p_1x = out_dir / "bg_1x.png"
    p_2x = out_dir / "bg_2x.png"
    p_tiff = out_dir / "background.tiff"
    p_png = out_dir / "background.png"
    
    img_1x.save(str(p_1x))
    img_2x.save(str(p_2x))
    
    # Configure exact DPI metadata using sips
    print("Ajustando metadatos DPI...")
    subprocess.run(["sips", "-s", "dpiWidth", "72", "-s", "dpiHeight", "72", str(p_1x)], check=True, capture_output=True)
    subprocess.run(["sips", "-s", "dpiWidth", "144", "-s", "dpiHeight", "144", str(p_2x)], check=True, capture_output=True)
    
    # Create multi-resolution TIFF via tiffutil
    print("Generando TIFF multi-resolución para Finder...")
    subprocess.run(["tiffutil", "-cathidpicheck", str(p_1x), str(p_2x), "-out", str(p_tiff)], check=True, capture_output=True)
    
    # Also save 2x image as background.png as fallback
    subprocess.run(["cp", str(p_2x), str(p_png)], check=True)
    
    print(f"Fondos generados con éxito en: {out_dir}")
    print(f"  - {p_tiff.name} ({p_tiff.stat().st_size // 1024} KB)")
    print(f"  - {p_png.name} ({p_png.stat().st_size // 1024} KB)")

if __name__ == "__main__":
    generate_background_assets()
