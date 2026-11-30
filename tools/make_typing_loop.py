"""Typing loop with 2-joint articulated fingers and physical keycap depression.

Uses the subpixel two-layer foreground hand/finger + depressing keyboard engine
(tools/cafe_float_motion.cpp) so each finger bends from knuckle (MCP) through
middle joint (PIP) to fingertip (T) and depresses its individual keycap without
stretching neighboring keys or moving the background room.
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import subprocess
import sys
import tempfile

from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPen

ROOT = Path(__file__).resolve().parents[1]
ORIG = ROOT / "data/media/creative-cafe-hq/original.png"
BLINK = ROOT / "data/media/creative-cafe-hq/blink-patch.png"
CPP = ROOT / "tools/cafe_float_motion.cpp"
OUTPUT = ROOT / "data/media/lofi-chica-escribiendo.webp"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
IMG2WEBP = "/opt/homebrew/bin/img2webp"

# 2-segment finger bones (K -> M -> T) in 1600x900 coordinates
FINGERS_1600 = (
    (588.0, 657.0, 579.0, 668.0, 575.0, 680.0, 4.1, 3.7, 3.4),
    (605.0, 655.0, 590.0, 672.0, 584.0, 695.0, 5.1, 4.6, 4.2),
    (631.0, 650.0, 608.0, 672.0, 598.0, 706.0, 5.7, 5.0, 4.5),
    (650.0, 672.0, 628.0, 692.0, 618.0, 720.0, 5.5, 4.8, 4.3),
    (674.0, 667.0, 643.0, 693.0, 630.0, 723.0, 5.8, 5.0, 4.5),
    (686.0, 682.0, 663.0, 701.0, 648.0, 728.0, 6.0, 5.1, 4.6),
)

KEYCAPS_1600 = (
    (577.0, 686.5, 5.5, 2.5),
    (586.0, 701.5, 6.8, 2.9),
    (598.5, 711.5, 7.5, 3.1),
    (616.5, 725.0, 7.8, 3.2),
    (631.0, 729.0, 7.8, 3.2),
    (649.0, 734.0, 8.2, 3.3),
)


def save_overlay(base_1600: QImage, path: Path) -> None:
    crop_rect = QRect(550, 635, 190, 115)
    crop = base_1600.copy(crop_rect).scaled(190 * 4, 115 * 4)
    p = QPainter(crop)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setFont(QFont("Helvetica", 11))
    colors = (
        QColor(255, 90, 90, 220),
        QColor(255, 175, 55, 220),
        QColor(250, 230, 70, 220),
        QColor(80, 220, 130, 220),
        QColor(80, 180, 255, 220),
        QColor(200, 120, 255, 220),
    )
    for i, (kx, ky, mx, my, tx, ty, rp, rm, rt) in enumerate(FINGERS_1600):
        K = QPointF((kx - crop_rect.left()) * 4, (ky - crop_rect.top()) * 4)
        M = QPointF((mx - crop_rect.left()) * 4, (my - crop_rect.top()) * 4)
        T = QPointF((tx - crop_rect.left()) * 4, (ty - crop_rect.top()) * 4)
        p.setPen(QPen(colors[i], 2.5))
        p.drawLine(K, M)
        p.drawLine(M, T)
        p.drawEllipse(K, rp * 4, rp * 4)
        p.drawEllipse(M, rm * 4, rm * 4)
        p.drawEllipse(T, rt * 4, rt * 4)
    for cx, cy, rx, ry in KEYCAPS_1600:
        C = QPointF((cx - crop_rect.left()) * 4, (cy - crop_rect.top()) * 4)
        p.setPen(QPen(QColor(120, 210, 255, 210), 2.0))
        p.drawEllipse(C, rx * 4, ry * 4)
    p.end()
    crop.save(str(path))


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication([])
    preview = "--preview" in sys.argv
    preview_dir = Path("/tmp/typing-frames")
    preview_dir.mkdir(exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="aether-typing-") as temp_str:
        temp = Path(temp_str)
        frames_dir = temp / "frames"
        frames_dir.mkdir()
        source = temp / "source.rgb"
        blink = temp / "blink.rgba"
        binary = temp / "cafe-motion"

        for src, pix, dest in ((ORIG, "rgb24", source), (BLINK, "rgba", blink)):
            subprocess.run(
                [FFMPEG, "-y", "-v", "error", "-i", str(src), "-vf", "scale=1600:900:flags=lanczos",
                 "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", pix, str(dest)],
                check=True,
            )

        subprocess.run(["/usr/bin/clang++", "-std=c++17", "-O3", str(CPP), "-o", str(binary)], check=True)
        producer = subprocess.Popen([str(binary), str(source), str(blink), "--expressive"], stdout=subprocess.PIPE)
        # Sample 24 fps (288 frames over 12s) at 960x540 with Lanczos scaling for crisp illustration lines
        encoder = subprocess.Popen(
            [FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pixel_format", "rgb24",
             "-video_size", "1600x900", "-framerate", "60", "-i", "-",
             "-vf", "fps=24,scale=960:540:flags=lanczos", "-c:v", "png", "-compression_level", "2",
             str(frames_dir / "%04d.png")],
            stdin=producer.stdout,
        )
        assert producer.stdout is not None
        producer.stdout.close()
        if encoder.wait() or producer.wait():
            raise RuntimeError("Failed to render typing frames")

        files = sorted(frames_dir.glob("*.png"))
        base_1600 = QImage(str(ORIG)).scaled(1600, 900, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        save_overlay(base_1600, preview_dir / "capsules.png")

        if preview:
            picks = [0, 5, 8, 11, 14, 21, 27]
            crops = []
            for idx in picks:
                fr = QImage(str(files[min(idx, len(files) - 1)]))
                crop = fr.copy(QRect(330, 380, 160, 80)).scaled(320, 160)
                crops.append((idx, crop))
            sheet = QImage(320, 160 * len(crops), QImage.Format.Format_RGB32)
            p = QPainter(sheet)
            p.setFont(QFont("Helvetica", 11))
            for i, (idx, crop) in enumerate(crops):
                p.drawImage(0, i * 160, crop)
                p.setPen(QColor(255, 255, 120))
                p.drawText(8, i * 160 + 18, f"frame {idx} (t={idx/24:.2f}s)")
            p.end()
            sheet.save(str(preview_dir / "tap-sheet.png"))
            print(preview_dir / "tap-sheet.png")
            return

        command = [IMG2WEBP, "-loop", "0", "-lossless", "-m", "2"]
        for index, frame_path in enumerate(files):
            command += ["-d", ("42", "41", "42")[index % 3], str(frame_path)]
        command += ["-o", str(OUTPUT)]
        subprocess.run(command, check=True)
    print(OUTPUT)


if __name__ == "__main__":
    main()
