"""Comprueba el director, el dibujo y un MP4 corto. No abre ventana."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QImage, QKeyEvent, QPainter
from PySide6.QtWidgets import QApplication

from .ai import respond
from .director import demo, direct, edit_project
from .easing import ease_unit, sample
from .paint import render_image, tight_bytes


def main() -> None:
    app = QApplication([])
    _check_long_project()
    _check_math()
    _check_director()
    _check_window()
    image = _check_render()
    _check_video(image)
    print("selftest ok")
    del app


def _check_long_project() -> None:
    from .model import blank_project, dumps, loads
    project = blank_project()
    project["duration"] = 360
    for layer in project["layers"]:
        layer["out"] = 360
    restored = loads(dumps(project))
    assert restored["duration"] == 360
    assert all(layer["out"] == 360 for layer in restored["layers"])


def _check_math() -> None:
    if abs(ease_unit(0.5, "linear") - 0.5) > 1e-6:
        raise SystemExit("la curva lineal falló")
    if ease_unit(0.5, "easeOut") <= 0.5:
        raise SystemExit("easeOut debería ir por delante de la lineal")
    curve = {"keys": [{"t": 0, "v": 0, "ease": "linear"}, {"t": 2, "v": 100, "ease": "linear"}]}
    if abs(sample(curve, 1) - 50) > 0.01:
        raise SystemExit("la muestra a mitad de curva falló")
    if sample(25, 1) != 25:
        raise SystemExit("un valor quieto debería devolverse tal cual")


def _check_director() -> None:
    title = direct("intro cinematográfica para escritorio que diga NACHVINYL, texto dorado, 6 segundos")
    if (title["width"], title["height"]) != (1920, 1080):
        raise SystemExit(f"el formato de escritorio salió {title['width']}×{title['height']}")
    if abs(title["duration"] - 6) > 0.01:
        raise SystemExit("la duración no es 6 segundos")
    text = _first_text(title)
    if text != "NACHVINYL":
        raise SystemExit(f"el título salió {text!r}")
    if title["background"] != "#07080c":
        raise SystemExit("el dorado no cambió la paleta")

    lower = direct("lower third con el nombre Ignacio Díaz y el cargo Diseñador")
    contents = [layer["text"]["content"] for layer in lower["layers"] if layer["type"] == "text"]
    if "Ignacio Díaz" not in contents or "Diseñador" not in contents:
        raise SystemExit(f"el lower third salió {contents}")

    story = direct("historia vertical que diga HOY")
    if story["height"] <= story["width"]:
        raise SystemExit("la historia no es vertical")

    edited, note = edit_project("haz el título más grande", title, title["layers"][0]["id"])
    old = _text_layer(title)["text"]["size"]
    new = _text_layer(edited)["text"]["size"]
    if new <= old:
        raise SystemExit(f"editar no agrandó el texto ({old} -> {new}, {note})")
    renamed, note = edit_project('que diga HOLA', edited, None)
    if _first_text(renamed) != "HOLA":
        raise SystemExit(f"no cambió el texto: {_first_text(renamed)!r} {note}")

    project, message = respond("barras de audio con el título EN VIVO", "generate", demo(), None)
    if not any(layer["type"] == "shape" for layer in project["layers"]):
        raise SystemExit(f"las barras no crearon formas: {message}")
    print("director ok:", message)


def _check_window() -> None:
    from .ui.main_window import MainWindow

    window = MainWindow()
    window.resize(1280, 800)
    window.show()
    QApplication.instance().processEvents()
    if not window.project["layers"]:
        raise SystemExit("la ventana abrió sin capas")
    if window.inspector_tabs.count() != 3:
        raise SystemExit("faltan las pestañas de propiedades e IA")
    window.layer_search.setText("__sin_coincidencias__")
    window.reload_layers()
    if not all(row.isHidden() for row in window._rows.values()):
        raise SystemExit("la búsqueda no se conservó al reconstruir las capas")
    window.layer_search.clear()
    if any(row.isHidden() for row in window._rows.values()):
        raise SystemExit("limpiar la búsqueda no recuperó las capas")
    window.set_selected(window.project["layers"][-1]["id"])
    window.set_time(1.0)
    if not window.loop_btn.isChecked() or not window._chips:
        raise SystemExit("el transporte o los atajos de edición no se armaron")
    window.toggle_fullscreen_preview()
    QApplication.instance().processEvents()
    if window._fullscreen_host is None or not window.preview.presentation_mode:
        raise SystemExit("la vista a pantalla completa no se abrió")
    window.exit_fullscreen_preview()
    QApplication.instance().processEvents()
    if window._fullscreen_host is not None or window.preview.presentation_mode:
        raise SystemExit("la vista a pantalla completa no se restauró")
    window.handle_key(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Home, Qt.KeyboardModifier.NoModifier))
    if window.time != 0:
        raise SystemExit(f"Inicio no volvió a 0 ({window.time})")
    window.set_time(1.0)
    window.set_in_at_playhead()
    if abs(float(window.current_layer()["in"]) - 1.0) > 0.02:
        raise SystemExit("I no marcó la entrada")
    window.handle_key(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_L, Qt.KeyboardModifier.NoModifier))
    window.handle_key(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_L, Qt.KeyboardModifier.NoModifier))
    if not window.playing or abs(window.play_rate - 2) > 1e-6:
        raise SystemExit(f"L no duplicó la velocidad ({window.playing}, {window.play_rate})")
    window.handle_key(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_K, Qt.KeyboardModifier.NoModifier))
    if window.playing:
        raise SystemExit("K no pausó")
    from .ui.timeline import Timeline
    timeline = Timeline()
    timeline.project = window.project
    timeline.setFixedWidth(900)
    if abs(timeline._time_at(Timeline.GUTTER)) > 0.05:
        raise SystemExit(f"el inicio de la línea de tiempo no es 0 ({timeline._time_at(Timeline.GUTTER)})")
    timeline.view_start = 1.0
    timeline.view_span = 2.0
    if abs(timeline._x_of(1.0) - Timeline.GUTTER) > 2:
        raise SystemExit("el zoom no ancla el tiempo")
    if abs(timeline._time_at(timeline._x_of(2.0)) - 2.0) > 0.05:
        raise SystemExit("el zoom de tiempo no es reversible")
    from .model import sanitize
    kept = sanitize({**window.project, "audio": "/tmp/tema.mp3"})
    if kept.get("audio") != "/tmp/tema.mp3":
        raise SystemExit("el audio no se guardó en el proyecto")
    if sanitize({**window.project, "audio": "mal\ncamino"}).get("audio"):
        raise SystemExit("un audio inválido pasó")
    window.project["audio"] = "/tmp/no-existe-aether.mp3"
    window.bind()
    if window._audio_file() or window.music_btn.text() != "Música":
        raise SystemExit("un audio ausente no debería activar el botón")
    window.project["audio"] = ""
    window.bind()
    window.set_time(1.0)
    window.add_text()
    if window.current_layer()["type"] != "text":
        raise SystemExit("no se agregó el texto")
    window.delete_selected()
    window.close()
    print("ventana ok")


def _check_render() -> QImage:
    project = demo()
    image = render_image(project, 1.2, 1)
    if image.width() != 1920 or image.height() != 1080:
        raise SystemExit("el fotograma no es 1920×1080")
    bright = 0
    for x in range(640, 1280, 3):
        color = image.pixelColor(x, 500)
        if color.red() > 170 and color.green() > 170 and color.blue() > 170:
            bright += 1
    if bright < 8:
        raise SystemExit(f"el título no se ve en el fotograma ({bright} píxeles claros)")
    packed = tight_bytes(image)
    if len(packed) != 1920 * 1080 * 3:
        raise SystemExit(f"bytes del fotograma: {len(packed)}")
    sheet = QImage(480 * 4, 270, QImage.Format.Format_RGB888)
    painter = QPainter(sheet)
    try:
        for index, moment in enumerate((0.15, 0.7, 1.4, 3.5)):
            frame = render_image(project, moment, 480 / 1920)
            painter.drawImage(index * 480, 0, frame.scaled(480, 270))
    finally:
        painter.end()
    out = Path("/tmp/aether-sheet.png")
    frame_path = Path("/tmp/aether-frame.png")
    image.save(str(frame_path))
    sheet.save(str(out))
    print(f"render ok: {frame_path} {out}")
    return image


def _check_video(image: QImage) -> None:
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    if not Path(ffmpeg).exists():
        print("sin ffmpeg, no probé el mp4")
        return
    project = demo()
    width, height = 640, 360
    # Reusa el fotograma de muestra escalado para no depender del proyecto completo.
    small = image.scaled(width, height)
    path = Path(tempfile.gettempdir()) / "aether-selftest.mp4"
    command = [
        ffmpeg, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", "10", "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
        str(path),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    payload = tight_bytes(small)
    for _frame in range(8):
        process.stdin.write(payload)
    process.stdin.close()
    code = process.wait()
    if code != 0 or not path.exists() or path.stat().st_size < 1000:
        raise SystemExit(f"ffmpeg falló con código {code}")
    print(f"video ok: {path} ({path.stat().st_size} bytes)")


def _first_text(project: dict) -> str:
    return _text_layer(project)["text"]["content"]


def _text_layer(project: dict) -> dict:
    for layer in project["layers"]:
        if layer["type"] == "text":
            return layer
    raise SystemExit("no hay capa de texto")


if __name__ == "__main__":
    main()
