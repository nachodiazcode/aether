"""Proyecto de composición. JSON plano, sin dependencia de Qt."""

from __future__ import annotations

import copy
import json
import secrets
from typing import Any

from .easing import sample
from .motion import normalize_motion

TRANSFORM_FIELDS = ("x", "y", "scaleX", "scaleY", "rotation", "opacity", "anchorX", "anchorY")
BLENDS = ("normal", "screen", "multiply", "add")
LAYER_TYPES = ("text", "shape", "solid", "image", "audio")
SHAPE_KINDS = ("rect", "ellipse", "ring")
FONTS = ("display", "sans", "condensed")
ALIGNS = ("center", "left", "right")
EASES = ("linear", "easeIn", "easeOut", "easeInOut", "backOut")


def new_id() -> str:
    return secrets.token_hex(4)


def kf(pairs, ease: str = "easeOut") -> dict:
    kind = ease if ease in EASES else "easeOut"
    return {"keys": [{"t": float(t), "v": float(v), "ease": kind} for t, v in pairs]}


def _num(value, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return float(default)
    if number != number or number in (float("inf"), float("-inf")):
        return float(default)
    return number


def _color(value, default: str) -> str:
    if not isinstance(value, str):
        return default
    text = value.strip().lower()
    if text in ("none", "transparent", ""):
        return "none"
    if len(text) == 4 and text[0] == "#":
        text = "#" + "".join(ch * 2 for ch in text[1:])
    if len(text) == 7 and text[0] == "#" and all(ch in "0123456789abcdef" for ch in text[1:]):
        return text
    if len(text) == 9 and text[0] == "#" and all(ch in "0123456789abcdef" for ch in text[1:]):
        return text
    return default


def _prop(value, default: float):
    if isinstance(value, bool) or value is None:
        return float(default)
    if isinstance(value, (int, float)):
        return _num(value, default)
    if isinstance(value, dict) and isinstance(value.get("keys"), list):
        keys = []
        for item in value["keys"][:48]:
            if not isinstance(item, dict):
                continue
            ease = item.get("ease") if item.get("ease") in EASES else "easeOut"
            keys.append({"t": _num(item.get("t"), 0), "v": _num(item.get("v"), default), "ease": ease})
        keys.sort(key=lambda item: item["t"])
        if keys:
            return {"keys": keys}
    return float(default)


def _base_layer(raw: dict, comp_w: float, comp_h: float, duration: float) -> dict | None:
    if not isinstance(raw, dict):
        return None
    kind = raw.get("type")
    if kind not in LAYER_TYPES:
        return None
    transform_in = raw.get("transform") if isinstance(raw.get("transform"), dict) else {}
    defaults = {
        "x": comp_w / 2,
        "y": comp_h / 2,
        "scaleX": 100,
        "scaleY": 100,
        "rotation": 0,
        "opacity": 100,
        "anchorX": 0,
        "anchorY": 0,
    }
    transform = {name: _prop(transform_in.get(name), defaults[name]) for name in TRANSFORM_FIELDS}
    layer = {
        "id": str(raw.get("id") or new_id())[:16],
        "name": str(raw.get("name") or kind)[:80],
        "type": kind,
        "in": max(0.0, min(duration, _num(raw.get("in"), 0))),
        "out": max(0.05, min(duration, _num(raw.get("out"), duration))),
        "visible": bool(raw.get("visible", True)),
        "locked": bool(raw.get("locked", False)),
        "blend": raw.get("blend") if raw.get("blend") in BLENDS else "normal",
        "transform": transform,
        "effects": _effects(raw.get("effects")),
        "motion": normalize_motion(raw.get("motion")),
    }
    if layer["out"] <= layer["in"]:
        layer["out"] = min(duration, layer["in"] + 0.1)
    if kind == "text":
        src = raw.get("text") if isinstance(raw.get("text"), dict) else {}
        layer["text"] = {
            "content": str(src.get("content") or "Texto")[:240],
            "size": min(800.0, max(8.0, _num(src.get("size"), 72))),
            "weight": 800 if _num(src.get("weight"), 700) >= 650 else 400,
            "tracking": min(200.0, max(-20.0, _num(src.get("tracking"), 0))),
            "fill": _color(src.get("fill"), "#ffffff"),
            "align": src.get("align") if src.get("align") in ALIGNS else "center",
            "font": src.get("font") if src.get("font") in FONTS else "sans",
        }
    elif kind == "shape":
        src = raw.get("shape") if isinstance(raw.get("shape"), dict) else {}
        layer["shape"] = {
            "kind": src.get("kind") if src.get("kind") in SHAPE_KINDS else "rect",
            "width": min(8000.0, max(1.0, _num(src.get("width"), 200))),
            "height": min(8000.0, max(1.0, _num(src.get("height"), 200))),
            "fill": _color(src.get("fill"), "#ffffff"),
            "stroke": _color(src.get("stroke"), "none"),
            "strokeWidth": min(200.0, max(0.0, _num(src.get("strokeWidth"), 0))),
            "radius": min(2000.0, max(0.0, _num(src.get("radius"), 0))),
        }
    elif kind == "solid":
        src = raw.get("solid") if isinstance(raw.get("solid"), dict) else {}
        layer["solid"] = {
            "color": _color(src.get("color"), "#111111"),
            "width": min(8000.0, max(1.0, _num(src.get("width"), comp_w))),
            "height": min(8000.0, max(1.0, _num(src.get("height"), comp_h))),
        }
    elif kind == "image":
        src = raw.get("image") if isinstance(raw.get("image"), dict) else {}
        layer["image"] = {
            "path": str(src.get("path") or "")[:500],
            "width": min(8000.0, max(1.0, _num(src.get("width"), 400))),
            "height": min(8000.0, max(1.0, _num(src.get("height"), 300))),
        }
    elif kind == "audio":
        src = raw.get("audio") if isinstance(raw.get("audio"), dict) else {}
        layer["audio"] = {
            "path": str(src.get("path") or raw.get("path") or "")[:500],
            "volume": min(2.0, max(0.0, _num(src.get("volume"), 1.0))),
            "muted": bool(src.get("muted", False)),
            "duration": max(0.0, _num(src.get("duration"), 0.0)),
        }
    return layer


def _effects(raw) -> list:
    if not isinstance(raw, list):
        return []
    cleaned = []
    for item in raw[:8]:
        if not isinstance(item, dict):
            continue
        kind = item.get("type")
        if kind == "blur":
            cleaned.append({"type": "blur", "amount": min(80.0, max(0.0, _num(item.get("amount"), 8)))})
        elif kind == "shadow":
            cleaned.append({
                "type": "shadow",
                "x": _num(item.get("x"), 0),
                "y": _num(item.get("y"), 12),
                "blur": min(80.0, max(0.0, _num(item.get("blur"), 16))),
                "color": _color(item.get("color"), "#000000"),
                "opacity": min(1.0, max(0.0, _num(item.get("opacity"), 0.45))),
            })
        elif kind == "glow":
            cleaned.append({
                "type": "glow",
                "amount": min(80.0, max(0.0, _num(item.get("amount"), 16))),
                "color": _color(item.get("color"), "#6ea8ff"),
                "opacity": min(1.0, max(0.0, _num(item.get("opacity"), 0.75))),
            })
    return cleaned


def _audio_path(value: Any) -> str:
    text = str(value or "").strip()
    if not text or len(text) > 500:
        return ""
    if any(ord(char) < 32 for char in text):
        return ""
    return text


def sanitize(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("El proyecto no es un objeto JSON.")
    width = int(min(3840, max(160, round(_num(raw.get("width"), 1920)))))
    height = int(min(3840, max(160, round(_num(raw.get("height"), 1080)))))
    fps = int(min(60, max(12, round(_num(raw.get("fps"), 30)))))
    duration = min(3600.0, max(0.4, _num(raw.get("duration"), 5)))
    layers = []
    seen = set()
    for item in (raw.get("layers") or [])[:60]:
        layer = _base_layer(item, width, height, duration)
        if layer is None:
            continue
        while layer["id"] in seen:
            layer["id"] = new_id()
        seen.add(layer["id"])
        layers.append(layer)
    return {
        "version": 1,
        "name": str(raw.get("name") or "Composición")[:80],
        "width": width,
        "height": height,
        "fps": fps,
        "duration": duration,
        "background": _color(raw.get("background"), "#05070e"),
        "backgroundTop": _color(raw.get("backgroundTop"), "#10182c"),
        "vignette": bool(raw.get("vignette", True)),
        "audio": _audio_path(raw.get("audio")),
        "layers": layers,
    }


def blank_project(name: str = "Composición") -> dict:
    project = sanitize({
        "name": name,
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "duration": 5,
        "background": "#07080c",
        "backgroundTop": "#12141a",
        "layers": [],
    })
    project["layers"].append(make_text("Título", "TÍTULO", 960, 500, 0, 5, size=96, tracking=12, fill="#f4f7fb", font="display"))
    return project


def make_text(name, content, x, y, inn, out, size=72, tracking=0, fill="#ffffff", font="display", align="center", weight=800) -> dict:
    layer = {
        "id": new_id(),
        "name": name,
        "type": "text",
        "in": inn,
        "out": out,
        "visible": True,
        "locked": False,
        "blend": "normal",
        "transform": {
            "x": float(x), "y": float(y),
            "scaleX": 100.0, "scaleY": 100.0,
            "rotation": 0.0, "opacity": 100.0,
            "anchorX": 0.0, "anchorY": 0.0,
        },
        "effects": [],
        "text": {
            "content": content,
            "size": float(size),
            "weight": weight,
            "tracking": float(tracking),
            "fill": fill,
            "align": align,
            "font": font,
        },
    }
    return layer


def make_shape(name, kind, x, y, w, h, inn, out, fill="#ffffff", stroke="none", stroke_width=0, radius=0, blend="normal") -> dict:
    return {
        "id": new_id(),
        "name": name,
        "type": "shape",
        "in": inn,
        "out": out,
        "visible": True,
        "locked": False,
        "blend": blend,
        "transform": {
            "x": float(x), "y": float(y),
            "scaleX": 100.0, "scaleY": 100.0,
            "rotation": 0.0, "opacity": 100.0,
            "anchorX": 0.0, "anchorY": 0.0,
        },
        "effects": [],
        "shape": {
            "kind": kind,
            "width": float(w),
            "height": float(h),
            "fill": fill,
            "stroke": stroke,
            "strokeWidth": float(stroke_width),
            "radius": float(radius),
        },
    }


def make_solid(name, x, y, w, h, color, inn, out) -> dict:
    return {
        "id": new_id(),
        "name": name,
        "type": "solid",
        "in": inn,
        "out": out,
        "visible": True,
        "locked": False,
        "blend": "normal",
        "transform": {
            "x": float(x), "y": float(y),
            "scaleX": 100.0, "scaleY": 100.0,
            "rotation": 0.0, "opacity": 100.0,
            "anchorX": 0.0, "anchorY": 0.0,
        },
        "effects": [],
        "solid": {"color": color, "width": float(w), "height": float(h)},
    }


def make_image(name, path, x, y, w, h, inn, out) -> dict:
    return {
        "id": new_id(),
        "name": name,
        "type": "image",
        "in": inn,
        "out": out,
        "visible": True,
        "locked": False,
        "blend": "normal",
        "transform": {
            "x": float(x), "y": float(y),
            "scaleX": 100.0, "scaleY": 100.0,
            "rotation": 0.0, "opacity": 100.0,
            "anchorX": 0.0, "anchorY": 0.0,
        },
        "effects": [],
        "image": {"path": path, "width": float(w), "height": float(h)},
    }


def make_audio(name, path, inn, out, volume=1.0, duration=0.0) -> dict:
    return {
        "id": new_id(),
        "name": name,
        "type": "audio",
        "in": float(inn),
        "out": float(out),
        "visible": True,
        "locked": False,
        "blend": "normal",
        "transform": {
            "x": 0.0, "y": 0.0,
            "scaleX": 100.0, "scaleY": 100.0,
            "rotation": 0.0, "opacity": 100.0,
            "anchorX": 0.0, "anchorY": 0.0,
        },
        "effects": [],
        "audio": {
            "path": str(path),
            "volume": float(volume),
            "muted": False,
            "duration": float(duration),
        },
    }


def layer_by_id(project: dict, layer_id: str | None):
    if not layer_id:
        return None
    for layer in project.get("layers") or []:
        if layer.get("id") == layer_id:
            return layer
    return None


def content_size(layer: dict) -> tuple[float, float]:
    kind = layer.get("type")
    if kind == "audio":
        return 0.0, 0.0
    if kind == "text":
        text = layer.get("text") or {}
        content = str(text.get("content") or "")
        size = float(text.get("size") or 72)
        tracking = float(text.get("tracking") or 0)
        # Ancho aproximado para la lógica que no tiene Qt. El visor mide de verdad.
        width = max(size, len(content) * size * 0.62 + max(0, len(content) - 1) * tracking)
        return width, size * 1.15
    if kind == "shape":
        shape = layer.get("shape") or {}
        return float(shape.get("width") or 100), float(shape.get("height") or 100)
    if kind == "solid":
        solid = layer.get("solid") or {}
        return float(solid.get("width") or 100), float(solid.get("height") or 100)
    image = layer.get("image") or {}
    return float(image.get("width") or 100), float(image.get("height") or 100)


def timecode(time: float, fps: float) -> str:
    fps_i = max(1, int(round(fps)))
    frames = max(0, int(time * fps_i + 1e-4))
    ff = frames % fps_i
    total = frames // fps_i
    seconds = total % 60
    minutes = (total // 60) % 60
    hours = total // 3600
    return f"{hours}:{minutes:02d}:{seconds:02d}:{ff:02d}"


def frame_count(project: dict) -> int:
    return max(1, int(round(float(project["duration"]) * int(project["fps"]))))


def dumps(project: dict) -> str:
    return json.dumps(project, ensure_ascii=False, indent=2)


def loads(text: str) -> dict:
    return sanitize(json.loads(text))


def duplicate_layer(layer: dict) -> dict:
    copy_layer = copy.deepcopy(layer)
    copy_layer["id"] = new_id()
    copy_layer["name"] = (layer.get("name") or "Capa") + " copia"
    transform = copy_layer["transform"]
    transform["x"] = sample(transform["x"], 0) + 24
    transform["y"] = sample(transform["y"], 0) + 24
    return copy_layer
