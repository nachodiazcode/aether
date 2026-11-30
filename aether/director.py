"""Director local. Convierte una frase en una composición animada, sin red."""

from __future__ import annotations

import copy
import math
import re

from .easing import sample
from .model import kf, make_shape, make_text, sanitize

PALETTES = {
    "cinema": {
        "bg": "#05070e",
        "bgTop": "#10182c",
        "fg": "#f4f7fb",
        "muted": "#93a4bd",
        "accent": "#6ea8ff",
        "glow": "#1a3f88",
    },
    "gold": {
        "bg": "#07080c",
        "bgTop": "#1a140c",
        "fg": "#f8f1de",
        "muted": "#b7a88a",
        "accent": "#e6c27a",
        "glow": "#6a4a16",
    },
    "neon": {
        "bg": "#05060f",
        "bgTop": "#101428",
        "fg": "#f3f7ff",
        "muted": "#8aa0c8",
        "accent": "#3ee0ff",
        "glow": "#0d4f66",
    },
    "crimson": {
        "bg": "#0c0608",
        "bgTop": "#241016",
        "fg": "#fff5f6",
        "muted": "#c9a0a6",
        "accent": "#ff5a6a",
        "glow": "#6a1420",
    },
    "emerald": {
        "bg": "#06110c",
        "bgTop": "#10261a",
        "fg": "#f3fff8",
        "muted": "#9bb8a8",
        "accent": "#3ddea0",
        "glow": "#0e4a32",
    },
    "mono": {
        "bg": "#0a0a0a",
        "bgTop": "#161616",
        "fg": "#f5f5f5",
        "muted": "#9a9a9a",
        "accent": "#ffffff",
        "glow": "#2a2a2a",
    },
}

COLOR_WORDS = (
    ("dorado", "#e6c27a", "gold"),
    ("dorada", "#e6c27a", "gold"),
    ("oro", "#e6c27a", "gold"),
    ("gold", "#e6c27a", "gold"),
    ("neón", "#3ee0ff", "neon"),
    ("neon", "#3ee0ff", "neon"),
    ("cian", "#3ee0ff", "neon"),
    ("rojo", "#ff5a6a", "crimson"),
    ("roja", "#ff5a6a", "crimson"),
    ("verde", "#3ddea0", "emerald"),
    ("blanco", "#ffffff", "mono"),
    ("blanca", "#ffffff", "mono"),
    ("negro", "#111111", None),
    ("negra", "#111111", None),
    ("azul", "#6ea8ff", "cinema"),
    ("naranja", "#f08a2c", None),
    ("rosa", "#e85ca0", None),
    ("morado", "#8b6cff", None),
    ("amarillo", "#f0c14a", None),
)

QUOTED = re.compile(r"[\"“«](.+?)[\"”»]")
DURATION = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(segundos|segundo|segs|seg|seconds|second|secs|sec|s)\b",
    re.I,
)
SAY = re.compile(r"\b(?:que\s+diga|que\s+dice|dice|t[ií]tulo|texto|subt[ií]tulo)\s+", re.I)
STOP = re.compile(
    r",|\s+(?:fondo|color|dorado|dorada|oro|gold|rojos?|rojas?|azules?|verdes?|ne[oó]n|cian|"
    r"cinem\w*|minimal\w*|anillos?|c[ií]rculos?|barras|desde|estilo|para|durante|con|en)\b",
    re.I,
)


def direct(prompt: str) -> dict:
    text = (prompt or "").strip()
    low = text.lower()
    width, height = _size(low)
    duration = _duration(low)
    fps = 30
    palette = PALETTES[_palette_name(low)]
    phrases = _phrases(text)
    name, role = _name_role(text)
    kind = _kind(low, phrases, name, role, width, height)
    motion = _motion(low, duration)
    if kind == "lower":
        project = _lower(width, height, fps, duration, name or (phrases[0] if phrases else "Nombre"), role or (phrases[1] if len(phrases) > 1 else "Cargo"), palette, motion)
    elif kind == "bars":
        title = phrases[0] if phrases else _fallback_title(text)
        project = _bars(width, height, fps, duration, title, palette, motion)
    elif kind == "kinetic":
        project = _kinetic(width, height, fps, duration, phrases, palette)
    elif kind == "story":
        title = phrases[0] if phrases else _fallback_title(text)
        subtitle = phrases[1] if len(phrases) > 1 else ""
        project = _title(width, height, fps, duration, title, subtitle, palette, motion, rings=not _plain(low))
    else:
        title = phrases[0] if phrases else _fallback_title(text)
        subtitle = phrases[1] if len(phrases) > 1 else ""
        project = _title(width, height, fps, duration, title, subtitle, palette, motion, rings=not _plain(low))
    if kind == "lower":
        project["name"] = (name or "Lower third")[:80]
    elif phrases:
        project["name"] = phrases[0][:80]
    return sanitize(project)


def edit_project(prompt: str, project: dict, selected_id: str | None = None) -> tuple[dict, str]:
    comp = copy.deepcopy(project)
    low = (prompt or "").lower().strip()
    notes = []
    chosen = _targets(comp, selected_id, low)

    if re.search(r"\b(m[aá]s lento|m[aá]s larga|alarga|slower)\b", low):
        _scale_time(comp, 1.4)
        notes.append("más lento")
    elif re.search(r"\b(m[aá]s r[aá]pido|m[aá]s corta|acorta|faster)\b", low):
        _scale_time(comp, 0.75)
        notes.append("más rápido")

    if re.search(r"\b(quita|elimina|borra|sin)\b", low):
        before = len(comp["layers"])
        comp["layers"] = [layer for layer in comp["layers"] if not _remove_match(layer, low)]
        if len(comp["layers"]) != before:
            notes.append("capas quitadas")
            chosen = _targets(comp, selected_id, low)

    fondo = re.search(r"\bfondo\s+([a-záéíóúñ]+)", low)
    if fondo:
        color, palette_name = _word_color(fondo.group(1))
        if color:
            comp["background"] = color if color != "#111111" else "#07080c"
            if palette_name:
                comp["backgroundTop"] = PALETTES[palette_name]["bgTop"]
                comp["background"] = PALETTES[palette_name]["bg"]
            notes.append("fondo")

    if re.search(r"\b(m[aá]s grande|agranda|aumenta|bigger|larger)\b", low):
        for layer in chosen:
            _grow(layer, 1.28)
        if chosen:
            notes.append("más grande")
    if re.search(r"\b(m[aá]s chico|m[aá]s peque[nñ]o|reduce|smaller)\b", low):
        for layer in chosen:
            _grow(layer, 0.8)
        if chosen:
            notes.append("más chico")

    if re.search(r"\b(desde abajo|from below|entra desde abajo)\b", low):
        for layer in chosen:
            _enter_y(layer, 70)
        if chosen:
            notes.append("entrada desde abajo")
    elif re.search(r"\b(desde arriba|from above)\b", low):
        for layer in chosen:
            _enter_y(layer, -70)
        if chosen:
            notes.append("entrada desde arriba")
    elif re.search(r"\b(desde la izquierda|from the left)\b", low):
        for layer in chosen:
            _enter_x(layer, -160)
        if chosen:
            notes.append("entrada desde la izquierda")
    elif re.search(r"\b(desde la derecha|from the right)\b", low):
        for layer in chosen:
            _enter_x(layer, 160)
        if chosen:
            notes.append("entrada desde la derecha")

    if re.search(r"\b(gira|rota|rotate)\b", low):
        amount = 18 if re.search(r"\b(poco|un poco|leve)\b", low) else 140
        for layer in chosen:
            inn = float(layer.get("in", 0))
            out = float(layer.get("out", comp["duration"]))
            layer["transform"]["rotation"] = kf([(inn, 0), (out, amount)], "easeInOut")
        if chosen:
            notes.append("rotación")

    if re.search(r"\bcentra\b", low):
        for layer in chosen:
            layer["transform"]["x"] = comp["width"] / 2
            layer["transform"]["y"] = comp["height"] / 2
        if chosen:
            notes.append("centrado")

    opacity = re.search(r"\bopacidad\s+(\d+)", low)
    if opacity:
        value = max(0, min(100, float(opacity.group(1))))
        for layer in chosen:
            layer["transform"]["opacity"] = value
        if chosen:
            notes.append("opacidad")

    phrase = _phrases(prompt)
    if phrase and re.search(r"\b(agrega|añade|add)\b", low):
        text_layer = make_text(
            "Texto",
            phrase[0],
            comp["width"] / 2,
            comp["height"] * 0.72,
            0,
            comp["duration"],
            size=max(28, comp["width"] * 0.028),
            tracking=2,
            fill=comp.get("layers", [{}]) and "#f4f7fb",
            font="sans",
        )
        text_layer["transform"]["opacity"] = kf([(0, 0), (0.4, 100)], "easeOut")
        comp["layers"].insert(0, text_layer)
        notes.append("texto agregado")
    elif phrase and re.search(r"\b(diga|dice|cambia|t[ií]tulo|texto|renombra)\b", low):
        texts = [layer for layer in chosen if layer.get("type") == "text"] or [
            layer for layer in comp["layers"] if layer.get("type") == "text"
        ]
        if texts:
            texts[0]["text"]["content"] = phrase[0]
            texts[0]["name"] = phrase[0][:40]
            notes.append("texto")
            if len(phrase) > 1:
                rest = [layer for layer in comp["layers"] if layer.get("type") == "text" and layer is not texts[0]]
                if rest:
                    rest[0]["text"]["content"] = phrase[1]
                    notes.append("subtítulo")

    if not fondo:
        colored = False
        for word, _hex, _palette in COLOR_WORDS:
            if re.search(rf"\b{word}\b", low) and not re.search(r"\bfondo\b", low):
                for layer in chosen:
                    _paint(layer, _hex)
                colored = bool(chosen)
                break
        if colored:
            notes.append("color")

    comp = sanitize(comp)
    if not notes:
        return comp, (
            "No vi un cambio claro. Prueba «haz el título más grande», «que diga HOLA», "
            "«fondo negro» o «que entre desde abajo»."
        )
    return comp, "Apliqué: " + ", ".join(notes) + "."


def _phrases(text: str) -> list[str]:
    quotes = [item.strip() for item in QUOTED.findall(text) if item.strip()]
    if quotes:
        return quotes[:8]
    matches = list(SAY.finditer(text))
    colors = {word for word, _hex, _name in COLOR_WORDS}
    found = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        rest = text[match.end():end].strip().strip("\"“”«»'")
        cut = STOP.split(rest, maxsplit=1)[0].strip(" .:-")
        if cut and cut.lower() not in colors:
            found.append(cut[:80])
    return found[:8]


def _name_role(text: str):
    match = re.search(
        r"nombre\s+(.+?)\s+y\s+(?:el\s+|la\s+)?cargo\s+(.+)",
        text,
        re.I,
    )
    if not match:
        return None, None
    name = STOP.split(match.group(1).strip(), maxsplit=1)[0].strip(" .")
    role = STOP.split(match.group(2).strip(), maxsplit=1)[0].strip(" .")
    return name[:60] or None, role[:60] or None


def _duration(low: str) -> float:
    match = DURATION.search(low)
    if not match:
        return 5.0
    value = float(match.group(1).replace(",", "."))
    return max(1.0, min(20.0, value))


def _size(low: str) -> tuple[int, int]:
    vertical = bool(re.search(r"\b(9:16|9x16|vertical|historia|historias|reel|reels|tiktok|story|stories)\b", low))
    square = bool(re.search(r"\b(1:1|cuadrad[oa]|square)\b", low))
    horizontal = bool(re.search(r"\b(16:9|horizontal|youtube|escritorio|desktop|paisaje)\b", low))
    if re.search(r"\b4k\b", low) and not vertical:
        return 3840, 2160
    if re.search(r"\b720\b", low) and not vertical:
        return 1280, 720
    if square and not vertical:
        return 1080, 1080
    if vertical and not horizontal:
        return 1080, 1920
    return 1920, 1080


def _palette_name(low: str) -> str:
    for word, _hex, name in COLOR_WORDS:
        if name and re.search(rf"\b{word}\b", low):
            return name
    if re.search(r"\b(minimal|minimalista|blanco y negro)\b", low):
        return "mono"
    return "cinema"


def _plain(low: str) -> bool:
    return bool(re.search(r"\b(sin anillos|sin c[ií]rculos|minimal|minimalista|simple|limpia|limpio)\b", low))


def _kind(low: str, phrases: list[str], name, role, width: int, height: int) -> str:
    if name and role or re.search(r"\b(lower third|tercio inferior|placa)\b", low):
        return "lower"
    if re.search(r"\b(barras|ecualizador|visualizador|audio bars)\b", low):
        return "bars"
    if len(phrases) >= 3 and re.search(r"\b(una a una|secuencia|palabras|kinetic)\b", low):
        return "kinetic"
    if len(phrases) >= 3:
        return "kinetic"
    if height > width:
        return "story"
    return "title"


def _motion(low: str, duration: float) -> dict:
    intro = 0.35 if re.search(r"\br[aá]pid", low) else 1.15 if re.search(r"\blent", low) else 0.72
    intro = min(intro, max(0.25, duration * 0.45))
    return {
        "intro": intro,
        "rise": bool(re.search(r"\b(desde abajo|sube|aparece)\b", low)) or not re.search(r"\b(desde la izquierda|desde la derecha|desde arriba|est[aá]tic[oa]|sin animaci[oó]n)\b", low),
        "left": bool(re.search(r"\bdesde la izquierda\b", low)),
        "right": bool(re.search(r"\bdesde la derecha\b", low)),
        "top": bool(re.search(r"\bdesde arriba\b", low)),
        "pop": bool(re.search(r"\b(pop|zoom|explota|impacto)\b", low)),
        "still": bool(re.search(r"\b(est[aá]tic[oa]|sin animaci[oó]n)\b", low)),
    }


def _fallback_title(text: str) -> str:
    words = [word for word in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]{3,}", text) if word.lower() not in {
        "intro", "cinematografica", "cinematográfica", "para", "escritorio", "desktop", "texto",
        "titulo", "título", "fondo", "con", "una", "que", "diga", "dice", "estilo", "segundos",
        "segundo", "motion", "video", "clip",
    }]
    if not words:
        return "AETHER"
    return " ".join(words[:4]).upper()


def _project(name, w, h, fps, duration, palette, layers) -> dict:
    return {
        "version": 1,
        "name": name,
        "width": w,
        "height": h,
        "fps": fps,
        "duration": duration,
        "background": palette["bg"],
        "backgroundTop": palette["bgTop"],
        "vignette": True,
        "layers": layers,
    }


def _fade(layer, start: float, dur: float) -> None:
    layer["transform"]["opacity"] = kf([(start, 0), (start + dur, 100)], "easeOut")


def _title(w, h, fps, duration, title, subtitle, palette, motion, rings=True) -> dict:
    layers = []
    cx, cy = w / 2, h * (0.46 if subtitle else 0.5)
    base = max(42.0, w * (0.078 if h > w else 0.062))
    if len(title) > 12:
        base *= 12 / len(title)
    size = max(36.0, base)
    tracking = max(2.0, size * 0.16)
    title_fill = palette["fg"] if palette in (PALETTES["cinema"], PALETTES["mono"]) else palette["accent"]
    title_layer = make_text("Título", title, cx, cy, 0, duration, size=size, tracking=tracking, fill=title_fill, font="display")
    if not motion["still"]:
        start = min(0.12, duration * 0.05)
        _fade(title_layer, start, motion["intro"])
        if motion["pop"]:
            title_layer["transform"]["scaleX"] = kf([(start, 86), (start + motion["intro"], 100)], "backOut")
            title_layer["transform"]["scaleY"] = kf([(start, 86), (start + motion["intro"], 100)], "backOut")
        elif motion["left"]:
            title_layer["transform"]["x"] = kf([(start, cx - w * 0.08), (start + motion["intro"], cx)], "easeOut")
        elif motion["right"]:
            title_layer["transform"]["x"] = kf([(start, cx + w * 0.08), (start + motion["intro"], cx)], "easeOut")
        elif motion["top"]:
            title_layer["transform"]["y"] = kf([(start, cy - size * 0.45), (start + motion["intro"], cy)], "easeOut")
        elif motion["rise"]:
            title_layer["transform"]["y"] = kf([(start, cy + size * 0.38), (start + motion["intro"], cy)], "easeOut")
    layers.append(title_layer)

    rule_w = min(w * 0.26, size * 4.2)
    rule = make_shape("Línea", "rect", cx, cy + size * 0.62, rule_w, max(2, h * 0.003), 0, duration, fill=palette["accent"], radius=1)
    if not motion["still"]:
        rule["transform"]["scaleX"] = kf([(0.18, 0), (0.18 + motion["intro"], 100)], "easeOut")
        _fade(rule, 0.18, motion["intro"] * 0.7)
    layers.append(rule)

    if subtitle:
        sub_size = max(14.0, w * (0.018 if h > w else 0.013))
        sub = make_text(
            "Subtítulo",
            subtitle.upper(),
            cx,
            cy + size * 0.95,
            0,
            duration,
            size=sub_size,
            tracking=max(3, sub_size * 0.28),
            fill=palette["muted"],
            font="sans",
            weight=400,
        )
        if not motion["still"]:
            _fade(sub, 0.28, motion["intro"])
        layers.append(sub)

    if rings:
        outer = min(w, h) * (0.72 if h > w else 0.62)
        radius = outer * 0.5 + max(10, w * 0.008)
        for index in range(4):
            xs, ys = [], []
            steps = 10
            for step in range(steps + 1):
                unit = step / steps
                angle = math.radians((index * 90) + unit * 28)
                xs.append((duration * unit, cx + math.cos(angle) * radius))
                ys.append((duration * unit, cy + math.sin(angle) * radius))
            tick = make_shape(f"Marca {index + 1}", "rect", cx, cy, max(6, w * 0.004), max(6, w * 0.004), 0, duration, fill=palette["accent"], radius=1)
            tick["transform"]["x"] = kf(xs, "linear")
            tick["transform"]["y"] = kf(ys, "linear")
            tick["transform"]["opacity"] = 80
            layers.append(tick)
        ring_a = make_shape("Anillo", "ring", cx, cy, outer, outer, 0, duration, fill="none", stroke=palette["accent"], stroke_width=max(1.5, w * 0.0014))
        ring_b = make_shape("Anillo fino", "ring", cx, cy, outer * 0.74, outer * 0.74, 0, duration, fill="none", stroke=palette["muted"], stroke_width=max(1, w * 0.0008))
        ring_a["transform"]["rotation"] = kf([(0, 0), (duration, 32)], "linear")
        ring_b["transform"]["rotation"] = kf([(0, 8), (duration, -22)], "linear")
        ring_a["transform"]["opacity"] = kf([(0, 0), (0.6, 90)], "easeOut")
        ring_b["transform"]["opacity"] = kf([(0, 0), (0.8, 70)], "easeOut")
        layers.append(ring_a)
        layers.append(ring_b)
        glow = make_shape("Brillo", "ellipse", cx, cy, outer * 0.92, outer * 0.92, 0, duration, fill=palette["glow"], blend="screen")
        glow["transform"]["opacity"] = kf([(0, 18), (duration * 0.5, 42), (duration, 24)], "easeInOut")
        pulse = [(0, 96), (duration * 0.5, 104), (duration, 98)]
        glow["transform"]["scaleX"] = kf(pulse, "easeInOut")
        glow["transform"]["scaleY"] = kf(pulse, "easeInOut")
        glow["effects"] = [{"type": "blur", "amount": 28}]
        layers.append(glow)
    return _project(title[:40] or "Título", w, h, fps, duration, palette, layers)


def demo() -> dict:
    motion = {
        "intro": 0.8,
        "rise": True,
        "left": False,
        "right": False,
        "top": False,
        "pop": False,
        "still": False,
    }
    project = _title(
        1920, 1080, 30, 6,
        "AETHER",
        "MOTION GRAPHICS  ·  CON IA",
        PALETTES["cinema"],
        motion,
        rings=True,
    )
    project["name"] = "Aether"
    return sanitize(project)


def _lower(w, h, fps, duration, name, role, palette, motion) -> dict:
    bar_w = min(w * 0.42, 680)
    bar_h = max(64, h * 0.09)
    x = w * 0.08
    y = h * (0.72 if h > w else 0.78)
    bar = make_shape("Placa", "rect", x, y, bar_w, bar_h, 0, duration, fill="#0c1018", radius=4)
    bar["transform"]["anchorX"] = -bar_w / 2
    accent = make_shape("Acento", "rect", x, y, max(6, w * 0.004), bar_h, 0, duration, fill=palette["accent"], radius=1)
    accent["transform"]["anchorX"] = -max(6, w * 0.004) / 2
    name_size = 34 if len(name) <= 18 else 26 if len(name) <= 28 else 20
    name_size *= w / 1920
    name_layer = make_text("Nombre", name, x + bar_h * 0.35, y - bar_h * 0.16, 0, duration, size=name_size, tracking=0.5, fill=palette["fg"], font="sans", align="left")
    role_layer = make_text("Cargo", role, x + bar_h * 0.35, y + bar_h * 0.22, 0, duration, size=name_size * 0.52, tracking=1.5, fill=palette["accent"], font="sans", align="left", weight=400)
    if not motion["still"]:
        bar["transform"]["scaleX"] = kf([(0, 0), (motion["intro"], 100)], "easeOut")
        accent["transform"]["opacity"] = kf([(0, 0), (motion["intro"] * 0.5, 100)], "easeOut")
        _fade(name_layer, motion["intro"] * 0.35, motion["intro"] * 0.7)
        _fade(role_layer, motion["intro"] * 0.5, motion["intro"] * 0.7)
        name_layer["transform"]["x"] = kf([(motion["intro"] * 0.35, x + 8), (motion["intro"], x + bar_h * 0.35)], "easeOut")
    layers = [name_layer, role_layer, accent, bar]
    return _project(name[:40] or "Lower third", w, h, fps, duration, palette, layers)


def _bars(w, h, fps, duration, title, palette, motion) -> dict:
    layers = []
    title_layer = make_text("Título", title, w / 2, h * 0.38, 0, duration, size=max(40, w * 0.05), tracking=8, fill=palette["fg"], font="display")
    if not motion["still"]:
        _fade(title_layer, 0, 0.4)
    layers.append(title_layer)
    count = 7
    bar_w = max(14, w * 0.018)
    gap = bar_w * 0.7
    total = count * bar_w + (count - 1) * gap
    left = (w - total) / 2
    base_y = h * 0.72
    for index in range(count):
        height = h * (0.16 + (index % 3) * 0.03)
        x = left + index * (bar_w + gap) + bar_w / 2
        bar = make_shape(f"Barra {index + 1}", "rect", x, base_y, bar_w, height, 0, duration, fill=palette["accent"] if index % 2 == 0 else palette["muted"], radius=3)
        bar["transform"]["anchorY"] = height / 2
        keys = []
        steps = max(4, int(duration / 0.35))
        for step in range(steps + 1):
            t = duration * step / steps
            wave = 35 + 65 * abs(math.sin(step * 0.9 + index * 0.7))
            keys.append((t, wave))
        bar["transform"]["scaleY"] = kf(keys, "easeInOut")
        layers.append(bar)
    return _project(title[:40] or "Barras", w, h, fps, duration, palette, layers)


def _kinetic(w, h, fps, duration, phrases, palette) -> dict:
    layers = []
    slot = duration / max(1, len(phrases))
    size = max(48, w * (0.09 if h > w else 0.07))
    for index, phrase in enumerate(phrases):
        start = index * slot
        end = min(duration, start + slot + 0.12)
        layer = make_text(phrase[:24], phrase, w / 2, h / 2, start, end, size=size, tracking=size * 0.08, fill=palette["fg"], font="display")
        fade = min(0.22, slot * 0.3)
        layer["transform"]["opacity"] = kf([
            (start, 0),
            (start + fade, 100),
            (max(start + fade, end - fade), 100),
            (end, 0),
        ], "easeInOut")
        layer["transform"]["y"] = kf([(start, h / 2 + size * 0.18), (start + fade * 1.4, h / 2)], "easeOut")
        layers.append(layer)
    return _project("Secuencia", w, h, fps, duration, palette, layers)


def _targets(project: dict, selected_id: str | None, low: str) -> list:
    layers = project.get("layers") or []
    if re.search(r"\b(todas|todos|todo)\b", low):
        return list(layers)
    selected = next((layer for layer in layers if layer.get("id") == selected_id), None)
    if re.search(r"\b(t[ií]tulo|texto|letras)\b", low):
        texts = [layer for layer in layers if layer.get("type") == "text"]
        return texts[:1] or ([selected] if selected else [])
    if re.search(r"\b(anillo|c[ií]rculo|aros)\b", low):
        return [layer for layer in layers if layer.get("type") == "shape" and (layer.get("shape") or {}).get("kind") in ("ring", "ellipse")]
    if selected:
        return [selected]
    texts = [layer for layer in layers if layer.get("type") == "text"]
    return texts[:1] or layers[:1]


def _remove_match(layer: dict, low: str) -> bool:
    name = (layer.get("name") or "").lower()
    kind = layer.get("type")
    shape = (layer.get("shape") or {}).get("kind")
    if re.search(r"\b(anillo|anillos|c[ií]rculo|c[ií]rculos|aros)\b", low):
        return shape == "ring" or "anillo" in name
    if re.search(r"\b(barra|barras)\b", low):
        return "barra" in name
    if re.search(r"\b(sombra)\b", low):
        layer["effects"] = [fx for fx in layer.get("effects") or [] if fx.get("type") != "shadow"]
        return False
    if re.search(r"\b(texto|t[ií]tulo)\b", low) and kind == "text":
        return True
    return False


def _grow(layer: dict, factor: float) -> None:
    if layer.get("type") == "text":
        layer["text"]["size"] = max(8, min(800, float(layer["text"]["size"]) * factor))
        return
    for axis in ("scaleX", "scaleY"):
        prop = layer["transform"][axis]
        if isinstance(prop, dict) and "keys" in prop:
            for key in prop["keys"]:
                key["v"] = float(key["v"]) * factor
        else:
            layer["transform"][axis] = float(prop) * factor


def _enter_y(layer: dict, delta: float) -> None:
    end = float(layer.get("in", 0)) + 0.7
    y = sample(layer["transform"]["y"], end)
    layer["transform"]["y"] = kf([(layer.get("in", 0), y + delta), (end, y)], "easeOut")
    if not isinstance(layer["transform"]["opacity"], dict):
        _fade(layer, float(layer.get("in", 0)), 0.45)


def _enter_x(layer: dict, delta: float) -> None:
    end = float(layer.get("in", 0)) + 0.7
    x = sample(layer["transform"]["x"], end)
    layer["transform"]["x"] = kf([(layer.get("in", 0), x + delta), (end, x)], "easeOut")
    if not isinstance(layer["transform"]["opacity"], dict):
        _fade(layer, float(layer.get("in", 0)), 0.45)


def _paint(layer: dict, color: str) -> None:
    if layer.get("type") == "text":
        layer["text"]["fill"] = color
    elif layer.get("type") == "shape":
        if layer["shape"].get("kind") == "ring":
            layer["shape"]["stroke"] = color
        else:
            layer["shape"]["fill"] = color
    elif layer.get("type") == "solid":
        layer["solid"]["color"] = color


def _word_color(word: str):
    for name, color, palette in COLOR_WORDS:
        if word.startswith(name):
            return color, palette
    return None, None


def _scale_time(project: dict, factor: float) -> None:
    project["duration"] = max(0.5, min(60.0, float(project["duration"]) * factor))

    def walk(node) -> None:
        if isinstance(node, dict):
            if isinstance(node.get("keys"), list):
                for key in node["keys"]:
                    key["t"] = float(key.get("t", 0)) * factor
            else:
                for value in node.values():
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for layer in project["layers"]:
        layer["in"] = float(layer.get("in", 0)) * factor
        layer["out"] = min(project["duration"], float(layer.get("out", project["duration"])) * factor)
        walk(layer["transform"])
        walk(layer.get("effects"))
