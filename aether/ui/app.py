"""Arranque de la aplicación de escritorio."""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMessageBox

from ..project_io import load_project_file
from ..paths import DATA, ensure_dirs, load_env
from .main_window import MainWindow

STYLE = """
QMainWindow, QWidget { background: #14161a; color: #e6e8ee; font-size: 12px; }
QToolBar { background: #1a1c21; border: none; border-bottom: 1px solid #2c3038; spacing: 6px; padding: 4px 8px; }
QStatusBar { background: #1a1c21; color: #8e95a3; }
QMenuBar { background: #1a1c21; color: #e6e8ee; }
QMenuBar::item:selected, QMenu::item:selected { background: #2a436e; }
QMenu { background: #1c1f25; border: 1px solid #31343c; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }
QListWidget, QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background: #20232a; border: 1px solid #31343c; border-radius: 4px; padding: 3px 6px;
    selection-background-color: #2a436e;
}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 1px solid #4c8dff;
}
QPlainTextEdit { padding: 8px; }
QPushButton, QToolButton {
    background: #2a2e36; border: 1px solid #3a404a; border-radius: 4px; padding: 5px 10px;
}
QPushButton:hover, QToolButton:hover { background: #343a44; }
QPushButton:focus, QToolButton:focus { border-color: #4c8dff; }
QPushButton:checked { background: #2f6fe0; border-color: #2f6fe0; color: white; }
QPushButton:disabled { color: #6c7380; background: #22262c; border-color: #2c3038; }
QPushButton#primary { background: #2f6fe0; border-color: #3d84f5; color: white; font-weight: 600; padding: 5px 16px; }
QPushButton#primary:hover { background: #3d84f5; }
QPushButton#ai { background: #123f3a; color: #3ddec0; border-color: #1d6a60; font-weight: 600; }
QPushButton#ai:hover { background: #16564c; }
QPushButton#chip { background: #1c2836; color: #d5e2f2; border-color: #31445f; padding: 4px 8px; }
QPushButton#chip:hover { background: #24344a; }
QLabel#timecode { color: #4c8dff; font-family: Menlo, monospace; font-size: 15px; padding: 0 8px; }
QLabel#section { color: #8b93a1; font-size: 11px; letter-spacing: 0.6px; }
QLabel#note, QLabel#hint { color: #8e95a3; }
QToolTip { background: #1c1f25; color: #e6e8ee; border: 1px solid #3a404a; padding: 4px 8px; }
QLabel#brand { color: #77aaff; font-size: 15px; font-weight: 700; padding: 8px 14px 8px 0; }
QTabWidget::pane { border: 1px solid #2c3038; border-radius: 6px; }
QTabBar::tab { background: #1a1c21; color: #8e95a3; padding: 10px 15px; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: #e6e8ee; background: #202630; border-bottom: 2px solid #4c8dff; }
QTabBar::tab:hover { color: #e6e8ee; }
QScrollBar:vertical { background: #191c22; width: 9px; margin: 0; }
QScrollBar::handle:vertical { background: #3a404a; min-height: 28px; border-radius: 4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QSplitter::handle { background: #252a33; width: 5px; height: 5px; }
QSplitter::handle:hover { background: #4c8dff; }
QProgressDialog { background: #1a1c21; }
/* Studio panels */
QWidget#inspectorPanel, QWidget#layersPanel { background: #171e2b; }
QWidget#propertyCard { background: #1c2534; border: 1px solid #34425b; border-radius: 10px; }
QLabel#inspectorTitle { background: transparent; color: #f1f5ff; font-size: 18px; font-weight: 700; padding: 8px 2px 2px 2px; }
QLabel#selectionMeta { background: #253650; color: #a9ccff; border: 1px solid #3b5171; border-radius: 7px; padding: 7px 9px; }
QLabel#section { background: transparent; color: #9cbded; font-size: 10px; font-weight: 700; padding: 7px 0; }
QLabel#note { background: transparent; color: #a6b5cc; line-height: 1.4; }
QTabWidget::pane { background: #171e2b; border: 1px solid #35425a; border-radius: 10px; }
QTabBar::tab { background: #1b2433; color: #a5b5cc; padding: 11px 13px; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { background: #293c5d; color: #ecf5ff; border-bottom: 2px solid #80b8ff; }
QPushButton#presetCard { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #293750,stop:1 #20293b); color: #dceaff; border: 1px solid #425878; border-radius: 9px; padding: 8px; }
QPushButton#presetCard:hover { background: #344b70; border-color: #80b8ff; }
QPushButton#presetCard:checked { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #377be3,stop:1 #6654bf); border: 1px solid #a0caff; color: white; }
QPushButton#primary { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #347ee8,stop:1 #5365d4); border: 1px solid #729aee; border-radius: 7px; }
QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox { background: #141e2e; border: 1px solid #3a4c68; border-radius: 6px; padding: 5px 7px; }
QPushButton, QToolButton { border-radius: 6px; }
QSlider::groove:horizontal { background: #2b3b54; height: 5px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #6baaff; border-radius: 2px; }
QSlider::handle:horizontal { background: #e1edff; border: 2px solid #6baaff; width: 10px; height: 10px; margin: -5px 0; border-radius: 6px; }
QScrollBar:horizontal { background: #151d2a; height: 9px; margin: 0; }
QScrollBar::handle:horizontal { background: #435875; min-width: 28px; border-radius: 4px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }

/* Transport Bar Aura */
QFrame#transportBar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #182233, stop:1 #0f1624);
    border: 1px solid #28374d;
    border-radius: 12px;
}
QPushButton#playHero {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1e293b, stop:1 #0f172a);
    border: 1.5px solid #38bdf8;
    color: #f1f5f9;
    border-radius: 8px;
    font-weight: 700;
    min-width: 64px;
    height: 32px;
}
QPushButton#playHero:hover {
    background: #1e3a5f;
    border-color: #60a5fa;
    color: #ffffff;
}
QPushButton#playHero[playing="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #064e3b, stop:1 #022c22);
    border: 1.5px solid #22c55e;
    color: #4ade80;
}
QPushButton.transBtn {
    background: #141b27;
    border: 1px solid #253347;
    border-radius: 7px;
    color: #cbd5e1;
    height: 32px;
    min-width: 34px;
}
QPushButton.transBtn:hover {
    background: #232f42;
    border-color: #3b82f6;
    color: #ffffff;
}
ScrubTime#timecode, QLabel#timecode {
    color: #38bdf8;
    background: #090e18;
    border: 1px solid #1e2c3f;
    border-radius: 8px;
    font-family: Menlo, Monaco, monospace;
    font-size: 13px;
    font-weight: 700;
    padding: 4px 12px;
}
QPushButton#addLayerMenuBtn {
    background: #253347;
    border: 1px solid #3d506d;
    color: #e2e8f0;
    font-weight: 700;
    border-radius: 6px;
    padding: 5px 12px;
}
QPushButton#addLayerMenuBtn:hover {
    background: #32445e;
    border-color: #60a5fa;
    color: #ffffff;
}


"""


def make_icon() -> QIcon:
    candidates = [
        Path(__file__).resolve().parent.parent.parent / "Aether.icns",
        Path(sys.executable).parent.parent / "Resources" / "Aether.icns",
    ]
    for c in candidates:
        if c.is_file():
            icon = QIcon(str(c))
            if not icon.isNull():
                return icon
    pixmap = QPixmap(128, 128)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#14161a"))
    painter.drawRoundedRect(4, 4, 120, 120, 28, 28)
    painter.setBrush(QColor("#4c8dff"))
    painter.drawEllipse(40, 40, 48, 48)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor("#3ddec0"), 6))
    painter.drawEllipse(26, 26, 76, 76)
    painter.end()
    return QIcon(pixmap)


class AetherApp(QApplication):
    def notify(self, receiver, event):
        if event.type() == QEvent.Type.KeyPress:
            window = self.activeWindow()
            if window is not None and hasattr(window, "handle_key") and window.handle_key(event):
                return True
        return super().notify(receiver, event)


def main() -> None:
    load_env()
    ensure_dirs()
    app = AetherApp(sys.argv)
    app.setApplicationName("Aether")
    app.setApplicationDisplayName("Aether")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setWindowIcon(make_icon())
    window = MainWindow()
    window.setWindowIcon(make_icon())
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_file():
        try:
            window.project = load_project_file(sys.argv[1])
            window.time = 0
            window.selected_id = window.project['layers'][0]['id'] if window.project['layers'] else None
            window.bind()
            if sum(layer['out']-layer['in'] <= 30 for layer in window.project['layers']) >= 3:
                window.timeline.zoom_intro()
        except (OSError, ValueError, TypeError) as exc:
            QMessageBox.warning(window, "Abrir proyecto", f"No pude abrir el proyecto.\n{exc}")
    window.resize(1440, 900)
    window.show()

    def report(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            (DATA / "aether.log").write_text(text, encoding="utf-8")
        except OSError:
            pass
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = report
    sys.exit(app.exec())
