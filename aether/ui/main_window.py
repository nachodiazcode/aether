"""Ventana principal: visor, capas, línea de tiempo, propiedades e IA."""

from __future__ import annotations

import copy
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QEvent, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QPainter
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QGridLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressDialog,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSlider,
    QSplitter,
    QToolBar,
    QTabWidget,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..ai import engine_label, respond
from ..director import demo
from ..easing import key_at, sample, toggle_key, write_value
from ..motion import PRESETS as MOTION_PRESETS, normalize_motion
from ..model import (
    blank_project,
    dumps,
    duplicate_layer,
    loads,
    make_audio,
    make_image,
    make_shape,
    make_solid,
    make_text,
    new_id,
    sanitize,
    timecode,
)
from ..audio_util import get_audio_duration
from ..animated import gif_frame, _READERS
from ..paint import clear_pixmap, render_image
from ..project_io import load_project_file, save_project_file
from ..paths import DATA, EXPORTS, MEDIA, ensure_dirs
from .preview import Preview
from .timeline import Timeline
from .widgets import LayerNameButton, ScrubLabel, ScrubTime, visibility_icon

PRESETS = (
    ("Intro de escritorio", "intro cinematográfica para escritorio que diga AETHER, 6 segundos"),
    ("Título dorado", "título dorado que diga NACHVINYL, 6 segundos"),
    ("Lower third", "lower third con el nombre Ignacio Díaz y el cargo Diseñador"),
    ("Barras", "barras de audio con el título EN VIVO"),
    ("Historia", "historia vertical que diga HOY, fondo neón"),
)

TRANSFORM = (
    ("x", "X", -8000, 8000, 1, ""),
    ("y", "Y", -8000, 8000, 1, ""),
    ("scaleX", "Escala X", -400, 400, 1, "%"),
    ("scaleY", "Escala Y", -400, 400, 1, "%"),
    ("rotation", "Rotación", -3600, 3600, 1, "°"),
    ("opacity", "Opacidad", 0, 100, 0, "%"),
    ("anchorX", "Ancla X", -4000, 4000, 1, ""),
    ("anchorY", "Ancla Y", -4000, 4000, 1, ""),
)


class _AIJob(QThread):
    finished_ok = Signal(object, str)

    def __init__(self, prompt: str, mode: str, project: dict, selected: str | None) -> None:
        super().__init__()
        self.prompt = prompt
        self.mode = mode
        self.project = project
        self.selected = selected

    def run(self) -> None:
        try:
            project, message = respond(self.prompt, self.mode, self.project, self.selected)
            self.finished_ok.emit(project, message)
        except Exception as exc:
            self.finished_ok.emit(None, str(exc))


class _CollapsibleSidebar(QWidget):
    """Panel lateral que permite cerrarse y abrirse suavemente sin bloquear el QSplitter."""

    def minimumSizeHint(self) -> QSize:
        return QSize(0, 0)


class _FullscreenPreviewHost(QWidget):
    """Ventana de presentación que aloja el visor sin controles de edición."""

    def __init__(self, owner: "MainWindow") -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.owner = owner
        self.setWindowTitle("Aether · Pantalla completa — Esc para salir")
        self.setStyleSheet("background: #000000;")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Escape, Qt.Key.Key_F11):
            self.owner.exit_fullscreen_preview()
            return
        if key == Qt.Key.Key_Space and not event.isAutoRepeat():
            self.owner.toggle_play()
            return
        if key == Qt.Key.Key_Left:
            self.owner.step(-1)
            return
        if key == Qt.Key.Key_Right:
            self.owner.step(1)
            return
        if key == Qt.Key.Key_Home:
            self.owner.go_start()
            return
        if key == Qt.Key.Key_End:
            self.owner.go_end()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        self.owner._restore_preview_from_fullscreen(self)
        self.deleteLater()
        event.accept()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        ensure_dirs()
        self.project = demo()
        self.time = 0.8
        self.selected_id = self.project["layers"][0]["id"] if self.project["layers"] else None
        self.undo: list[dict] = []
        self.redo: list[dict] = []
        self._before = None
        self._syncing = False
        self._gesture = False
        self._fields: dict = {}
        self._readers: dict = {}
        self._keys: dict = {}
        self.playing = False
        self._motion_preview_end = None
        self.play_rate = 1.0
        self.play_origin = 0.0
        self._rows = {}
        self._drag_layer = None
        self._drop_mark = None
        self._drop_at_end = False
        self._chips = []
        self._inline_guard = False
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self._ai_job = None
        self._ai_mode = "generate"
        self._export = None
        self._fullscreen_host = None
        self._preview_view_state = None
        self._build()
        self._restore_audio()
        self.bind()
        self.statusBar().showMessage(f"IA: {engine_label()}  ·  espacio reproduce  ·  Música adjunta el audio", 12000)

    def _build(self) -> None:
        self.setWindowTitle("Aether")
        toolbar = QToolBar()
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(16, 16))
        self.addToolBar(toolbar)
        brand = QLabel("AETHER")
        brand.setObjectName("brand")
        toolbar.addWidget(brand)
        self.project_label = QLabel()
        self.project_label.setObjectName("note")
        toolbar.addWidget(self.project_label)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)
        for label, slot in (("Abrir", self.open_project), ("Guardar", self.save_project), ("Exportar MP4", self.export_video)):
            button = QPushButton(label)
            if label.startswith("Exportar"):
                button.setObjectName("primary")
            button.clicked.connect(slot)
            toolbar.addWidget(button)
        home = QPushButton("|◀")
        home.setToolTip("Ir al inicio")
        home.setFixedWidth(36)
        home.clicked.connect(self.go_start)
        back = QPushButton("◀")
        back.setToolTip("Fotograma anterior")
        back.setFixedWidth(36)
        back.clicked.connect(lambda: self.step(-1))
        self.play_btn = QPushButton("Play")
        self.play_btn.setObjectName("primary")
        self.play_btn.setMinimumWidth(78)
        self.play_btn.setToolTip("Reproducir o pausar (Espacio). J retrocede, L avanza, K pausa.")
        self.play_btn.clicked.connect(self.toggle_play)
        fwd = QPushButton("▶")
        fwd.setToolTip("Fotograma siguiente")
        fwd.setFixedWidth(36)
        fwd.clicked.connect(lambda: self.step(1))
        end = QPushButton("▶|")
        end.setToolTip("Ir al final")
        end.setFixedWidth(36)
        end.clicked.connect(self.go_end)
        self.timecode = ScrubTime("0:00:00:00")
        self.timecode.setObjectName("timecode")
        self.timecode.dragged.connect(self._scrub_time)
        self.loop_btn = QPushButton("Bucle")
        self.loop_btn.setCheckable(True)
        self.loop_btn.setChecked(True)
        self.loop_btn.setToolTip("Si está apagado, la reproducción se detiene al llegar al final")
        fit = QPushButton("Encajar")
        fit.setToolTip("Encajar la composición (F)")
        fit.clicked.connect(lambda: self.preview.fit())
        fullscreen = QPushButton("⛶")
        fullscreen.setFixedWidth(38)
        fullscreen.setAccessibleName("Pantalla completa")
        fullscreen.setToolTip("Ver la composición a pantalla completa (F11). Esc para salir.")
        fullscreen.clicked.connect(self.toggle_fullscreen_preview)
        self.fullscreen_btn = fullscreen
        self.zoom_label = QLabel("×1.00")
        self.zoom_label.setToolTip("Zoom del visor")
        self.auto_key = QPushButton("Auto-key")
        self.auto_key.setCheckable(True)
        self.auto_key.setToolTip("Si está activo, mover o editar un valor crea un fotograma clave")
        self.ease = QComboBox()
        self.ease.setToolTip("Curva de los fotogramas clave nuevos")
        for label, value in (
            ("Salida", "easeOut"),
            ("Entrada", "easeIn"),
            ("Suave", "easeInOut"),
            ("Lineal", "linear"),
            ("Rebote", "backOut"),
        ):
            self.ease.addItem(label, value)

        self.comp_btn = QPushButton("1920×1080")
        self.comp_btn.clicked.connect(self.comp_settings)

        self.music_btn = QPushButton("Música")
        self.music_btn.setToolTip("Elige un MP3, WAV o M4A. Suena con Play y entra en el MP4.")
        self.music_btn.clicked.connect(self.choose_audio)
        self.music_clear = QPushButton("×")
        self.music_clear.setFixedWidth(28)
        self.music_clear.setToolTip("Quitar la música")
        self.music_clear.clicked.connect(self.clear_audio)
        self.music_clear.setEnabled(False)

        self.audio_out = QAudioOutput(self)
        self.audio_out.setVolume(1.0)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio_out)
        self.player.errorOccurred.connect(self._on_audio_error)
        self._player_source = ""
        self._audio_sync_at = 0

        self.preview = Preview()
        self.preview.selected.connect(self.set_selected)
        self.preview.changed.connect(self._views_changed)
        self.preview.edit_started.connect(self.begin_edit)
        self.preview.edit_finished.connect(self.end_edit)
        self.preview.zoom_changed.connect(self._on_zoom)
        self.preview.text_edit.connect(self._edit_text_inline)
        self.preview.files_dropped.connect(self._on_files_dropped)
        self._text_editor = QLineEdit(self.preview)
        self._text_editor.hide()
        self._text_editor.editingFinished.connect(self._commit_inline_text)

        self.timeline = Timeline()
        self.timeline.seek.connect(self.set_time)
        self.timeline.select.connect(self.set_selected)
        self.timeline.action_requested.connect(self._layer_action)
        self.timeline.changed.connect(self._views_changed)
        self.timeline.edit_started.connect(self.begin_edit)
        self.timeline.edit_finished.connect(self.end_edit)
        self.timeline.add_layer.connect(self._add_from_timeline)
        self.timeline.files_dropped.connect(self._on_files_dropped)
        self.timeline_scroll = QScrollArea()
        self.timeline_scroll.setWidget(self.timeline)
        self.timeline_scroll.setWidgetResizable(False)
        self.timeline_scroll.setFrameShape(QFrame.Shape.NoFrame)

        viewer = QWidget()
        self._viewer = viewer
        viewer_layout = QVBoxLayout(viewer)
        self._viewer_layout = viewer_layout
        viewer_layout.setContentsMargins(0, 0, 0, 0)
        viewer_tools = QHBoxLayout()
        viewer_title = QLabel("COMPOSICIÓN")
        viewer_title.setObjectName("section")
        viewer_tools.addWidget(viewer_title)
        hand = QPushButton("Mano")
        hand.setCheckable(True)
        hand.setToolTip("Mover el lienzo sin tocar las capas. También: ⌥ + arrastrar o dos dedos.")
        hand.toggled.connect(lambda checked: setattr(self.preview, 'hand_tool', checked))
        viewer_tools.addWidget(hand)
        for label, action in (("↔", "center_x"), ("↕", "center_y")):
            button = QPushButton(label)
            button.setFixedWidth(30)
            button.setToolTip("Centrar horizontalmente" if action == "center_x" else "Centrar verticalmente")
            button.clicked.connect(lambda _checked=False, action=action: self._layer_action(action, self.selected_id, self.time))
            viewer_tools.addWidget(button)
        viewer_tools.addStretch()
        self.right_panel_btn = QPushButton("◨")
        self.right_panel_btn.setFixedWidth(34)
        self.right_panel_btn.setCheckable(True)
        self.right_panel_btn.setChecked(True)
        self.right_panel_btn.setToolTip("Mostrar u ocultar panel derecho (Inspector)")
        self.right_panel_btn.clicked.connect(self.toggle_right_panel)
        for widget in (self.comp_btn, self.zoom_label, fit, fullscreen, self.right_panel_btn):
            viewer_tools.addWidget(widget)
        viewer_layout.addLayout(viewer_tools)
        viewer_layout.addWidget(self.preview, 1)

        transport_card = QFrame()
        transport_card.setObjectName("transportBar")
        transport_layout = QHBoxLayout(transport_card)
        transport_layout.setContentsMargins(12, 5, 12, 5)
        transport_layout.setSpacing(6)

        home.setProperty("class", "transBtn")
        back.setProperty("class", "transBtn")
        fwd.setProperty("class", "transBtn")
        end.setProperty("class", "transBtn")
        transport_layout.addWidget(home)
        transport_layout.addWidget(back)

        self.play_btn.setObjectName("playHero")
        transport_layout.addWidget(self.play_btn)

        transport_layout.addWidget(fwd)
        transport_layout.addWidget(end)

        sep1 = QFrame()
        sep1.setFrameShape(QFrame.Shape.VLine)
        sep1.setStyleSheet("color: #273347; max-width: 1px;")
        transport_layout.addWidget(sep1)

        transport_layout.addWidget(self.timecode)

        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.VLine)
        sep2.setStyleSheet("color: #273347; max-width: 1px;")
        transport_layout.addWidget(sep2)

        self.loop_btn.setText("⇄")
        self.loop_btn.setToolTip("Bucle continuo (L)")
        self.loop_btn.setFixedWidth(36)
        transport_layout.addWidget(self.loop_btn)

        self.fx_btn = QPushButton("E")
        self.fx_btn.setObjectName("fxBtn")
        self.fx_btn.setCheckable(True)
        self.fx_btn.setFixedWidth(42)
        self.fx_btn.setFixedHeight(30)
        self.fx_btn.setToolTip("Modo Efectos (E) · Pulsa E para iluminar y resaltar efectos en verde")
        self.fx_btn.clicked.connect(self.toggle_e_mode)
        self._update_fx_btn_style()
        transport_layout.addWidget(self.fx_btn)

        transport = QHBoxLayout()
        transport.addStretch()
        transport.addWidget(transport_card)
        transport.addStretch()
        viewer_layout.addLayout(transport)

        timeline_panel = QWidget()
        timeline_layout = QVBoxLayout(timeline_panel)
        timeline_layout.setContentsMargins(0, 0, 0, 0)
        animation_tools = QHBoxLayout()
        timeline_title = QLabel("LÍNEA DE TIEMPO")
        timeline_title.setObjectName("section")
        animation_tools.addWidget(timeline_title)
        animation_tools.addStretch()
        animation_tools.addWidget(self.auto_key)
        animation_tools.addWidget(self.ease)
        timeline_layout.addLayout(animation_tools)
        navigation_tools = QHBoxLayout()
        intro_view = QPushButton('Inicio · 30 s')
        intro_view.setToolTip('Ver el título y la suscripción con más detalle')
        intro_view.clicked.connect(self.timeline.zoom_intro)
        navigation_tools.addWidget(intro_view)
        reset = QPushButton("Ver todo")
        reset.setToolTip("Mostrar toda la duración de la composición")
        reset.clicked.connect(self.timeline.reset_view)
        minus = QPushButton("−")
        plus = QPushButton("+")
        for button in (minus, plus):
            button.setFixedWidth(28)
        minus.clicked.connect(lambda: self.timeline.zoom_by(1.4))
        plus.clicked.connect(lambda: self.timeline.zoom_by(1/1.4))
        self.timeline_zoom = QSlider(Qt.Orientation.Horizontal)
        self.timeline_zoom.setRange(0, 100)
        self.timeline_zoom.setFixedWidth(80)
        self.timeline_zoom.setToolTip("Ampliar el tiempo. Trackpad: pellizco o ⌘ + scroll; dos dedos desplazan.")
        self.timeline_zoom.valueChanged.connect(self._timeline_slider_changed)
        self.timeline.view_changed.connect(self._timeline_view_changed)
        focus_layer = QPushButton("Capa")
        focus_layer.setToolTip("Ampliar al intervalo de la capa seleccionada")
        focus_layer.clicked.connect(self.timeline.zoom_selection)
        navigation_tools.addWidget(focus_layer)
        navigation_tools.addWidget(reset)
        navigation_tools.addStretch()
        for widget in (minus, self.timeline_zoom, plus):
            navigation_tools.addWidget(widget)
        timeline_layout.addLayout(navigation_tools)
        timeline_layout.addWidget(self.timeline_scroll)
        center = QSplitter(Qt.Orientation.Vertical)
        center.setChildrenCollapsible(False)
        center.addWidget(viewer)
        center.addWidget(timeline_panel)
        center.setSizes([460, 360])

        self.layer_box = QVBoxLayout()
        self.layer_box.setContentsMargins(0, 0, 0, 0)
        self.layer_box.setSpacing(2)
        layer_host = QWidget()
        layer_host.setLayout(self.layer_box)
        layer_scroll = QScrollArea()
        layer_scroll.setWidget(layer_host)
        layer_scroll.setWidgetResizable(True)
        layer_scroll.setFrameShape(QFrame.Shape.NoFrame)

        ae_layer_bar = QHBoxLayout()
        ae_layer_bar.setContentsMargins(0, 4, 0, 4)
        ae_layer_bar.setSpacing(4)

        btn_add_menu = QPushButton("+ Capa ▾")
        btn_add_menu.setObjectName("addLayerMenuBtn")
        btn_add_menu.setToolTip("Crear nueva capa")
        menu_layers = QMenu(self)
        menu_layers.addAction("Texto", self.add_text)
        menu_layers.addAction("Forma (Rectángulo / Elipse)", self.add_shape)
        menu_layers.addAction("Sólido de color", self.add_solid)
        menu_layers.addAction("Imagen / Animación…", self.add_image)
        menu_layers.addAction("Pista de audio…", self.choose_audio)
        btn_add_menu.setMenu(menu_layers)
        ae_layer_bar.addWidget(btn_add_menu, 1)

        for glyph, slot, tip in (
            ("T", self.add_text, "Añadir capa de texto"),
            ("▲", self.add_shape, "Añadir forma geométrica"),
            ("■", self.add_solid, "Añadir fondo sólido de color"),
            ("🖼", self.add_image, "Importar imagen o animación"),
            ("♫", self.choose_audio, "Añadir pista de audio (MP3, WAV, FLAC)"),
        ):
            b = QPushButton(glyph)
            b.setFixedWidth(28)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            ae_layer_bar.addWidget(b)

        ae_actions_bar = QHBoxLayout()
        ae_actions_bar.setContentsMargins(0, 4, 0, 4)
        ae_actions_bar.setSpacing(4)
        self.layer_actions = []
        for glyph, slot, tip in (
            ("↑", lambda: self.reorder(-1), "Mover capa seleccionada hacia arriba"),
            ("↓", lambda: self.reorder(1), "Mover capa seleccionada hacia abajo"),
            ("⧉ Duplicar", self.duplicate_selected, "Duplicar capa seleccionada"),
            ("🗑 Borrar", self.delete_selected, "Eliminar capa seleccionada"),
        ):
            b = QPushButton(glyph)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            ae_actions_bar.addWidget(b)
            self.layer_actions.append(b)

        left = QWidget()
        left.setObjectName("layersPanel")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(8, 8, 8, 8)
        title = QLabel("CAPAS")
        self.layer_count = title
        title.setObjectName("section")
        left_layout.addWidget(title)
        help_text = QLabel("Selecciona una capa para editarla.\nLas capas de arriba se ven delante.")
        help_text.setObjectName("note")
        help_text.setWordWrap(True)
        left_layout.addWidget(help_text)
        self.layer_search = QLineEdit()
        self.layer_search.setPlaceholderText("Buscar capas…")
        self.layer_search.setClearButtonEnabled(True)
        self.layer_search.textChanged.connect(self._filter_layers)
        left_layout.addWidget(self.layer_search)
        left_layout.addLayout(ae_layer_bar)
        left_layout.addWidget(layer_scroll, 1)
        left_layout.addLayout(ae_actions_bar)

        self.prompt = QPlainTextEdit()
        self.prompt.setPlaceholderText("Describe la toma. Ejemplo: intro cinematográfica que diga NACHVINYL, texto dorado, 6 segundos")
        self.prompt.setFixedHeight(96)
        generate = QPushButton("Generar composición")
        generate.setObjectName("ai")
        generate.clicked.connect(lambda: self.run_ai("generate"))
        edit = QPushButton("Editar esta toma")
        edit.clicked.connect(lambda: self.run_ai("edit"))
        self.generate_btn = generate
        self.edit_btn = edit
        presets = QComboBox()
        presets.addItem("Empezar con una plantilla…", None)
        for label, phrase in PRESETS:
            presets.addItem(label, phrase)
        def choose_preset(index):
            phrase = presets.itemData(index)
            if phrase:
                self.prompt.setPlainText(phrase)
                self.prompt.setFocus()
                presets.setCurrentIndex(0)
        presets.activated.connect(choose_preset)
        chips_a = QHBoxLayout()
        chips_b = QHBoxLayout()
        chip_rows = (chips_a, chips_a, chips_b, chips_b)
        for row, (label, phrase) in zip(chip_rows, (
            ("Más grande", "haz el título más grande"),
            ("Desde abajo", "que entre desde abajo"),
            ("Centrar", "centra el título"),
            ("Dorado", "texto dorado"),
        )):
            button = QPushButton(label)
            button.setObjectName("chip")
            button.setToolTip(phrase)
            button.clicked.connect(lambda _checked=False, phrase=phrase: self.run_ai("edit", phrase))
            row.addWidget(button)
            self._chips.append(button)
        self.ai_note = QLabel(f"IA activa: {engine_label()}. Sin clave de Grok, el director local arma la toma.")
        self.ai_note.setObjectName("note")
        self.ai_note.setWordWrap(True)

        self.form = QFormLayout()
        self.form.setContentsMargins(10, 8, 10, 12)
        self.form.setVerticalSpacing(9)
        props_host = QWidget()
        props_host.setObjectName("propertyCard")
        props_host.setLayout(self.form)
        props_scroll = QScrollArea()
        props_scroll.setWidget(props_host)
        props_scroll.setWidgetResizable(True)
        props_scroll.setFrameShape(QFrame.Shape.NoFrame)

        inspector = QWidget()
        inspector_layout = QVBoxLayout(inspector)
        self.selection_label = QLabel()
        self.selection_label.setObjectName("inspectorTitle")
        self.selection_label.setWordWrap(True)
        inspector_layout.addWidget(self.selection_label)
        self.selection_meta = QLabel()
        self.selection_meta.setObjectName("selectionMeta")
        self.selection_meta.setWordWrap(True)
        inspector_layout.addWidget(self.selection_meta)
        inspector_layout.addWidget(props_scroll, 1)

        assistant = QWidget()
        assistant_layout = QVBoxLayout(assistant)
        intro = QLabel("Describe una escena o ajusta la composición actual.")
        intro.setWordWrap(True)
        intro.setObjectName("note")
        assistant_layout.addWidget(intro)
        assistant_layout.addWidget(presets)
        assistant_layout.addWidget(self.prompt)
        assistant_layout.addWidget(generate)
        assistant_layout.addWidget(edit)
        assistant_layout.addLayout(chips_a)
        assistant_layout.addLayout(chips_b)
        assistant_layout.addWidget(self.ai_note)
        assistant_layout.addStretch()
        self.inspector_tabs = QTabWidget()
        self.inspector_tabs.addTab(inspector, "Propiedades")
        self.inspector_tabs.addTab(assistant, "IA")
        self.motion_scroll = QScrollArea()
        self.motion_scroll.setWidgetResizable(True)
        self.motion_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.inspector_tabs.addTab(self.motion_scroll, "Animación")
        close_right_btn = QToolButton()
        close_right_btn.setText("✕")
        close_right_btn.setToolTip("Cerrar panel derecho")
        close_right_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_right_btn.setStyleSheet(
            "QToolButton { background: transparent; border: none; color: #94a3b8; "
            "font-weight: 700; padding: 3px 8px; margin: 2px; border-radius: 4px; } "
            "QToolButton:hover { background: #283548; color: #f8fafc; }"
        )
        close_right_btn.clicked.connect(lambda: self.toggle_right_panel(False))
        self.inspector_tabs.setCornerWidget(close_right_btn, Qt.Corner.TopRightCorner)
        right = _CollapsibleSidebar()
        right.setObjectName("inspectorPanel")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.inspector_tabs)
        audio_tools = QHBoxLayout()
        audio_tools.addWidget(self.music_btn, 1)
        audio_tools.addWidget(self.music_clear)
        right_layout.addLayout(audio_tools)
        self.right_panel = right
        self._right_saved_width = 320
        self.right_panel_open = True

        splitter = QSplitter()
        self.main_splitter = splitter
        splitter.addWidget(left)
        splitter.addWidget(center)
        splitter.addWidget(right)
        splitter.setChildrenCollapsible(False)
        splitter.setCollapsible(2, True)
        left.setMinimumWidth(290)
        right.setMinimumWidth(0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([310, 790, 320])
        splitter.splitterMoved.connect(self._on_main_splitter_moved)
        self.setCentralWidget(splitter)
        self.hint = QLabel("")
        self.hint.setObjectName("hint")
        self.statusBar().addPermanentWidget(self.hint, 1)
        self._menus()
        self._shortcuts()
        self.timeline_scroll.viewport().installEventFilter(self)
        splitter.handle(2).installEventFilter(self)

    def toggle_right_panel(self, visible: bool | None = None) -> None:
        if visible is None or not isinstance(visible, bool):
            visible = not self.right_panel_open
        sizes = self.main_splitter.sizes()
        total = sum(sizes)
        if not visible:
            if sizes[2] >= 200:
                self._right_saved_width = sizes[2]
            self.right_panel_open = False
            self.main_splitter.setSizes([sizes[0], max(320, total - sizes[0]), 0])
        else:
            restore_w = max(280, min(460, int(getattr(self, "_right_saved_width", 320))))
            self.right_panel_open = True
            self.right_panel.show()
            center_w = max(320, total - sizes[0] - restore_w)
            self.main_splitter.setSizes([sizes[0], center_w, restore_w])
        self._sync_right_panel_btn()
        QTimer.singleShot(0, self._after_splitter_layout)

    def _on_main_splitter_moved(self, _pos: int, _index: int) -> None:
        sizes = self.main_splitter.sizes()
        right_w = sizes[2] if len(sizes) > 2 else 0
        if right_w >= 220:
            self._right_saved_width = right_w
        self.right_panel_open = right_w > 48
        self._sync_right_panel_btn()
        self._after_splitter_layout()

    def _sync_right_panel_btn(self) -> None:
        if hasattr(self, "right_panel_btn"):
            self.right_panel_btn.blockSignals(True)
            self.right_panel_btn.setChecked(self.right_panel_open)
            self.right_panel_btn.blockSignals(False)

    def _after_splitter_layout(self) -> None:
        self._fit_timeline()
        self.preview.update()
        self.timeline.update()

    def _timeline_view_changed(self, start, span):
        if not hasattr(self, 'timeline_zoom'):
            return
        duration = float(self.project['duration'])
        maximum = max(1., duration/.35)
        value = 0 if maximum <= 1 else round(math.log(max(1.,duration/span))/math.log(maximum)*100)
        self.timeline_zoom.blockSignals(True)
        self.timeline_zoom.setValue(value)
        self.timeline_zoom.blockSignals(False)

    def _timeline_slider_changed(self, value):
        duration = float(self.project['duration'])
        wanted = duration / max(1.,duration/.35)**(value/100)
        self.timeline.zoom_by(wanted/self.timeline.visible_span())

    def _layer_action(self, action, layer_id, moment):
        if not layer_id:
            return
        self._dismiss_inline()
        self.end_edit()
        self.set_selected(layer_id)
        layer = self.current_layer()
        if layer is None:
            return
        if action == 'properties':
            if not self.right_panel_open:
                self.toggle_right_panel(True)
            self.inspector_tabs.setCurrentIndex(0)
            return
        if action == 'animation':
            if not self.right_panel_open:
                self.toggle_right_panel(True)
            self.inspector_tabs.setCurrentIndex(2)
            return
        if action == 'zoom_layer':
            self.timeline.zoom_selection()
            return
        if action == 'duplicate':
            self.duplicate_selected()
            return
        if action in ('visibility','lock'):
            self._toggle(layer_id,'visible' if action == 'visibility' else 'locked')
            return
        if layer.get('locked'):
            return
        if action == 'rename':
            name, ok = QInputDialog.getText(self, 'Renombrar capa', 'Nombre', text=layer['name'])
            if ok and name.strip():
                self._rename(layer,name)
                self.rebuild_props()
            return
        if action == 'delete':
            self.delete_selected()
            return
        if action in ('trim_in','trim_out'):
            (self.set_in_at_playhead if action == 'trim_in' else self.set_out_at_playhead)()
            return
        if action in ('center_x','center_y'):
            field='x' if action == 'center_x' else 'y'
            self.snapshot()
            value=self.project['width' if field == 'x' else 'height']/2
            layer['transform'][field]=write_value(layer['transform'][field],self.time,value,self.project['fps'],self.auto_key.isChecked(),self.ease.currentData())
        elif action.startswith('key:'):
            fps=self.project['fps']
            moment=max(layer['in'],min(layer['out']-1/fps,round(moment*fps)/fps))
            fields=[item[0] for item in TRANSFORM] if action == 'key:all' else [action.split(':',1)[1]]
            fields=[field for field in fields if field in layer['transform'] and not key_at(layer['transform'][field],moment,fps)]
            if not fields:
                return
            self.snapshot()
            for field in fields:
                prop=layer['transform'][field]
                value=sample(prop,moment)
                if not isinstance(prop,dict):
                    prop={'keys':[]}
                prop['keys'].append({'t':moment,'v':value,'ease':self.ease.currentData()})
                prop['keys'].sort(key=lambda k:k['t'])
                layer['transform'][field]=prop
            self.set_time(moment)
        elif action == 'remove_keys':
            fields=[field for field in layer['transform'] if key_at(layer['transform'][field],moment,self.project['fps'])]
            if not fields:
                return
            self.snapshot()
            for field in fields:
                prop=layer['transform'][field]
                value=sample(prop,moment)
                keys=[k for k in prop['keys'] if abs(k['t']-moment)>.49/self.project['fps']]
                layer['transform'][field]={'keys':keys} if keys else value
        else:
            return
        self.rebuild_props()
        self.preview.update()
        self.timeline.update()

    def _menus(self) -> None:
        file_menu = self.menuBar().addMenu("Archivo")
        actions = (
            ("Nueva", QKeySequence.StandardKey.New, self.new_project),
            ("Abrir…", QKeySequence.StandardKey.Open, self.open_project),
            ("Guardar…", QKeySequence.StandardKey.Save, self.save_project),
            ("Exportar fotograma…", QKeySequence("Ctrl+Shift+E"), self.export_frame),
            ("Exportar video…", QKeySequence("Ctrl+E"), self.export_video),
        )
        for label, shortcut, slot in actions:
            action = QAction(label, self)
            action.setShortcut(shortcut)
            action.triggered.connect(slot)
            file_menu.addAction(action)
        music = QAction("Música…", self)
        music.triggered.connect(self.choose_audio)
        file_menu.addAction(music)
        clear_music = QAction("Quitar música", self)
        clear_music.triggered.connect(self.clear_audio)
        file_menu.addAction(clear_music)
        example = QAction("Abrir ejemplo", self)
        example.triggered.connect(self.load_demo)
        file_menu.addAction(example)
        quit_action = QAction("Salir", self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        edit_menu = self.menuBar().addMenu("Edición")
        undo = QAction("Deshacer", self)
        undo.setShortcut(QKeySequence.StandardKey.Undo)
        undo.triggered.connect(self.undo_action)
        redo = QAction("Rehacer", self)
        redo.setShortcut(QKeySequence.StandardKey.Redo)
        redo.triggered.connect(self.redo_action)
        edit_menu.addAction(undo)
        edit_menu.addAction(redo)

        layer_menu = self.menuBar().addMenu("Capa")
        for label, slot in (
            ("Texto", self.add_text),
            ("Rectángulo", lambda: self.add_shape("rect")),
            ("Elipse", lambda: self.add_shape("ellipse")),
            ("Anillo", lambda: self.add_shape("ring")),
            ("Sólido", self.add_solid),
            ("Imagen…", self.add_image),
            ("Duplicar", self.duplicate_selected),
            ("Eliminar", self.delete_selected),
        ):
            action = QAction(label, self)
            action.triggered.connect(slot)
            layer_menu.addAction(action)

        comp_menu = self.menuBar().addMenu("Composición")
        settings = QAction("Ajustes…", self)
        settings.triggered.connect(self.comp_settings)
        comp_menu.addAction(settings)
        fullscreen = QAction("Ver a pantalla completa", self)
        fullscreen.setShortcut(QKeySequence("F11"))
        fullscreen.triggered.connect(self.toggle_fullscreen_preview)
        comp_menu.addAction(fullscreen)

        help_menu = self.menuBar().addMenu("Ayuda")
        about = QAction("Cómo funciona", self)
        about.triggered.connect(self.show_help)
        help_menu.addAction(about)

    def _shortcuts(self) -> None:
        duplicate = QAction(self)
        duplicate.setShortcut(QKeySequence("Ctrl+D"))
        duplicate.triggered.connect(self.duplicate_selected)
        self.addAction(duplicate)

    def eventFilter(self, obj, event):
        if obj is self.timeline_scroll.viewport() and event.type() == QEvent.Type.Resize:
            self._fit_timeline()
        if hasattr(self, "main_splitter") and obj is self.main_splitter.handle(2):
            if event.type() == QEvent.Type.MouseButtonDblClick:
                self.toggle_right_panel()
                return True
            if event.type() == QEvent.Type.MouseButtonRelease:
                sizes = self.main_splitter.sizes()
                if len(sizes) > 2 and 0 < sizes[2] < 150:
                    QTimer.singleShot(0, lambda: self.toggle_right_panel(False))
        layer_id = obj.property("aetherLayerId") if obj is not None and hasattr(obj, "property") else None
        if layer_id:
            if event.type() == QEvent.Type.MouseButtonDblClick:
                self._drag_layer = None
                self._drop_mark = None
                self.set_selected(str(layer_id))
                layer = self.current_layer()
                self.timeline._layer_menu(layer, self.time).exec(event.globalPosition().toPoint())
                return True
            self._layer_drag_event(str(layer_id), event)
        return super().eventFilter(obj, event)

    def handle_key(self, event) -> bool:
        """Atajos globales. Si el foco está en un campo, la tecla sigue su curso."""
        key = event.key()
        mods = event.modifiers()
        if key == Qt.Key.Key_Escape and self._text_editor.isVisible():
            self._cancel_inline_text(focus=True)
            return True
        if key == Qt.Key.Key_F11 and not event.isAutoRepeat():
            self.toggle_fullscreen_preview()
            return True
        accel = mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier)
        if accel and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.isAutoRepeat():
            self._dismiss_inline()
            self.run_ai("generate")
            return True
        if self._typing():
            return False
        if key == Qt.Key.Key_E and not accel:
            self.toggle_e_mode()
            return True
        arrows = {
            Qt.Key.Key_Left: (-1, 0),
            Qt.Key.Key_Right: (1, 0),
            Qt.Key.Key_Up: (0, -1),
            Qt.Key.Key_Down: (0, 1),
        }
        if key == Qt.Key.Key_Space and not event.isAutoRepeat():
            self.toggle_play()
            return True
        if key in arrows:
            self.nudge(*arrows[key])
            return True
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self.delete_selected()
            return True
        if event.isAutoRepeat():
            return False
        if key == Qt.Key.Key_F:
            self.preview.fit()
            return True
        if key == Qt.Key.Key_Home:
            self.go_start()
            return True
        if key == Qt.Key.Key_End:
            self.go_end()
            return True
        if key == Qt.Key.Key_J:
            self.shuttle(-1)
            return True
        if key == Qt.Key.Key_K:
            self.shuttle(0)
            return True
        if key == Qt.Key.Key_L:
            self.shuttle(1)
            return True
        if key == Qt.Key.Key_I:
            self.set_in_at_playhead()
            return True
        if key == Qt.Key.Key_O:
            self.set_out_at_playhead()
            return True
        if Qt.Key.Key_1 <= key <= Qt.Key.Key_9:
            index = key - Qt.Key.Key_1
            if index < len(self.project["layers"]):
                self.set_selected(self.project["layers"][index]["id"])
            return True
        return False

    def toggle_fullscreen_preview(self) -> None:
        if self._fullscreen_host is not None:
            self.exit_fullscreen_preview()
            return
        self._dismiss_inline()
        self._preview_view_state = (
            self.preview.user_zoom,
            self.preview.pan_x,
            self.preview.pan_y,
            self.preview.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents),
        )
        host = _FullscreenPreviewHost(self)
        self._fullscreen_host = host
        self._viewer_layout.removeWidget(self.preview)
        self.preview.setParent(host)
        host.layout().addWidget(self.preview)
        self.preview.presentation_mode = True
        self.preview.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.preview.fit()
        self.preview.show()
        host.showFullScreen()
        host.activateWindow()
        host.setFocus(Qt.FocusReason.OtherFocusReason)

    def exit_fullscreen_preview(self) -> None:
        host = self._fullscreen_host
        if host is None:
            return
        self._restore_preview_from_fullscreen(host)
        host.hide()
        host.deleteLater()

    def _restore_preview_from_fullscreen(self, host) -> None:
        if host is not self._fullscreen_host:
            return
        self._fullscreen_host = None
        host.layout().removeWidget(self.preview)
        self.preview.setParent(self._viewer)
        self._viewer_layout.insertWidget(1, self.preview, 1)
        self.preview.presentation_mode = False
        if self._preview_view_state is not None:
            zoom, pan_x, pan_y, transparent = self._preview_view_state
            self.preview.user_zoom = zoom
            self.preview.pan_x = pan_x
            self.preview.pan_y = pan_y
            self.preview.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, transparent)
            self.preview.zoom_changed.emit(zoom)
        self._preview_view_state = None
        self.preview.show()
        self.preview.update()
        self.preview.setFocus(Qt.FocusReason.OtherFocusReason)

    def bind(self) -> None:
        self._cancel_inline_text()
        self.project = sanitize(self.project)
        if self.selected_id not in {layer["id"] for layer in self.project["layers"]}:
            self.selected_id = self.project["layers"][0]["id"] if self.project["layers"] else None
        self.time = max(0.0, min(float(self.project["duration"]), self.time))
        self.preview.project = self.project
        self.preview.time = self.time
        self.preview.selected_id = self.selected_id
        self.preview.ease = self.ease.currentData()
        self.timeline.project = self.project
        self.timeline.time = self.time
        self.timeline.selected_id = self.selected_id
        self.timecode.setText(timecode(self.time, self.project["fps"]))
        self.comp_btn.setText(f"{self.project['width']}×{self.project['height']}")
        self.setWindowTitle(f"Aether — {self.project['name']}")
        self.project_label.setText(f"{self.project['name'][:40]}  ·  {self.project['fps']} fps  ·  {self.project['duration']:g} s")
        self._fit_timeline()
        self._timeline_view_changed(self.timeline.visible_start(),self.timeline.visible_span())
        self.reload_layers()
        self.rebuild_props()
        self._refresh_hint()
        self._sync_music_button()
        self._arm_player()
        self.preview.update()
        self.timeline.update()

    def _fit_timeline(self) -> None:
        width = max(200, self.timeline_scroll.viewport().width())
        count = len(self.project["layers"]) if self.project else 1
        height = Timeline.RULER + (max(1, count) + 1) * Timeline.ROW + 12
        self.timeline.setFixedSize(width, height)

    def current_layer(self):
        for layer in self.project["layers"]:
            if layer["id"] == self.selected_id:
                return layer
        return None

    def set_time(self, value: float) -> None:
        self._dismiss_inline()
        self.playing = False
        self._motion_preview_end = None
        self.play_rate = 1.0
        self.timer.stop()
        self.player.pause()
        self._set_play_label()
        self.time = max(0.0, min(float(self.project["duration"]), float(value)))
        self.preview.time = self.time
        self.timeline.time = self.time
        self.timecode.setText(timecode(self.time, self.project["fps"]))
        self.sync_props()
        self.preview.update()
        self.timeline.update()

    def set_selected(self, layer_id) -> None:
        if layer_id == self.selected_id:
            self.preview.selected_id = layer_id
            self.timeline.selected_id = layer_id
            self._mark_rows()
            self.preview.update()
            self.timeline.update()
            return
        self.selected_id = layer_id
        self.preview.selected_id = layer_id
        self.timeline.selected_id = layer_id
        self._mark_rows()
        self.rebuild_props()
        self._refresh_hint()
        self.preview.update()
        self.timeline.update()

    def _views_changed(self) -> None:
        self.preview.ease = self.ease.currentData()
        self.preview.auto_key = self.auto_key.isChecked()
        self.sync_props()
        self.preview.update()
        self.timeline.update()

    def toggle_play(self) -> None:
        if self.playing:
            self._stop_playback(sync=True)
            return
        self._start_playback(1.0)

    def shuttle(self, direction: int) -> None:
        if direction == 0:
            self._stop_playback(sync=True)
            return
        if self.playing and (self.play_rate > 0) == (direction > 0):
            speed = min(8.0, abs(self.play_rate) * 2)
            self._start_playback(direction * speed)
            return
        self._start_playback(float(direction))

    def _start_playback(self, rate: float) -> None:
        self._motion_preview_end = None
        duration = float(self.project["duration"])
        if rate > 0 and self.time >= duration - 1e-3:
            self.time = 0.0
        elif rate < 0 and self.time <= 1e-3:
            self.time = duration
        self.playing = True
        self.play_rate = rate
        self.play_origin = self.time
        self.clock.restart()
        self._set_play_label()
        self._audio_play(rate)
        self.timer.start(16)

    def _stop_playback(self, sync: bool = False) -> None:
        self.playing = False
        self._motion_preview_end = None
        self.play_rate = 1.0
        self.timer.stop()
        self.player.pause()
        self._set_play_label()
        if sync:
            self.sync_props()

    def _set_play_label(self) -> None:
        if not self.playing:
            self.play_btn.setText("▶ Play")
        elif abs(self.play_rate - 1.0) < 1e-6:
            self.play_btn.setText("❚❚ Pausa")
        elif self.play_rate < 0:
            self.play_btn.setText(f"◀ ×{abs(self.play_rate):g}")
        else:
            self.play_btn.setText(f"×{self.play_rate:g}")
        self.play_btn.setProperty("playing", "true" if self.playing else "false")
        self.play_btn.style().unpolish(self.play_btn)
        self.play_btn.style().polish(self.play_btn)
        self._refresh_hint()

    def _tick(self) -> None:
        if not self.playing:
            return
        duration = float(self.project["duration"])
        moment = self.play_origin + (self.clock.elapsed() / 1000.0) * self.play_rate
        stopped = False
        wrapped = False
        if self._motion_preview_end is not None and moment >= self._motion_preview_end:
            moment = self._motion_preview_end
            self._stop_playback()
            stopped = True
        if not stopped and (moment >= duration or moment < 0):
            if self.loop_btn.isChecked() and duration > 0:
                moment = moment % duration
                self.play_origin = moment
                self.clock.restart()
                wrapped = True
            else:
                moment = duration if moment >= duration else 0.0
                stopped = True
                self.playing = False
                self.play_rate = 1.0
                self.timer.stop()
        moment = max(0.0, min(duration, moment))
        self.time = moment
        self.preview.time = moment
        self.timeline.time = moment
        self.timecode.setText(timecode(moment, self.project["fps"]))
        self.preview.update()
        self.timeline.update()
        if stopped:
            self.player.pause()
            self._set_play_label()
            self.sync_props()
        elif wrapped:
            self._audio_play(self.play_rate)
        else:
            self._audio_follow(moment)

    def step(self, frames: int) -> None:
        self.set_time(self.time + frames / max(1, int(self.project["fps"])))

    def go_start(self) -> None:
        self.set_time(0)

    def go_end(self) -> None:
        self.set_time(float(self.project["duration"]))

    def _audio_file(self) -> str:
        path = str(self.project.get("audio") or "").strip()
        if path and Path(path).is_file():
            return path
        for l in self.project.get("layers", []):
            if l.get("type") == "audio" and not l.get("audio", {}).get("muted"):
                p = str(l.get("audio", {}).get("path") or "").strip()
                if p and Path(p).is_file():
                    return p
        return ""

    def _restore_audio(self) -> None:
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        if str(self.project.get("audio") or "").strip():
            return
        pointer = DATA / "audio.txt"
        if not pointer.is_file():
            return
        try:
            path = pointer.read_text(encoding="utf-8").strip()
        except OSError:
            return
        if path and Path(path).is_file():
            self.project["audio"] = path

    def _remember_audio(self, path: str) -> None:
        pointer = DATA / "audio.txt"
        try:
            if path:
                pointer.write_text(path + "\n", encoding="utf-8")
            elif pointer.is_file():
                pointer.unlink()
        except OSError:
            pass

    def _sync_music_button(self) -> None:
        path = self._audio_file()
        if path:
            self.music_btn.setText((Path(path).stem or "Música")[:24])
            self.music_btn.setToolTip(path)
            self.music_clear.setEnabled(True)
        else:
            self.music_btn.setText("Música")
            self.music_btn.setToolTip("Elige un MP3, WAV o M4A. Suena con Play y entra en el MP4.")
            self.music_clear.setEnabled(False)

    def _arm_player(self) -> None:
        path = self._audio_file()
        if path == self._player_source:
            return
        keep = self.playing and self.play_rate > 0 and bool(path)
        self.player.stop()
        self._player_source = path
        self.player.setSource(QUrl.fromLocalFile(path) if path else QUrl())
        if keep:
            self.player.setPosition(int(max(0.0, self.time) * 1000))
            self.player.setPlaybackRate(min(8.0, float(self.play_rate)))
            self.player.play()
            self._audio_sync_at = self.clock.elapsed()

    def _audio_play(self, rate: float) -> None:
        if rate <= 0 or not self._audio_file():
            self.player.pause()
            return
        self._arm_player()
        self.player.setPosition(int(max(0.0, self.time) * 1000))
        self.player.setPlaybackRate(min(8.0, float(rate)))
        self.player.play()
        self._audio_sync_at = self.clock.elapsed()

    def _audio_follow(self, moment: float) -> None:
        if self.play_rate <= 0 or not self._audio_file():
            return
        if self.clock.elapsed() - self._audio_sync_at < 500:
            return
        heard = self.player.position() / 1000.0
        if abs(heard - moment) > 0.4:
            self.player.setPosition(int(max(0.0, moment) * 1000))
            self._audio_sync_at = self.clock.elapsed()

    def _on_audio_error(self, _error, message: str = "") -> None:
        if message:
            self.statusBar().showMessage(str(message), 6000)

    def choose_audio(self) -> None:
        path, _chosen = QFileDialog.getOpenFileName(
            self,
            "Música",
            "",
            "Audio (*.mp3 *.wav *.m4a *.aac *.aiff *.aif)",
        )
        if path:
            self.set_audio(path)

    def set_audio(self, path: str) -> None:
        src = Path(path).expanduser()
        if not src.is_file():
            QMessageBox.warning(self, "Aether", "No encuentro ese audio.")
            return
        if src.suffix.lower() not in {".mp3", ".wav", ".m4a", ".aac", ".aiff", ".aif"}:
            QMessageBox.warning(self, "Aether", "Usa MP3, WAV, M4A, AAC o AIFF.")
            return
        ensure_dirs()
        try:
            src.resolve().relative_to(MEDIA.resolve())
            dest = src.resolve()
        except ValueError:
            dest = MEDIA / f"{new_id()}{src.suffix.lower()}"
            try:
                shutil.copy(src, dest)
            except OSError as exc:
                QMessageBox.warning(self, "Aether", f"No pude copiar el audio.\n{exc}")
                return
        self.snapshot()
        self.project["audio"] = str(dest)
        self._remember_audio(str(dest))
        dur = get_audio_duration(str(dest))
        if dur and dur > float(self.project.get("duration", 0)):
            self.project["duration"] = round(dur, 2)
            self.timeline.refresh_height()
            self.timeline.reset_view()
        self.bind()
        self.statusBar().showMessage(f"Música: {dest.stem} ({dur:.1f}s)", 5000)

    def clear_audio(self) -> None:
        if not str(self.project.get("audio") or "").strip():
            return
        self.snapshot()
        self.project["audio"] = ""
        self._remember_audio("")
        self.player.stop()
        self._player_source = ""
        self.bind()

    def toggle_e_mode(self) -> None:
        if hasattr(self, 'fx_btn'):
            self.fx_btn.setChecked(not self.fx_btn.isChecked())
            self._update_fx_btn_style()
            self.timeline.e_active = self.fx_btn.isChecked()
        else:
            self.timeline.e_active = not getattr(self.timeline, 'e_active', False)
        self.timeline.update()
        self.reload_layers()
        status = "ACTIVO (efectos en verde)" if self.timeline.e_active else "DESACTIVADO"
        self.statusBar().showMessage(f"Modo Efectos [E]: {status}", 3000)

    def _update_fx_btn_style(self) -> None:
        if not hasattr(self, 'fx_btn'):
            return
        active = self.fx_btn.isChecked()
        if active:
            self.fx_btn.setText("E ●")
            self.fx_btn.setStyleSheet("""
                QPushButton#fxBtn {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #065f46, stop:1 #047857);
                    color: #4ade80;
                    border: 2px solid #22c55e;
                    border-radius: 8px;
                    font-weight: 800;
                    font-size: 13px;
                    padding: 0 4px;
                }
                QPushButton#fxBtn:hover {
                    background: #059669;
                    border-color: #86efac;
                    color: #ffffff;
                }
            """)
        else:
            self.fx_btn.setText("E")
            self.fx_btn.setStyleSheet("""
                QPushButton#fxBtn {
                    background: #141b27;
                    color: #94a3b8;
                    border: 1px solid #253347;
                    border-radius: 8px;
                    font-weight: 700;
                    font-size: 13px;
                    padding: 0 4px;
                }
                QPushButton#fxBtn:hover {
                    background: #232f42;
                    color: #e2e8f0;
                    border-color: #3b82f6;
                }
            """)

    def _on_files_dropped(self, paths: list[str], drop_time: float = None) -> None:
        images = []
        audios = []
        for path in paths:
            ext = Path(path).suffix.lower()
            if ext in {".mp3", ".wav", ".flac", ".m4a", ".aac", ".aiff", ".aif", ".ogg"}:
                audios.append(path)
            elif ext in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}:
                images.append(path)
        if images:
            self.add_images(images)
        if audios:
            self.add_audio_files(audios, drop_time)

    def add_audio_files(self, paths: list[str], drop_time: float = None) -> None:
        t_in = self.time if drop_time is None else max(0.0, drop_time)
        for path in paths:
            src = Path(path).expanduser()
            if not src.is_file():
                continue
            ensure_dirs()
            try:
                src.resolve().relative_to(MEDIA.resolve())
                dest = src.resolve()
            except ValueError:
                dest = MEDIA / f"{new_id()}{src.suffix.lower()}"
                try:
                    shutil.copy(src, dest)
                except OSError as exc:
                    QMessageBox.warning(self, "Aether", f"No pude copiar el audio.\n{exc}")
                    continue
            dur = get_audio_duration(str(dest)) or 10.0
            t_out = t_in + dur
            if t_out > float(self.project.get("duration", 0)):
                self.project["duration"] = round(t_out, 2)
            layer = make_audio(src.stem, str(dest), t_in, t_out, volume=1.0, duration=dur)
            self.project["layers"].append(layer)
            if not self.project.get("audio"):
                self.project["audio"] = str(dest)
                self._remember_audio(str(dest))
            self.set_selected(layer["id"])
            self.statusBar().showMessage(f"Audio agregado: {src.name} ({dur:.1f}s) · Duración ampliada a {self.project['duration']:.1f}s", 5000)
        self.timeline.refresh_height()
        self.timeline.reset_view()
        self.reload_layers()
        self.preview.update()
        self.timeline.update()
        self.bind()

    def _scrub_time(self, dx: float) -> None:
        fps = max(1, int(self.project["fps"]))
        pixels = 0.6 if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier else 3.0
        self.set_time(self.time + (dx / pixels) / fps)

    def set_in_at_playhead(self) -> None:
        layer = self.current_layer()
        if layer is None:
            return
        frame = 1 / max(1, int(self.project["fps"]))
        self.snapshot()
        layer["in"] = max(0.0, min(self.time, float(layer["out"]) - frame))
        self.sync_props()
        self.preview.update()
        self.timeline.update()

    def set_out_at_playhead(self) -> None:
        layer = self.current_layer()
        if layer is None:
            return
        frame = 1 / max(1, int(self.project["fps"]))
        self.snapshot()
        layer["out"] = min(float(self.project["duration"]), max(self.time, float(layer["in"]) + frame))
        self.sync_props()
        self.preview.update()
        self.timeline.update()

    def _on_zoom(self, zoom: float) -> None:
        self.zoom_label.setText(f"×{zoom:.2f}")
        self._dismiss_inline()

    def _refresh_hint(self) -> None:
        if not hasattr(self, "hint"):
            return
        layer = self.current_layer() if self.project else None
        if self.playing and abs(self.play_rate) != 1:
            side = " atrás" if self.play_rate < 0 else ""
            text = f"Velocidad ×{abs(self.play_rate):g}{side}  ·  K pausa  ·  J y L cambian la velocidad"
        elif layer is not None and layer.get("type") == "text":
            text = "Doble clic edita el texto  ·  I entrada  ·  O salida  ·  ⌘Z deshace"
        else:
            text = "Espacio reproduce  ·  J K L  ·  cabezal y bordes se imantan  ·  + Nueva capa abajo"
        self.hint.setText(text)

    def snapshot(self) -> None:
        self.undo.append(copy.deepcopy(self.project))
        if len(self.undo) > 40:
            self.undo.pop(0)
        self.redo.clear()

    def begin_edit(self) -> None:
        if self._before is None:
            self._before = copy.deepcopy(self.project)

    def end_edit(self) -> None:
        if self._before is not None and self._before != self.project:
            self.undo.append(self._before)
            if len(self.undo) > 40:
                self.undo.pop(0)
            self.redo.clear()
        self._before = None
        self.sync_props()

    def undo_action(self) -> None:
        widget = QApplication.focusWidget()
        if isinstance(widget, (QLineEdit, QPlainTextEdit)):
            widget.undo()
            return
        if not self.undo:
            return
        self.redo.append(copy.deepcopy(self.project))
        self.project = self.undo.pop()
        self.bind()

    def redo_action(self) -> None:
        widget = QApplication.focusWidget()
        if isinstance(widget, (QLineEdit, QPlainTextEdit)):
            widget.redo()
            return
        if not self.redo:
            return
        self.undo.append(copy.deepcopy(self.project))
        self.project = self.redo.pop()
        self.bind()

    def _typing(self) -> bool:
        widget = QApplication.focusWidget()
        return isinstance(widget, (QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox))

    def reload_layers(self) -> None:
        while self.layer_box.count():
            item = self.layer_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._rows = {}
        self.layer_count.setText(f"CAPAS  ·  {len(self.project['layers'])}")
        for index, layer in enumerate(self.project["layers"]):
            row = QWidget()
            row.setObjectName("layerCard")
            row.setFixedHeight(112)
            layout = QVBoxLayout(row)
            layout.setSpacing(2)
            layout.setContentsMargins(6, 4, 6, 4)
            controls = QHBoxLayout()
            eye = QToolButton()
            eye.setIcon(visibility_icon("eye" if layer.get("visible", True) else "eye-off"))
            eye.setText("Visible" if layer.get("visible", True) else "Oculta")
            eye.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            eye.setIconSize(QSize(16,16))
            eye.setToolTip("Ocultar capa" if layer.get("visible", True) else "Mostrar capa")
            eye.clicked.connect(lambda _checked=False, layer_id=layer["id"]: self._toggle(layer_id, "visible"))
            lock = QToolButton()
            lock.setIcon(visibility_icon("lock" if layer.get("locked") else "unlock"))
            lock.setText("Bloqueada" if layer.get("locked") else "Editable")
            lock.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            lock.setIconSize(QSize(16,16))
            lock.setToolTip("Desbloquear" if layer.get("locked") else "Bloquear")
            lock.clicked.connect(lambda _checked=False, layer_id=layer["id"]: self._toggle(layer_id, "locked"))
            pick = LayerNameButton(layer["name"])
            pick.setFixedHeight(48)
            pick.setStyleSheet("text-align:left; background:transparent; border:none; padding:4px;")
            pick.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            pick.setMinimumWidth(0)
            pick.setCursor(Qt.CursorShape.OpenHandCursor)
            pick.setToolTip(layer["name"] + "\nClic selecciona · arrastra para reordenar · doble clic: opciones")
            pick.setProperty("aetherLayerId", layer["id"])
            pick.installEventFilter(self)
            pick.clicked.connect(lambda _checked=False, layer_id=layer["id"]: self.set_selected(layer_id))
            kind = {"text":"Texto", "image":"Imagen / animación", "shape":"Forma", "solid":"Fondo", "audio":"Audio"}.get(layer["type"],"Capa")
            swatch = QLabel(f"{kind}  ·  {float(layer.get('out',0))-float(layer.get('in',0)):g} s")
            swatch.setStyleSheet("color:#a6bddb; background:transparent; border:none; padding-left:8px; font-size:11px;")
            layout.addWidget(pick, 1)
            layout.addWidget(swatch)
            controls.addWidget(eye)
            controls.addWidget(lock)
            if getattr(self.timeline, 'e_active', False) and layer.get('effects'):
                fx_badge = QLabel("fx")
                fx_badge.setToolTip("Efectos activos [E]")
                fx_badge.setStyleSheet("color:#4ade80; background:#052e16; border:1px solid #22c55e; border-radius:4px; font-weight:800; font-size:10px; padding:1px 5px;")
                controls.addWidget(fx_badge)
            controls.addStretch(1)
            layout.addLayout(controls)
            self.layer_box.addWidget(row)
            self._rows[layer["id"]] = row
        self.layer_box.addStretch(1)
        self._mark_rows()
        self._filter_layers()

    def _filter_layers(self, _text=None) -> None:
        query = self.layer_search.text().strip().casefold()
        for layer in self.project["layers"]:
            row = self._rows.get(layer["id"])
            if row is not None:
                row.setVisible(query in layer["name"].casefold())

    def _after_layer_toggle(self) -> None:
        self.reload_layers()
        self.preview.update()
        self.timeline.update()

    def _mark_rows(self) -> None:
        for action in self.layer_actions:
            action.setEnabled(self.current_layer() is not None)
        mark_id = None
        if self._drop_mark is not None and self._drag_layer is not None:
            others = [layer["id"] for layer in self.project["layers"] if layer["id"] != self._drag_layer["id"]]
            if others:
                if self._drop_at_end:
                    mark_id = others[-1]
                else:
                    mark_id = others[min(self._drop_mark, len(others) - 1)]
        for layer_id, row in self._rows.items():
            parts = ["border-radius:4px;"]
            parts.append("background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #244575,stop:1 #293454); border:1px solid #487fd2;" if layer_id == self.selected_id else "background:#1b2331; border:1px solid #283448;")
            if layer_id == mark_id:
                edge = "border-bottom" if self._drop_at_end else "border-top"
                parts.append(f"{edge}:2px solid #4c8dff;")
            row.setStyleSheet("QWidget#layerCard {" + " ".join(parts) + "}")

    def _layer_drag_event(self, layer_id: str, event) -> None:
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self.set_selected(layer_id)
            self._drag_layer = {"id": layer_id, "y": event.globalPosition().y(), "moved": False}
            self._drop_mark = None
            return
        if kind == QEvent.Type.MouseMove and self._drag_layer and self._drag_layer["id"] == layer_id:
            if abs(event.globalPosition().y() - self._drag_layer["y"]) > 6:
                self._drag_layer["moved"] = True
                self._drop_mark = self._drop_index(event.globalPosition().y(), layer_id)
                others = len(self.project["layers"]) - 1
                self._drop_at_end = self._drop_mark >= others
                self._mark_rows()
            return
        if kind == QEvent.Type.MouseButtonRelease and self._drag_layer and self._drag_layer["id"] == layer_id:
            moved = bool(self._drag_layer.get("moved"))
            y = event.globalPosition().y()
            self._drag_layer = None
            if moved:
                QTimer.singleShot(0, lambda layer_id=layer_id, y=y: self._finish_reorder(layer_id, y))
            else:
                self._drop_mark = None
                self._mark_rows()

    def _drop_index(self, global_y: float, moving_id: str) -> int:
        index = 0
        for layer in self.project["layers"]:
            if layer["id"] == moving_id:
                continue
            row = self._rows.get(layer["id"])
            if row is None:
                index += 1
                continue
            mid = row.mapToGlobal(row.rect().center()).y()
            if global_y < mid:
                return index
            index += 1
        return index

    def _finish_reorder(self, layer_id: str, global_y: float) -> None:
        self._drop_mark = None
        self._drop_at_end = False
        layers = self.project["layers"]
        layer = next((item for item in layers if item["id"] == layer_id), None)
        if layer is None:
            self._mark_rows()
            return
        target = self._drop_index(global_y, layer_id)
        ordered = [item for item in layers if item["id"] != layer_id]
        ordered.insert(target, layer)
        if [item["id"] for item in ordered] == [item["id"] for item in layers]:
            self._mark_rows()
            return
        self.snapshot()
        self.project["layers"] = ordered
        self.selected_id = layer_id
        self.bind()

    def _toggle(self, layer_id: str, field: str) -> None:
        layer = next(item for item in self.project["layers"] if item["id"] == layer_id)
        self.snapshot()
        layer[field] = not layer.get(field, False if field == "locked" else True)
        QTimer.singleShot(0, self._after_layer_toggle)

    def rebuild_props(self) -> None:
        while self.form.rowCount():
            self.form.removeRow(0)
        self._fields.clear()
        self._readers.clear()
        self._keys.clear()
        layer = self.current_layer()
        self.selection_label.setText(layer["name"] if layer else "Ninguna capa seleccionada")
        self._rebuild_motion_panel()
        kinds={"text":"Texto", "image":"Imagen / animación", "shape":"Forma", "solid":"Sólido", "audio":"Audio"}
        self.selection_meta.setText(f"{kinds.get(layer['type'], 'Capa')}  ·  {layer['in']:g} – {layer['out']:g} s" if layer else "Selecciona una capa en el visor o la línea de tiempo")
        if layer is None:
            self.form.addRow(QLabel("Selecciona una capa del visor o de la lista."))
            return
        name = QLineEdit(layer["name"])
        name.editingFinished.connect(lambda layer=layer, name=name: self._rename(layer, name.text()))
        self.form.addRow("Nombre", name)
        self._add_plain("Entrada", lambda: float(layer["in"]), lambda value: self._set_in(layer, value), 0, float(self.project["duration"]), " s")
        self._add_plain("Salida", lambda: float(layer["out"]), lambda value: self._set_out(layer, value), 0, float(self.project["duration"]), " s")
        blend = QComboBox()
        for label, value in (("Normal", "normal"), ("Screen", "screen"), ("Multiply", "multiply"), ("Add", "add")):
            blend.addItem(label, value)
        blend.setCurrentIndex(max(0, blend.findData(layer.get("blend") or "normal")))
        blend.currentIndexChanged.connect(lambda _index, layer=layer, blend=blend: self._set_blend(layer, blend.currentData()))
        self.form.addRow("Mezcla", blend)
        header = QLabel("TRANSFORMACIÓN")
        header.setObjectName("section")
        self.form.addRow(header)
        for field, label, low, high, decimals, suffix in TRANSFORM:
            self._add_transform(layer, field, label, low, high, decimals, suffix)
        if layer["type"] == "text":
            self._text_props(layer)
        elif layer["type"] == "shape":
            self._shape_props(layer)
        elif layer["type"] == "solid":
            self._solid_props(layer)
        elif layer["type"] == "audio":
            self._audio_props(layer)
        self._effect_props(layer)

    def _rebuild_motion_panel(self) -> None:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setSpacing(12)
        layer = self.current_layer()
        title = QLabel("APARICIÓN DE LA CAPA")
        title.setObjectName("section")
        layout.addWidget(title)
        if layer is None:
            label = QLabel("Selecciona un título o una capa para animar su aparición.")
            label.setWordWrap(True)
            layout.addWidget(label)
        else:
            name = QLabel(layer["name"])
            name.setWordWrap(True)
            layout.addWidget(name)
            grid = QGridLayout()
            motion = normalize_motion(layer.get("motion"))
            for index, (key, label, description) in enumerate(MOTION_PRESETS):
                symbols={"none":"○", "fade":"◌", "slide_up":"↑", "slide_left":"→", "zoom":"⊕", "bounce":"↗", "typewriter":"Aa", "letters":"A a"}
                button = QPushButton(symbols[key] + "\n" + label)
                button.setObjectName("presetCard")
                button.setMinimumHeight(58)
                button.setCheckable(True)
                button.setChecked(key == motion["preset"])
                button.setToolTip(description)
                button.setProperty("motionPreset", key)
                button.setEnabled(layer["type"] == "text" or key not in ("letters", "typewriter"))
                button.clicked.connect(lambda _checked=False, key=key: self._apply_motion(key))
                grid.addWidget(button, index // 2, index % 2)
            layout.addLayout(grid)
            timing = QFormLayout()
            for key, label, maximum in (("duration", "Duración", 10), ("delay", "Retraso", 60)):
                spin = QDoubleSpinBox()
                spin.setObjectName("motion_" + key)
                spin.setRange(.1 if key == "duration" else 0, maximum)
                spin.setDecimals(2)
                spin.setSingleStep(.1)
                spin.setSuffix(" s")
                spin.setValue(motion[key])
                spin.setEnabled(motion["preset"] != "none")
                spin.valueChanged.connect(lambda value, key=key, layer=layer: self._change_motion_timing(layer, key, value))
                spin.editingFinished.connect(self.end_edit)
                timing.addRow(label, spin)
            layout.addLayout(timing)
            preview = QPushButton("▶ Vista previa de la entrada")
            preview.setObjectName("primary")
            preview.setEnabled(motion["preset"] != "none")
            preview.clicked.connect(self._preview_motion)
            layout.addWidget(preview)
            note = QLabel("La entrada comienza al inicio de la capa más el retraso. Se conserva al guardar y exportar. Los fotogramas clave siguen siendo editables.")
            note.setObjectName("note")
            note.setWordWrap(True)
            layout.addWidget(note)
        layout.addStretch()
        self.motion_scroll.setWidget(host)

    def _apply_motion(self, preset: str) -> None:
        layer = self.current_layer()
        if layer is None:
            return
        self.end_edit()
        motion = normalize_motion(layer.get("motion"))
        if motion["preset"] == preset:
            return
        self.snapshot()
        motion["preset"] = preset
        layer["motion"] = motion
        self._rebuild_motion_panel()
        self.set_time(min(float(layer["out"]) - 1/self.project["fps"], float(layer["in"]) + motion["delay"] + motion["duration"] * .5))

    def _change_motion_timing(self, layer, key, value) -> None:
        self.begin_edit()
        motion = normalize_motion(layer.get("motion"))
        motion[key] = value
        layer["motion"] = motion
        self.preview.update()
        self.timeline.update()

    def _preview_motion(self) -> None:
        layer = self.current_layer()
        if layer is None:
            return
        self.end_edit()
        motion = normalize_motion(layer.get("motion"))
        self.set_time(float(layer["in"]))
        self._start_playback(1.)
        self._motion_preview_end = min(float(layer["out"]), float(layer["in"]) + motion["delay"] + motion["duration"] + .6)

    def _add_plain(self, label, reader, writer, low, high, suffix) -> None:
        spin = QDoubleSpinBox()
        spin.setRange(low, high)
        spin.setDecimals(2)
        spin.setSuffix(suffix)
        spin.setValue(reader())
        self._readers[label] = reader
        self._fields[label] = spin

        def changed(value, writer=writer):
            if self._syncing:
                return
            if not self._gesture:
                self.snapshot()
                self._gesture = True
            writer(value)
            self.preview.update()
            self.timeline.update()

        spin.valueChanged.connect(changed)
        spin.editingFinished.connect(self._end_gesture)
        self.form.addRow(self._scrub_label(label, spin, self._scrub_step(label, suffix)), spin)

    def _add_transform(self, layer, field, label, low, high, decimals, suffix) -> None:
        reader = lambda layer=layer, field=field: sample(layer["transform"][field], self.time)
        spin = QDoubleSpinBox()
        spin.setRange(low, high)
        spin.setDecimals(decimals)
        spin.setSuffix(suffix)
        spin.setValue(reader())
        key = QToolButton()
        key.setFixedWidth(28)
        self._fields[field] = spin
        self._readers[field] = reader
        self._keys[field] = key

        def changed(value, layer=layer, field=field):
            if self._syncing:
                return
            if not self._gesture:
                self.snapshot()
                self._gesture = True
            layer["transform"][field] = write_value(
                layer["transform"][field], self.time, value,
                self.project["fps"], self.auto_key.isChecked(), self.ease.currentData(),
            )
            self._paint_key(field)
            self.preview.update()
            self.timeline.update()

        def toggle(layer=layer, field=field):
            self.snapshot()
            layer["transform"][field] = toggle_key(
                layer["transform"][field], self.time, self.project["fps"], self.ease.currentData(),
            )
            self.sync_props()
            self.preview.update()
            self.timeline.update()

        spin.valueChanged.connect(changed)
        spin.editingFinished.connect(self._end_gesture)
        key.clicked.connect(toggle)
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(spin, 1)
        layout.addWidget(key)
        self.form.addRow(self._scrub_label(label, spin, self._scrub_step(label, suffix)), row)
        self._paint_key(field)

    def _scrub_step(self, label: str, suffix: str) -> float:
        if "s" in suffix:
            return 1.0 / max(1, int(self.project["fps"]))
        if label == "Opacidad":
            return 1.0
        return 1.0

    def _scrub_label(self, text: str, spin: QDoubleSpinBox, step: float) -> ScrubLabel:
        label = ScrubLabel(text)

        def moved(dx: float, spin=spin, step=step) -> None:
            spin.setValue(spin.value() + dx * step)

        label.dragged.connect(moved)
        label.released.connect(self._end_gesture)
        return label

    def _paint_key(self, field: str) -> None:
        layer = self.current_layer()
        button = self._keys.get(field)
        if layer is None or button is None:
            return
        active = key_at(layer["transform"][field], self.time, self.project["fps"])
        button.setText("◆" if active else "◇")
        button.setStyleSheet("background:#e2b15a; color:#1a1408; border:none;" if active else "")

    def _text_props(self, layer) -> None:
        header = QLabel("TEXTO")
        header.setObjectName("section")
        self.form.addRow(header)
        content = QLineEdit(layer["text"]["content"])

        def commit():
            if content.text() == layer["text"]["content"]:
                return
            self.snapshot()
            layer["text"]["content"] = content.text()[:240]
            layer["name"] = content.text()[:40] or layer["name"]
            self.reload_layers()
            self.preview.update()

        content.editingFinished.connect(commit)
        self.form.addRow("Texto", content)
        self._add_plain("Tamaño", lambda: float(layer["text"]["size"]), lambda value: self._set_text(layer, "size", value), 8, 800, "")
        self._add_plain("Tracking", lambda: float(layer["text"]["tracking"]), lambda value: self._set_text(layer, "tracking", value), -20, 200, "")
        font = QComboBox()
        for label, value in (("Display", "display"), ("Sans", "sans"), ("Condensada", "condensed")):
            font.addItem(label, value)
        font.setCurrentIndex(max(0, font.findData(layer["text"].get("font"))))
        font.currentIndexChanged.connect(lambda _i, layer=layer, font=font: self._set_choice(layer["text"], "font", font.currentData()))
        self.form.addRow("Fuente", font)
        align = QComboBox()
        for label, value in (("Centro", "center"), ("Izquierda", "left"), ("Derecha", "right")):
            align.addItem(label, value)
        align.setCurrentIndex(max(0, align.findData(layer["text"].get("align"))))
        align.currentIndexChanged.connect(lambda _i, layer=layer, align=align: self._set_choice(layer["text"], "align", align.currentData()))
        self.form.addRow("Alineación", align)
        self.form.addRow("Color", self._color_button(layer["text"].get("fill") or "#ffffff", lambda color: self._set_choice(layer["text"], "fill", color)))

    def _shape_props(self, layer) -> None:
        header = QLabel("FORMA")
        header.setObjectName("section")
        self.form.addRow(header)
        kind = QComboBox()
        for label, value in (("Rectángulo", "rect"), ("Elipse", "ellipse"), ("Anillo", "ring")):
            kind.addItem(label, value)
        kind.setCurrentIndex(max(0, kind.findData(layer["shape"].get("kind"))))
        kind.currentIndexChanged.connect(lambda _i, layer=layer, kind=kind: self._set_choice(layer["shape"], "kind", kind.currentData()))
        self.form.addRow("Tipo", kind)
        self._add_plain("Ancho", lambda: float(layer["shape"]["width"]), lambda value: self._set_shape(layer, "width", value), 1, 8000, "")
        self._add_plain("Alto", lambda: float(layer["shape"]["height"]), lambda value: self._set_shape(layer, "height", value), 1, 8000, "")
        self._add_plain("Radio", lambda: float(layer["shape"]["radius"]), lambda value: self._set_shape(layer, "radius", value), 0, 2000, "")
        self._add_plain("Trazo", lambda: float(layer["shape"]["strokeWidth"]), lambda value: self._set_shape(layer, "strokeWidth", value), 0, 200, "")
        self.form.addRow("Relleno", self._color_button(layer["shape"].get("fill") or "#ffffff", lambda color: self._set_choice(layer["shape"], "fill", color)))
        self.form.addRow("Línea", self._color_button(layer["shape"].get("stroke") or "#ffffff", lambda color: self._set_choice(layer["shape"], "stroke", color)))

    def _solid_props(self, layer) -> None:
        header = QLabel("SÓLIDO")
        header.setObjectName("section")
        self.form.addRow(header)
        self._add_plain("Ancho", lambda: float(layer["solid"]["width"]), lambda value: self._set_solid(layer, "width", value), 1, 8000, "")
        self._add_plain("Alto", lambda: float(layer["solid"]["height"]), lambda value: self._set_solid(layer, "height", value), 1, 8000, "")
        self.form.addRow("Color", self._color_button(layer["solid"].get("color") or "#111111", lambda color: self._set_choice(layer["solid"], "color", color)))

    def _audio_props(self, layer) -> None:
        header = QLabel("AUDIO")
        header.setObjectName("section")
        self.form.addRow(header)
        src = Path(layer.get("audio", {}).get("path", ""))
        self.form.addRow("Archivo", QLabel(src.name if src.name else "Sin archivo"))
        self._add_plain("Volumen", lambda: float(layer.get("audio", {}).get("volume", 1.0)) * 100, lambda value: self._set_choice(layer["audio"], "volume", value / 100.0), 0, 200, "%")

    def _effect_props(self, layer) -> None:
        header = QLabel("EFECTOS")
        header.setObjectName("section")
        self.form.addRow(header)
        buttons = QWidget()
        layout = QHBoxLayout(buttons)
        layout.setContentsMargins(0, 0, 0, 0)
        for label, kind in (("Sombra", "shadow"), ("Brillo", "glow"), ("Desenfoque", "blur")):
            button = QPushButton(label)
            button.clicked.connect(lambda _c=False, kind=kind, layer=layer: self._toggle_effect(layer, kind))
            layout.addWidget(button)
        self.form.addRow(buttons)
        for effect in layer.get("effects") or []:
            if effect["type"] == "blur":
                self._add_plain("Desenfoque", lambda effect=effect: float(effect["amount"]), lambda value, effect=effect: self._set_effect(effect, "amount", value), 0, 80, "")
            elif effect["type"] == "glow":
                self._add_plain("Brillo", lambda effect=effect: float(effect["amount"]), lambda value, effect=effect: self._set_effect(effect, "amount", value), 0, 80, "")
            elif effect["type"] == "shadow":
                self._add_plain("Sombra", lambda effect=effect: float(effect["blur"]), lambda value, effect=effect: self._set_effect(effect, "blur", value), 0, 80, "")

    def _color_button(self, color: str, apply) -> QPushButton:
        button = QPushButton(color)
        button.setStyleSheet(f"background:{color if color != 'none' else '#20232a'}; color:#e6e8ee;")

        def pick(apply=apply, button=button, color=color):
            initial = QColor(color if color != "none" else "#ffffff")
            chosen = QColorDialog.getColor(initial, self, "Color")
            if not chosen.isValid():
                return
            apply(chosen.name())
            button.setText(chosen.name())
            button.setStyleSheet(f"background:{chosen.name()}; color:#e6e8ee;")
            self.preview.update()

        button.clicked.connect(pick)
        return button

    def sync_props(self) -> None:
        if self._gesture or not self._fields:
            return
        self._syncing = True
        for key, spin in self._fields.items():
            reader = self._readers.get(key)
            if reader is None:
                continue
            spin.blockSignals(True)
            spin.setValue(reader())
            spin.blockSignals(False)
        self._syncing = False
        for field in self._keys:
            self._paint_key(field)

    def _end_gesture(self) -> None:
        self._gesture = False

    def _rename(self, layer, text: str) -> None:
        text = text.strip()[:80]
        if not text or text == layer["name"]:
            return
        self.snapshot()
        layer["name"] = text
        self.reload_layers()
        self.timeline.update()

    def _set_in(self, layer, value: float) -> None:
        fps = max(1, int(self.project["fps"]))
        layer["in"] = max(0.0, min(float(layer["out"]) - 1 / fps, value))

    def _set_out(self, layer, value: float) -> None:
        fps = max(1, int(self.project["fps"]))
        layer["out"] = max(float(layer["in"]) + 1 / fps, min(float(self.project["duration"]), value))

    def _set_blend(self, layer, value: str) -> None:
        self.snapshot()
        layer["blend"] = value
        self.preview.update()

    def _set_text(self, layer, field: str, value: float) -> None:
        layer["text"][field] = float(value)

    def _set_shape(self, layer, field: str, value: float) -> None:
        layer["shape"][field] = float(value)

    def _set_solid(self, layer, field: str, value: float) -> None:
        layer["solid"][field] = float(value)

    def _set_effect(self, effect, field: str, value: float) -> None:
        effect[field] = float(value)

    def _set_choice(self, target, field: str, value) -> None:
        if target.get(field) == value:
            return
        self.snapshot()
        target[field] = value
        self.preview.update()

    def _toggle_effect(self, layer, kind: str) -> None:
        self.snapshot()
        effects = layer.setdefault("effects", [])
        if any(effect.get("type") == kind for effect in effects):
            layer["effects"] = [effect for effect in effects if effect.get("type") != kind]
        elif kind == "blur":
            effects.append({"type": "blur", "amount": 8})
        elif kind == "glow":
            effects.append({"type": "glow", "amount": 18, "color": "#6ea8ff", "opacity": 0.8})
        else:
            effects.append({"type": "shadow", "x": 0, "y": 10, "blur": 16, "color": "#000000", "opacity": 0.5})
        self.rebuild_props()
        self.preview.update()

    def _add_from_timeline(self, kind: str) -> None:
        if kind == "text":
            self.add_text()
        elif kind == "solid":
            self.add_solid()
        elif kind == "image":
            self.add_image()
        elif kind in ("rect", "ellipse", "ring"):
            self.add_shape(kind)

    def add_text(self) -> None:
        self._insert(make_text(
            "Texto", "TEXTO", self.project["width"] / 2, self.project["height"] / 2,
            0, self.project["duration"], size=max(48, self.project["width"] * 0.05),
            tracking=4, fill="#f4f7fb", font="display",
        ))

    def add_shape(self, kind: str = "rect") -> None:
        size = min(self.project["width"], self.project["height"]) * 0.28
        fill = "none" if kind == "ring" else "#4c8dff"
        stroke = "#d7e6ff" if kind == "ring" else "none"
        width = 3 if kind == "ring" else 0
        self._insert(make_shape(
            {"rect": "Rectángulo", "ellipse": "Elipse", "ring": "Anillo"}[kind],
            kind, self.project["width"] / 2, self.project["height"] / 2,
            size, size, 0, self.project["duration"], fill=fill, stroke=stroke, stroke_width=width, radius=8,
        ))

    def add_solid(self) -> None:
        self._insert(make_solid(
            "Sólido", self.project["width"] / 2, self.project["height"] / 2,
            self.project["width"], self.project["height"], "#101218", 0, self.project["duration"],
        ))

    def add_image(self) -> None:
        path, _chosen = QFileDialog.getOpenFileName(self, "Imagen", "", "Imágenes (*.gif *.png *.jpg *.jpeg *.webp *.tif *.tiff)")
        if path:
            self.add_images([path])

    def add_images(self, paths) -> None:
        from PySide6.QtGui import QPixmap

        made = []
        ensure_dirs()
        for path in paths:
            pixmap = QPixmap(path)
            if pixmap.isNull():
                continue
            dest = MEDIA / f"{new_id()}{Path(path).suffix.lower()}"
            shutil.copy(path, dest)
            clear_pixmap(str(dest))
            scale = min(1.0, (self.project["width"] * 0.7) / max(1, pixmap.width()), (self.project["height"] * 0.7) / max(1, pixmap.height()))
            made.append(make_image(
                Path(path).stem[:40], str(dest), self.project["width"] / 2, self.project["height"] / 2,
                pixmap.width() * scale, pixmap.height() * scale, 0, self.project["duration"],
            ))
        if not made:
            if paths:
                QMessageBox.warning(self, "Aether", "No pude leer esa imagen.")
            return
        self.snapshot()
        for layer in made:
            self.project["layers"].insert(0, layer)
        self.selected_id = made[-1]["id"]
        self.bind()

    def _insert(self, layer: dict) -> None:
        self.snapshot()
        self.project["layers"].insert(0, layer)
        self.selected_id = layer["id"]
        self.bind()

    def duplicate_selected(self) -> None:
        if self._typing():
            return
        layer = self.current_layer()
        if layer is None:
            return
        self.snapshot()
        copy_layer = duplicate_layer(layer)
        index = self.project["layers"].index(layer)
        self.project["layers"].insert(index, copy_layer)
        self.selected_id = copy_layer["id"]
        self.bind()

    def delete_selected(self) -> None:
        if self._typing():
            return
        layer = self.current_layer()
        if layer is None:
            return
        self.snapshot()
        self.project["layers"] = [item for item in self.project["layers"] if item["id"] != layer["id"]]
        self.selected_id = self.project["layers"][0]["id"] if self.project["layers"] else None
        self.bind()

    def reorder(self, direction: int) -> None:
        layer = self.current_layer()
        if layer is None:
            return
        index = self.project["layers"].index(layer)
        target = index + direction
        if target < 0 or target >= len(self.project["layers"]):
            return
        self.snapshot()
        self.project["layers"].pop(index)
        self.project["layers"].insert(target, layer)
        self.bind()

    def nudge(self, dx: int, dy: int) -> None:
        if self._typing():
            return
        layer = self.current_layer()
        if layer is None or layer.get("locked"):
            return
        step = 10 if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier else 1
        self.snapshot()
        transform = layer["transform"]
        transform["x"] = write_value(transform["x"], self.time, sample(transform["x"], self.time) + dx * step, self.project["fps"], self.auto_key.isChecked(), self.ease.currentData())
        transform["y"] = write_value(transform["y"], self.time, sample(transform["y"], self.time) + dy * step, self.project["fps"], self.auto_key.isChecked(), self.ease.currentData())
        self.sync_props()
        self.preview.update()
        self.timeline.update()

    def new_project(self) -> None:
        audio = str(self.project.get("audio") or "")
        self.snapshot()
        self.project = blank_project()
        if audio:
            self.project["audio"] = audio
        self.time = 0
        self.selected_id = self.project["layers"][0]["id"]
        self.bind()

    def load_demo(self) -> None:
        audio = str(self.project.get("audio") or "")
        self.snapshot()
        self.project = demo()
        if audio:
            self.project["audio"] = audio
        self.time = 0.8
        self.selected_id = self.project["layers"][0]["id"]
        self.bind()

    def save_project(self) -> None:
        path, _chosen = QFileDialog.getSaveFileName(self, "Guardar proyecto", "composicion.aether", "Proyecto Aether con medios (*.aether);;Composición JSON (*.json)")
        if not path:
            return
        if not Path(path).suffix:
            path += ".json" if "*.json" in _chosen else ".aether"
        try:
            save_project_file(path, self.project)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Guardar proyecto", str(exc))
            return
        self.statusBar().showMessage(f"Guardado en {path}", 5000)

    def open_project(self) -> None:
        path, _chosen = QFileDialog.getOpenFileName(self, "Abrir proyecto", "", "Proyecto Aether (*.aether *.json)")
        if not path:
            return
        try:
            project = load_project_file(path)
        except Exception as exc:
            QMessageBox.warning(self, "Aether", f"No pude abrir el archivo.\n{exc}")
            return
        self.snapshot()
        self.project = project
        self.time = 0
        self.selected_id = project["layers"][0]["id"] if project["layers"] else None
        self.bind()

    def comp_settings(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Composición")
        form = QFormLayout(dialog)
        name = QLineEdit(self.project["name"])
        width = QSpinBox()
        height = QSpinBox()
        for box, value in ((width, self.project["width"]), (height, self.project["height"])):
            box.setRange(160, 3840)
            box.setValue(int(value))
        fps = QSpinBox()
        fps.setRange(12, 60)
        fps.setValue(int(self.project["fps"]))
        duration = QDoubleSpinBox()
        duration.setRange(0.4, 3600)
        duration.setDecimals(2)
        duration.setSuffix(" s")
        duration.setValue(float(self.project["duration"]))
        presets = QComboBox()
        presets.addItem("Tamaño libre", None)
        for label, size in (("Escritorio 1920×1080", (1920, 1080)), ("720p", (1280, 720)), ("Cuadrado", (1080, 1080)), ("Historia 1080×1920", (1080, 1920))):
            presets.addItem(label, size)

        def apply_preset():
            size = presets.currentData()
            if size:
                width.setValue(size[0])
                height.setValue(size[1])

        presets.currentIndexChanged.connect(lambda _i: apply_preset())
        bg = self._color_button(self.project["background"], lambda color: bg.setText(color))
        top = self._color_button(self.project["backgroundTop"], lambda color: top.setText(color))
        form.addRow("Nombre", name)
        form.addRow("Preset", presets)
        form.addRow("Ancho", width)
        form.addRow("Alto", height)
        form.addRow("FPS", fps)
        form.addRow("Duración", duration)
        form.addRow("Fondo abajo", bg)
        form.addRow("Fondo arriba", top)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.snapshot()
        self._resize_project(width.value(), height.value())
        old = float(self.project["duration"])
        new_duration = float(duration.value())
        if new_duration > old:
            for layer in self.project["layers"]:
                if abs(float(layer["out"]) - old) < 0.06:
                    layer["out"] = new_duration
        self.project["duration"] = new_duration
        self.project["fps"] = int(fps.value())
        self.project["name"] = name.text().strip()[:80] or "Composición"
        self.project["background"] = bg.text() if bg.text().startswith("#") else self.project["background"]
        self.project["backgroundTop"] = top.text() if top.text().startswith("#") else self.project["backgroundTop"]
        self.time = min(self.time, new_duration)
        self.bind()

    def _resize_project(self, width: int, height: int) -> None:
        old_w = float(self.project["width"])
        old_h = float(self.project["height"])
        if int(old_w) == width and int(old_h) == height:
            return
        sx = width / old_w
        sy = height / old_h
        for layer in self.project["layers"]:
            layer["transform"]["x"] = _scale_prop(layer["transform"]["x"], sx)
            layer["transform"]["y"] = _scale_prop(layer["transform"]["y"], sy)
            layer["transform"]["anchorX"] = _scale_prop(layer["transform"]["anchorX"], sx)
            layer["transform"]["anchorY"] = _scale_prop(layer["transform"]["anchorY"], sy)
            if layer["type"] == "text":
                layer["text"]["size"] = float(layer["text"]["size"]) * ((sx + sy) / 2)
            elif layer["type"] == "shape":
                layer["shape"]["width"] *= sx
                layer["shape"]["height"] *= sy
            elif layer["type"] == "solid":
                layer["solid"]["width"] *= sx
                layer["solid"]["height"] *= sy
            elif layer["type"] == "image":
                layer["image"]["width"] *= sx
                layer["image"]["height"] *= sy
        self.project["width"] = width
        self.project["height"] = height

    def _preset(self, phrase: str) -> None:
        self.prompt.setPlainText(phrase)
        self.run_ai("generate")

    def run_ai(self, mode: str, phrase: str | None = None) -> None:
        prompt = (self.prompt.toPlainText() if phrase is None else phrase).strip()
        self.inspector_tabs.setCurrentIndex(1)
        if not prompt:
            self.prompt.setFocus()
            self.ai_note.setText("Escribe la toma antes de generar.")
            return
        if self._ai_job is not None and self._ai_job.isRunning():
            return
        self._ai_mode = mode
        self.generate_btn.setEnabled(False)
        self.edit_btn.setEnabled(False)
        for button in self._chips:
            button.setEnabled(False)
        self.ai_note.setText("Pensando…")
        job = _AIJob(prompt, mode, copy.deepcopy(self.project), self.selected_id)
        job.finished_ok.connect(self._ai_done)
        job.start()
        self._ai_job = job

    def _ai_done(self, project, message: str) -> None:
        self.generate_btn.setEnabled(True)
        self.edit_btn.setEnabled(True)
        for button in self._chips:
            button.setEnabled(True)
        shown = str(message)
        if project is not None and not shown.startswith("No vi") and "deshace" not in shown:
            shown = shown.rstrip()
            if shown.endswith("."):
                shown = shown[:-1]
            shown += ". ⌘Z deshace."
        self.ai_note.setText(shown)
        self.statusBar().showMessage(shown, 8000)
        if project is None:
            QMessageBox.warning(self, "Aether", message)
            return
        if str(message).startswith("No vi"):
            return
        kept_audio = str(self.project.get("audio") or "")
        self.snapshot()
        self.project = project
        if kept_audio and not str(self.project.get("audio") or "").strip():
            self.project["audio"] = kept_audio
        if self._ai_mode == "generate":
            self.time = min(0.8, float(project["duration"]) * 0.2)
            self.selected_id = project["layers"][0]["id"] if project["layers"] else None
            self.timeline.reset_view()
        self.bind()

    def export_frame(self) -> None:
        path, _chosen = QFileDialog.getSaveFileName(self, "Exportar fotograma", "fotograma.png", "PNG (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        image = render_image(self.project, self.time, 1)
        if not image.save(path):
            QMessageBox.warning(self, "Aether", "No pude guardar el PNG.")
            return
        self.statusBar().showMessage(f"Fotograma guardado en {path}", 5000)

    def export_video(self) -> None:
        ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
        if not Path(ffmpeg).exists():
            for alt in ["/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"]:
                if Path(alt).exists():
                    ffmpeg = alt
                    break
        if not Path(ffmpeg).exists():
            QMessageBox.warning(self, "Aether", "No encuentro ffmpeg, así que no puedo escribir el MP4 o MOV.")
            return
        ensure_dirs()
        suggestion = str(EXPORTS / "aether.mp4")
        filter_str = "Video (*.mp4 *.mov);;Video MP4 (*.mp4);;QuickTime MOV (*.mov)"
        path, selected_filter = QFileDialog.getSaveFileName(self, "Exportar video", suggestion, filter_str)
        if not path:
            return
        ext = Path(path).suffix.lower()
        if ext not in (".mp4", ".mov"):
            path += ".mov" if "mov" in selected_filter.lower() else ".mp4"
        self._stop_playback()
        width = int(self.project["width"]) + int(self.project["width"]) % 2
        height = int(self.project["height"]) + int(self.project["height"]) % 2
        fps = int(self.project["fps"])
        dur = float(self.project["duration"])
        hardware = self._videotoolbox_available(ffmpeg, width, height, fps)
        encoder_name = "VideoToolbox" if hardware else "x264 rápido"
        log_path = DATA / "ffmpeg.log"
        log_file = open(log_path, "wb")

        loop_info = self._detect_loop_export()
        if loop_info is not None:
            t_loop_start, period = loop_info
            seg1_frames = int(round(t_loop_start * fps)) if t_loop_start > 0 else 0
            seg2_frames = int(round(period * fps))
            total_render_frames = seg1_frames + seg2_frames
            tmp_dir = DATA / f"_exp_{new_id()}"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            stages = []
            if seg1_frames > 0:
                stages.append({
                    "name": "intro",
                    "t_start": 0.0,
                    "frames": seg1_frames,
                    "file": tmp_dir / "intro.mp4",
                })
            stages.append({
                "name": "loop",
                "t_start": t_loop_start,
                "frames": seg2_frames,
                "file": tmp_dir / "loop.mp4",
            })
            progress = QProgressDialog(
                f"Exportando video (acelerado por bucle)…\n{width}×{height} · {fps} fps · {encoder_name}",
                "Cancelar", 0, total_render_frames, self,
            )
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.setValue(0)
            self._export = {
                "mode": "loop",
                "ffmpeg": ffmpeg,
                "stages": stages,
                "stage_idx": 0,
                "proc": None,
                "log": log_file,
                "tmp_dir": tmp_dir,
                "path": path,
                "index": 0,
                "total_render_frames": total_render_frames,
                "width": width,
                "height": height,
                "fps": fps,
                "duration": dur,
                "period": period,
                "hardware": hardware,
                "progress_stride": max(1, fps // 4),
                "progress": progress,
                "cancel": False,
            }
            self.statusBar().showMessage(f"Exportación ultra-rápida (bucle + {encoder_name})")
            progress.canceled.connect(self._cancel_export)
            if self._start_loop_stage(0):
                QTimer.singleShot(0, self._export_step)
            return

        frames = max(1, int(round(dur * fps)))
        if frames > 1200:
            answer = QMessageBox.question(self, "Aether", f"Son {frames} fotogramas. ¿Exportar igual?")
            if answer != QMessageBox.StandardButton.Yes:
                log_file.close()
                return
        command = [
            ffmpeg, "-y", "-threads", "0",
            "-f", "rawvideo", "-pix_fmt", "bgra",
            "-s", f"{width}x{height}", "-r", str(fps),
            "-i", "-",
        ]
        audio = self._audio_file()
        if audio:
            length = frames / max(1, fps)
            command += [
                "-i", audio,
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-af", f"apad=whole_dur={length:.3f}",
                "-c:a", "aac",
                "-b:a", "192k",
                "-t", f"{length:.3f}",
            ]
        if hardware:
            command += [
                "-c:v", "h264_videotoolbox",
                "-allow_sw", "0",
                "-realtime", "1",
                "-prio_speed", "1",
                "-profile:v", "high",
                "-q:v", "65",
                "-pix_fmt", "yuv420p",
            ]
        else:
            command += [
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-crf", "19",
                "-preset", "veryfast",
            ]
        command += ["-g", str(max(1, fps * 2)), "-movflags", "+faststart", path]
        try:
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log_file)
        except OSError as exc:
            log_file.close()
            QMessageBox.warning(self, "Aether", f"No pude abrir ffmpeg.\n{exc}")
            return
        progress = QProgressDialog(
            f"Exportando video…\n{width}×{height} · {fps} fps · {encoder_name}",
            "Cancelar", 0, frames, self,
        )
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.setValue(0)
        self._export = {
            "mode": "direct",
            "proc": process,
            "log": log_file,
            "path": path,
            "index": 0,
            "frames": frames,
            "width": width,
            "height": height,
            "encoder": encoder_name,
            "progress_stride": max(1, fps // 4),
            "progress": progress,
            "cancel": False,
        }
        self.statusBar().showMessage(f"Exportación acelerada con {encoder_name}")
        progress.canceled.connect(self._cancel_export)
        QTimer.singleShot(0, self._export_step)

    def _videotoolbox_available(self, ffmpeg: str, width: int, height: int, fps: int) -> bool:
        """Comprueba una vez que el codificador H.264 del Mac acepta este formato."""
        if sys.platform != "darwin" or os.environ.get("AETHER_DISABLE_VIDEOTOOLBOX"):
            return False
        key = (ffmpeg, width, height, fps)
        cache = getattr(self, "_videotoolbox_cache", {})
        if key in cache:
            return cache[key]
        command = [
            ffmpeg, "-v", "error",
            "-f", "lavfi", "-i", f"color=c=black:s={width}x{height}:r={fps}",
            "-frames:v", "1", "-an",
            "-c:v", "h264_videotoolbox",
            "-allow_sw", "0",
            "-realtime", "1",
            "-prio_speed", "1",
            "-profile:v", "high",
            "-q:v", "65",
            "-pix_fmt", "yuv420p",
            "-f", "null", "-",
        ]
        try:
            result = subprocess.run(
                command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=5, check=False,
            )
            available = result.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            available = False
        cache[key] = available
        self._videotoolbox_cache = cache
        return available

    def _cancel_export(self) -> None:
        if self._export:
            self._export["cancel"] = True

    def _detect_loop_export(self) -> tuple[float, float] | None:
        """Detecta si el proyecto termina en un bucle periódico para renderizar solo el ciclo único."""
        proj = self.project
        layers = proj.get("layers") or []
        if not layers:
            return None
        base = layers[-1]
        if base.get("type") != "image":
            return None
        path = base.get("image", {}).get("path")
        if not path or not str(path).lower().endswith((".webp", ".gif")):
            return None
        gif_frame(str(path), 999.0)
        period = _READERS.get(str(path), {}).get("total")
        if not period or period <= 0:
            return None
        upper_layers = layers[:-1]
        max_upper_out = 0.0
        dur = float(proj.get("duration", 0))
        for l in upper_layers:
            if not l.get("visible", True):
                continue
            out_t = float(l.get("out", dur))
            if out_t > max_upper_out:
                max_upper_out = out_t
        if dur - max_upper_out < 2.0 * period:
            return None
        base_t = base.get("transform") or {}
        for k, v in base_t.items():
            if isinstance(v, dict) and "keys" in v:
                for key in v["keys"]:
                    if float(key.get("t", 0)) > max_upper_out:
                        return None
        base_in = float(base.get("in", 0))
        k = 0
        while base_in + k * period < max_upper_out - 1e-4:
            k += 1
        t_loop_start = base_in + k * period
        if dur - t_loop_start < 2.0 * period:
            return None
        return t_loop_start, float(period)

    def _start_loop_stage(self, stage_idx: int) -> bool:
        job = self._export
        if not job or stage_idx >= len(job["stages"]):
            return False
        stage = job["stages"][stage_idx]
        job["stage_idx"] = stage_idx
        job["stage_frame"] = 0
        w, h, fps = job["width"], job["height"], job["fps"]
        command = [
            job["ffmpeg"], "-y", "-threads", "0",
            "-f", "rawvideo", "-pix_fmt", "bgra",
            "-s", f"{w}x{h}", "-r", str(fps),
            "-i", "-", "-an",
        ]
        if job["hardware"]:
            command += [
                "-c:v", "h264_videotoolbox",
                "-allow_sw", "0",
                "-prio_speed", "1",
                "-profile:v", "high",
                "-q:v", "65",
                "-pix_fmt", "yuv420p",
            ]
        else:
            command += [
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-crf", "18",
                "-pix_fmt", "yuv420p",
            ]
        command += ["-g", str(max(1, fps)), "-movflags", "+faststart", str(stage["file"])]
        try:
            job["proc"] = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=job["log"])
            return True
        except OSError as exc:
            self._finish_export(f"No pude abrir ffmpeg para el segmento {stage['name']}.\n{exc}")
            return False

    def _finish_loop_concat(self) -> None:
        job = self._export
        if not job:
            return
        job["progress"].setLabelText("Ensamblando video final…")
        playlist_path = job["tmp_dir"] / "playlist.txt"
        stages = {s["name"]: s["file"] for s in job["stages"]}
        dur = job["duration"]
        lines = []
        if "intro" in stages:
            lines.append(f"file '{stages['intro']}'\n")
            intro_dur = job["stages"][0]["frames"] / job["fps"]
            rem_dur = dur - intro_dur
        else:
            rem_dur = dur
        num_loops = max(1, int(math.ceil(rem_dur / job["period"])))
        for _ in range(num_loops):
            lines.append(f"file '{stages['loop']}'\n")
        playlist_path.write_text("".join(lines))

        command = [
            job["ffmpeg"], "-y", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(playlist_path),
        ]
        audio = self._audio_file()
        if audio:
            command += [
                "-i", audio,
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-af", f"apad=whole_dur={dur:.3f}",
                "-c:a", "aac",
                "-b:a", "192k",
            ]
        command += [
            "-t", f"{dur:.3f}",
            "-c:v", "copy",
            "-movflags", "+faststart",
            job["path"],
        ]
        try:
            res = subprocess.run(command, stderr=job["log"], check=False)
            if res.returncode != 0:
                self._finish_export(f"ffmpeg falló al ensamblar el video final (código {res.returncode}).")
                return
        except OSError as exc:
            self._finish_export(f"Error al ejecutar ffmpeg concat: {exc}")
            return
        self._finish_export(None)

    def _export_step(self) -> None:
        job = self._export
        if not job:
            return
        if job["cancel"]:
            self._finish_export("Exportación cancelada.")
            return

        mode = job.get("mode", "direct")
        if mode == "direct":
            process = job["proc"]
            if process.poll() is not None and job["index"] < job["frames"]:
                self._finish_export("ffmpeg se detuvo antes de tiempo.")
                return
            if job["index"] >= job["frames"]:
                self._finish_export(None)
                return
            budget = QElapsedTimer()
            budget.start()
            while job["index"] < job["frames"] and budget.elapsed() < 80:
                moment = min(float(self.project["duration"]), job["index"] / max(1, int(self.project["fps"])))
                image = render_image(self.project, moment, 1)
                if image.width() != job["width"] or image.height() != job["height"]:
                    canvas = image.__class__(job["width"], job["height"], image.format())
                    canvas.fill(QColor(self.project["background"]))
                    painter = QPainter(canvas)
                    painter.drawImage(0, 0, image)
                    painter.end()
                    image = canvas
                try:
                    # render_image devuelve ARGB32 premultiplicado. En memoria little-endian
                    # coincide con BGRA, así evitamos convertir y copiar todos los píxeles.
                    size = image.height() * image.bytesPerLine()
                    process.stdin.write(memoryview(image.constBits())[:size])
                except (BrokenPipeError, OSError):
                    self._finish_export("ffmpeg cerró el archivo antes de terminar.")
                    return
                job["index"] += 1
                if job["index"] % job["progress_stride"] == 0 or job["index"] == job["frames"]:
                    job["progress"].setValue(job["index"])
            QTimer.singleShot(0, self._export_step)
            return

        # Modo bucle acelerado
        stage = job["stages"][job["stage_idx"]]
        process = job["proc"]
        if process.poll() is not None and job["stage_frame"] < stage["frames"]:
            self._finish_export(f"ffmpeg se detuvo antes de tiempo en {stage['name']}.")
            return
        budget = QElapsedTimer()
        budget.start()
        fps = job["fps"]
        while job["stage_frame"] < stage["frames"] and budget.elapsed() < 80:
            moment = stage["t_start"] + (job["stage_frame"] / fps)
            image = render_image(self.project, moment, 1)
            if image.width() != job["width"] or image.height() != job["height"]:
                canvas = image.__class__(job["width"], job["height"], image.format())
                canvas.fill(QColor(self.project["background"]))
                painter = QPainter(canvas)
                painter.drawImage(0, 0, image)
                painter.end()
                image = canvas
            try:
                size = image.height() * image.bytesPerLine()
                process.stdin.write(memoryview(image.constBits())[:size])
            except (BrokenPipeError, OSError):
                self._finish_export("ffmpeg cerró el archivo antes de terminar.")
                return
            job["stage_frame"] += 1
            job["index"] += 1
            if job["index"] % job["progress_stride"] == 0 or job["index"] == job["total_render_frames"]:
                job["progress"].setValue(job["index"])

        if job["stage_frame"] >= stage["frames"]:
            try:
                process.stdin.close()
            except OSError:
                pass
            process.wait()
            next_idx = job["stage_idx"] + 1
            if next_idx < len(job["stages"]):
                if self._start_loop_stage(next_idx):
                    QTimer.singleShot(0, self._export_step)
                return
            self._finish_loop_concat()
            return

        QTimer.singleShot(0, self._export_step)

    def _finish_export(self, error: str | None) -> None:
        job = self._export
        self._export = None
        if not job:
            return
        process = job.get("proc")
        if process:
            try:
                if process.stdin:
                    process.stdin.close()
            except OSError:
                pass
            if error:
                process.kill()
            code = process.wait()
        else:
            code = 0
        if job.get("log"):
            job["log"].close()
        if job.get("progress"):
            job["progress"].close()
        tmp_dir = job.get("tmp_dir")
        if tmp_dir and Path(tmp_dir).exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        if error:
            QMessageBox.warning(self, "Aether", error)
            return
        if code != 0:
            QMessageBox.warning(self, "Aether", f"ffmpeg terminó con código {code}. El detalle está en data/ffmpeg.log.")
            return
        self.statusBar().showMessage(f"Video guardado en {job['path']}", 8000)
        QMessageBox.information(self, "Aether", f"Listo.\n{job['path']}")

    def show_help(self) -> None:
        QMessageBox.information(
            self,
            "Aether",
            "Aether es un estudio de motion para escritorio.\n\n"
            "Escribe la toma y pulsa Generar. La IA crea capas, tiempos y curvas. "
            "Editar esta toma cambia lo que ya ves: «haz el título más grande», "
            "«que diga HOLA», «fondo negro», «que entre desde abajo».\n\n"
            "Sin XAI_API_KEY usa un director local, dentro de la app. "
            "Con la clave, en un archivo .env junto al programa, usa Grok.\n\n"
            "Espacio reproduce. J retrocede, K pausa, L avanza; repetir J o L duplica la velocidad. "
            "Arrastra el tiempo azul. La rueda sobre la línea de tiempo hace zoom y el doble clic en la regla lo restablece. "
            "F encaja el visor. F11 muestra la composición a pantalla completa y Esc vuelve al editor. "
            "I y O marcan la entrada y la salida de la capa. 1 a 9 eligen capa.\n\n"
            "Doble clic en un texto lo edita. Arrastra una etiqueta de propiedad para cambiar el número. "
            "Suelta una imagen en el visor. Arrastra el nombre de una capa para reordenarla. "
            "⌘↩ genera aunque estés escribiendo. ⌘Z deshace.\n\n"
            "Música adjunta un MP3 o WAV: suena con Play, sigue el cabezal y se mezcla al exportar el video.\n\n"
            "No abre proyectos .aep ni hace tracking, 3D ni plugins de After Effects. "
            "Está hecho para pasar de una frase a un motion de escritorio y afinarlo a mano.",
        )

    def closeEvent(self, event) -> None:
        if self._fullscreen_host is not None:
            self.exit_fullscreen_preview()
        self.timer.stop()
        self.playing = False
        if getattr(self, "player", None) is not None:
            self.player.stop()
        super().closeEvent(event)

    def _edit_text_inline(self, layer_id: str) -> None:
        self.set_selected(layer_id)
        layer = self.current_layer()
        if layer is None or layer.get("type") != "text" or layer.get("locked"):
            return
        self._inline_layer = layer_id
        ox, oy, fit = self.preview.geometry_fit()
        x = sample(layer["transform"]["x"], self.time)
        y = sample(layer["transform"]["y"], self.time)
        editor = self._text_editor
        editor.setText(layer["text"]["content"])
        editor.setFixedWidth(min(460, max(180, int(self.preview.width() * 0.46))))
        editor.move(int(ox + x * fit - editor.width() / 2), int(oy + y * fit - 14))
        editor.show()
        editor.raise_()
        editor.setFocus(Qt.FocusReason.OtherFocusReason)
        editor.selectAll()

    def _cancel_inline_text(self, focus: bool = False) -> None:
        editor = getattr(self, "_text_editor", None)
        if editor is None or not editor.isVisible():
            return
        self._inline_guard = True
        editor.hide()
        self._inline_guard = False
        if focus:
            self.preview.setFocus(Qt.FocusReason.OtherFocusReason)

    def _dismiss_inline(self) -> None:
        editor = getattr(self, "_text_editor", None)
        if editor is None or not editor.isVisible() or self._inline_guard:
            return
        self._commit_inline_text()

    def _commit_inline_text(self) -> None:
        if self._inline_guard:
            return
        self._inline_guard = True
        try:
            editor = self._text_editor
            layer_id = getattr(self, "_inline_layer", None)
            text = editor.text()[:240]
            editor.hide()
            layer = next((item for item in self.project["layers"] if item["id"] == layer_id), None)
            if layer is None or layer.get("type") != "text" or text == layer["text"]["content"]:
                return
            self.snapshot()
            layer["text"]["content"] = text
            if text.strip():
                layer["name"] = text.strip()[:40]
            self.reload_layers()
            self.rebuild_props()
            self.preview.update()
            self.timeline.update()
        finally:
            self._inline_guard = False


def _scale_prop(prop, factor: float):
    if isinstance(prop, dict) and isinstance(prop.get("keys"), list):
        for key in prop["keys"]:
            key["v"] = float(key["v"]) * factor
        return prop
    return float(prop) * factor
