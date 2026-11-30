import sys
import subprocess
from pathlib import Path
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QPainter, QImage, QColor, QPen
from PySide6.QtWidgets import QApplication

def create_icon_image(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    
    # Scale coordinates based on size
    scale = size / 128.0
    
    # Background rounded rect (macOS squircle-like)
    painter.setBrush(QColor("#14161a"))
    r = 28 * scale
    painter.drawRoundedRect(QRectF(4 * scale, 4 * scale, 120 * scale, 120 * scale), r, r)
    
    # Center circle
    painter.setBrush(QColor("#4c8dff"))
    painter.drawEllipse(QRectF(40 * scale, 40 * scale, 48 * scale, 48 * scale))
    
    # Outer ring
    painter.setBrush(Qt.BrushStyle.NoBrush)
    pen = QPen(QColor("#3ddec0"), 6 * scale)
    painter.setPen(pen)
    painter.drawEllipse(QRectF(26 * scale, 26 * scale, 76 * scale, 76 * scale))
    
    painter.end()
    return img

def main():
    app = QApplication.instance() or QApplication(sys.argv)
    iconset_dir = Path("Aether.iconset")
    iconset_dir.mkdir(exist_ok=True)
    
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
    
    for size, name in sizes:
        img = create_icon_image(size)
        img.save(str(iconset_dir / name))
        
    subprocess.run(["iconutil", "-c", "icns", str(iconset_dir), "-o", "Aether.icns"], check=True)
    print("Aether.icns created successfully")

if __name__ == "__main__":
    main()
