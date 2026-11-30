"""Dibuja una composición con QPainter. El visor y la exportación usan esta función."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTextBoundaryFinder
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)

from .easing import sample
from .motion import entrance, progress, letter_progress, normalize_motion
from .animated import gif_frame, clear_animation

_PIXMAPS: dict[str, QPixmap] = {}
_FAMILIES: dict[str, str] | None = None
_OPAQUE_CACHE: dict[str, bool] = {}


def _is_opaque_full_canvas_layer(layer: dict, comp: dict, time: float) -> bool:
    """Return True when the layer is opaque and completely covers the composition canvas."""
    if not layer_visible(layer, time):
        return False
    if layer.get("blend", "normal") != "normal" or layer.get("effects"):
        return False
    motion = layer.get("motion") or {}
    if motion.get("preset") not in (None, "", "none"):
        return False
    transform = layer.get("transform") or {}
    try:
        op = float(sample(transform.get("opacity", 100), time))
        if op < 99.99:
            return False
        rot = float(sample(transform.get("rotation", 0), time))
        if abs(rot) > 1e-4:
            return False
        ax = float(sample(transform.get("anchorX", 0), time))
        ay = float(sample(transform.get("anchorY", 0), time))
        if abs(ax) > 1e-4 or abs(ay) > 1e-4:
            return False
    except (TypeError, ValueError):
        return False

    ltype = layer.get("type")
    cw = float(comp["width"])
    ch = float(comp["height"])

    if ltype == "solid":
        return True

    if ltype == "image":
        idata = layer.get("image") or {}
        orig_w = float(idata.get("width") or 0)
        orig_h = float(idata.get("height") or 0)
        if orig_w <= 0 or orig_h <= 0:
            return False
        try:
            sx = float(sample(transform.get("scaleX", 100), time)) / 100.0
            sy = float(sample(transform.get("scaleY", 100), time)) / 100.0
            x = float(sample(transform.get("x", cw / 2), time))
            y = float(sample(transform.get("y", ch / 2), time))
        except (TypeError, ValueError):
            return False
        w = orig_w * sx
        h = orig_h * sy
        if (x - w / 2) > 0.5 or (x + w / 2) < cw - 0.5 or (y - h / 2) > 0.5 or (y + h / 2) < ch - 0.5:
            return False
        path = str(idata.get("path") or "")
        if not path:
            return False
        if path.lower().endswith((".jpg", ".jpeg")):
            return True
        cached = _OPAQUE_CACHE.get(path)
        if cached is not None:
            return cached
        if path.lower().endswith((".gif", ".webp")):
            frame = gif_frame(path, max(0.0, time - float(layer.get("in", 0))))
        else:
            pixmap = _PIXMAPS.get(path)
            if pixmap is None:
                pixmap = QPixmap(path)
                _PIXMAPS[path] = pixmap
            frame = pixmap.toImage() if pixmap is not None else QImage()
        if frame.isNull():
            return False
        if not frame.hasAlphaChannel():
            _OPAQUE_CACHE[path] = True
            return True
        fw, fh = frame.width(), frame.height()
        pts = [
            (0, 0), (fw - 1, 0), (0, fh - 1), (fw - 1, fh - 1),
            (fw // 2, 0), (0, fh // 2), (fw - 1, fh // 2), (fw // 2, fh - 1),
        ]
        is_op = all(((frame.pixel(px, py) >> 24) & 0xFF) == 255 for px, py in pts)
        _OPAQUE_CACHE[path] = is_op
        return is_op

    return False


def render_image(comp: dict, time: float, scale: float = 1.0) -> QImage:
    scale = max(0.05, min(float(scale), 2.0))
    width = max(2, int(round(comp["width"] * scale)))
    height = max(2, int(round(comp["height"] * scale)))
    # A full-canvas image is the common case for long ambient videos.  During
    # the stretches without titles or callouts it is already the final frame,
    # so allocating another 4K image and painting all 8.3 million pixels again
    # only wastes CPU and memory bandwidth.  Keep the editor path unchanged and
    # use this shortcut only for full-resolution export frames.
    base, upper_layers = _opaque_full_canvas_base(comp, time, scale)
    if base is not None:
        if base.format() != QImage.Format.Format_ARGB32_Premultiplied:
            base = base.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        if not upper_layers:
            return base
        image = base.copy()
        painter = QPainter(image)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            for layer in upper_layers:
                paint_layer(painter, layer, time)
        finally:
            painter.end()
        return image
    visible = [layer for layer in reversed(comp.get("layers") or []) if layer_visible(layer, time)]
    needs_bg = not (visible and _is_opaque_full_canvas_layer(visible[0], comp, time))
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    if needs_bg:
        image.fill(QColor(comp.get("background") or "#000000"))
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.scale(scale, scale)
        paint_comp(painter, comp, time, visible=visible, needs_bg=needs_bg)
    finally:
        painter.end()
    return image


def _opaque_full_canvas_base(comp: dict, time: float, scale: float) -> tuple[QImage | None, list[dict]]:
    """Return an already-composited opaque background image when it is safe."""
    if abs(scale - 1.0) > 1e-9:
        return None, []
    visible = [layer for layer in reversed(comp.get("layers") or []) if layer_visible(layer, time)]
    if not visible:
        return None, []
    layer = visible[0]
    if layer.get("type") != "image" or layer.get("blend", "normal") != "normal":
        return None, []
    if layer.get("effects"):
        return None, []
    motion = layer.get("motion") or {}
    if motion.get("preset") not in (None, "", "none"):
        return None, []
    image_data = layer.get("image") or {}
    if abs(float(image_data.get("width") or 0) - float(comp["width"])) > 0.01:
        return None, []
    if abs(float(image_data.get("height") or 0) - float(comp["height"])) > 0.01:
        return None, []
    transform = layer.get("transform") or {}
    expected = {
        "x": float(comp["width"]) / 2,
        "y": float(comp["height"]) / 2,
        "scaleX": 100.0,
        "scaleY": 100.0,
        "rotation": 0.0,
        "opacity": 100.0,
        "anchorX": 0.0,
        "anchorY": 0.0,
    }
    for name, value in expected.items():
        actual = transform.get(name)
        if isinstance(actual, dict):
            return None, []
        try:
            if abs(float(actual) - value) > 1e-6:
                return None, []
        except (TypeError, ValueError):
            return None, []
    path = str(image_data.get("path") or "")
    if not path:
        return None, []
    if path.lower().endswith((".gif", ".webp")):
        frame = gif_frame(path, max(0.0, time - float(layer.get("in", 0))))
    else:
        pixmap = _PIXMAPS.get(path)
        if pixmap is None:
            pixmap = QPixmap(path)
            _PIXMAPS[path] = pixmap
        frame = pixmap.toImage() if pixmap is not None else QImage()
    if frame.isNull() or frame.width() != int(comp["width"]) or frame.height() != int(comp["height"]):
        return None, []
    # Transparent sources still need the composition background and vignette.
    if frame.hasAlphaChannel():
        return None, []
    return frame, visible[1:]


def paint_comp(
    painter: QPainter,
    comp: dict,
    time: float,
    visible: list[dict] | None = None,
    needs_bg: bool | None = None,
) -> None:
    width = float(comp["width"])
    height = float(comp["height"])
    if visible is None:
        visible = [layer for layer in reversed(comp.get("layers") or []) if layer_visible(layer, time)]
    if needs_bg is None:
        needs_bg = not (visible and _is_opaque_full_canvas_layer(visible[0], comp, time))
    if needs_bg:
        top = QColor(comp.get("backgroundTop") or comp.get("background") or "#101018")
        bottom = QColor(comp.get("background") or "#05070e")
        gradient = QLinearGradient(0, 0, 0, height)
        gradient.setColorAt(0, top)
        gradient.setColorAt(1, bottom)
        painter.fillRect(QRectF(0, 0, width, height), gradient)
        if comp.get("vignette", True):
            radial = QRadialGradient(width / 2, height / 2, max(width, height) * 0.72)
            radial.setColorAt(0, QColor(0, 0, 0, 0))
            radial.setColorAt(0.55, QColor(0, 0, 0, 0))
            radial.setColorAt(1, QColor(0, 0, 0, 150))
            painter.fillRect(QRectF(0, 0, width, height), radial)
    for layer in visible:
        paint_layer(painter, layer, time)


def layer_visible(layer: dict, time: float) -> bool:
    if not layer.get("visible", True):
        return False
    if time < float(layer.get("in", 0)) - 1e-4:
        return False
    if time >= float(layer.get("out", 10**6)) - 1e-4:
        return False
    return True


def paint_layer(painter: QPainter, layer: dict, time: float) -> None:
    transform = layer["transform"]
    x = sample(transform["x"], time)
    y = sample(transform["y"], time)
    sx = sample(transform["scaleX"], time) / 100.0
    sy = sample(transform["scaleY"], time) / 100.0
    rotation = sample(transform["rotation"], time)
    opacity = max(0.0, min(1.0, sample(transform["opacity"], time) / 100.0))
    ax = sample(transform["anchorX"], time)
    ay = sample(transform["anchorY"], time)
    if abs(sx) < 1e-4 or abs(sy) < 1e-4 or opacity <= 0:
        return
    dx, dy, entrance_scale, alpha = entrance(layer, time)
    if alpha <= 0:
        return
    painter.save()
    painter.setOpacity(opacity * alpha)
    painter.setCompositionMode(_blend(layer.get("blend")))
    painter.translate(x, y)
    painter.rotate(rotation)
    painter.scale(sx, sy)
    painter.translate(dx, dy)
    painter.scale(entrance_scale, entrance_scale)
    painter.translate(-ax, -ay)
    effects = layer.get("effects") or []
    if effects:
        _paint_with_effects(painter, layer, effects, time)
    else:
        draw_content(painter, layer, time=time)
    painter.restore()


def draw_content(painter: QPainter, layer: dict, fill_override: str | None = None, time: float = 0.0) -> None:
    kind = layer.get("type")
    if kind == "text":
        _draw_text(painter, layer, fill_override, time)
    elif kind == "shape":
        _draw_shape(painter, layer, fill_override)
    elif kind == "solid":
        _draw_solid(painter, layer, fill_override)
    elif kind == "image":
        _draw_image(painter, layer, time)


def content_rect(layer: dict) -> QRectF:
    kind = layer.get("type")
    if kind == "audio":
        return QRectF(0, 0, 0, 0)
    if kind == "text":
        font = _font(layer["text"])
        metrics = painter_metrics(font)
        text = layer["text"].get("content") or ""
        width = max(8.0, metrics.horizontalAdvance(text))
        height = max(8.0, metrics.height())
        align = layer["text"].get("align") or "center"
        if align == "left":
            return QRectF(0, -height / 2, width, height)
        if align == "right":
            return QRectF(-width, -height / 2, width, height)
        return QRectF(-width / 2, -height / 2, width, height)
    if kind == "shape":
        shape = layer["shape"]
        return QRectF(-shape["width"] / 2, -shape["height"] / 2, shape["width"], shape["height"])
    if kind == "solid":
        solid = layer["solid"]
        return QRectF(-solid["width"] / 2, -solid["height"] / 2, solid["width"], solid["height"])
    image = layer.get("image") or {}
    return QRectF(-float(image.get("width") or 10) / 2, -float(image.get("height") or 10) / 2, float(image.get("width") or 10), float(image.get("height") or 10))


def screen_point(layer: dict, time: float, px: float, py: float) -> tuple[float, float]:
    """Pasa un punto del espacio de la capa al de la composición."""
    transform = layer["transform"]
    sx = sample(transform["scaleX"], time) / 100.0
    sy = sample(transform["scaleY"], time) / 100.0
    rotation = math.radians(sample(transform["rotation"], time))
    ax = sample(transform["anchorX"], time)
    ay = sample(transform["anchorY"], time)
    dx,dy,scale,_alpha = entrance(layer,time)
    local_x = ((px - ax)*scale+dx) * sx
    local_y = ((py - ay)*scale+dy) * sy
    cos_r = math.cos(rotation)
    sin_r = math.sin(rotation)
    return (
        sample(transform["x"], time) + local_x * cos_r - local_y * sin_r,
        sample(transform["y"], time) + local_x * sin_r + local_y * cos_r,
    )


def hit_content(layer: dict, time: float, comp_x: float, comp_y: float) -> bool:
    if layer.get("type") == "audio":
        return False
    if not layer_visible(layer, time) or layer.get("locked"):
        return False
    if sample(layer["transform"]["opacity"], time) < 8:
        return False
    if entrance(layer,time)[3] < .05:
        return False
    # El brillo de fondo no debe robar el arrastre.
    if layer.get("blend") == "screen" and any(effect.get("type") == "blur" for effect in layer.get("effects") or []):
        return False
    local_x, local_y = _to_content(layer, time, comp_x, comp_y)
    rect = content_rect(layer).adjusted(-8, -8, 8, 8)
    if not rect.contains(local_x, local_y):
        return False
    if layer.get('type') == 'image':
        path=layer['image'].get('path','')
        if path.lower().endswith(('.gif','.webp')):
            image=gif_frame(path,max(0,time-layer.get('in',0)))
        else:
            pixmap=_PIXMAPS.get(path)
            if pixmap is None:
                pixmap=QPixmap(path);_PIXMAPS[path]=pixmap
            image=pixmap.toImage()
        bounds=content_rect(layer)
        if not image.isNull():
            ix=int((local_x-bounds.left())/bounds.width()*image.width())
            iy=int((local_y-bounds.top())/bounds.height()*image.height())
            return 0 <= ix < image.width() and 0 <= iy < image.height() and image.pixelColor(ix,iy).alpha()>24
    return True


def tight_bytes(image: QImage) -> bytes:
    converted = image.convertToFormat(QImage.Format.Format_RGB888)
    width = converted.width()
    height = converted.height()
    stride = converted.bytesPerLine()
    raw = memoryview(converted.bits())
    row = width * 3
    if stride == row:
        return bytes(raw[: height * stride])
    out = bytearray(row * height)
    for y in range(height):
        out[y * row:(y + 1) * row] = raw[y * stride:y * stride + row]
    return bytes(out)


def painter_metrics(font: QFont):
    from PySide6.QtGui import QFontMetricsF
    return QFontMetricsF(font)


def _to_content(layer: dict, time: float, comp_x: float, comp_y: float) -> tuple[float, float]:
    transform = layer["transform"]
    sx = sample(transform["scaleX"], time) / 100.0
    sy = sample(transform["scaleY"], time) / 100.0
    if abs(sx) < 1e-4 or abs(sy) < 1e-4:
        return 0.0, 0.0
    rotation = math.radians(sample(transform["rotation"], time))
    dx = comp_x - sample(transform["x"], time)
    dy = comp_y - sample(transform["y"], time)
    cos_r = math.cos(-rotation)
    sin_r = math.sin(-rotation)
    rx = dx * cos_r - dy * sin_r
    ry = dx * sin_r + dy * cos_r
    dx,dy,scale,_alpha=entrance(layer,time)
    return (rx/sx-dx)/scale+sample(transform["anchorX"],time), (ry/sy-dy)/scale+sample(transform["anchorY"],time)


def _blend(name: str):
    modes = {
        "screen": QPainter.CompositionMode.CompositionMode_Screen,
        "multiply": QPainter.CompositionMode.CompositionMode_Multiply,
        "add": QPainter.CompositionMode.CompositionMode_Plus,
    }
    return modes.get(name, QPainter.CompositionMode.CompositionMode_SourceOver)


def _families() -> dict[str, str]:
    global _FAMILIES
    if _FAMILIES is not None:
        return _FAMILIES
    database = QFontDatabase()
    have = set(database.families())
    prefs = {
        "display": ["DIN Alternate", "Arial Narrow", "Impact", "Arial"],
        "condensed": ["Arial Narrow", "DIN Condensed", "DIN Alternate", "Arial"],
        "sans": ["Arial", "Helvetica", "Helvetica Neue"],
    }
    chosen = {}
    for key, names in prefs.items():
        chosen[key] = next((name for name in names if name in have), next(iter(have), "Arial"))
    _FAMILIES = chosen
    return chosen


def _font(text: dict) -> QFont:
    family = _families().get(text.get("font") or "sans", "Arial")
    font = QFont(family)
    font.setPixelSize(max(1, int(round(float(text.get("size") or 48)))))
    font.setBold(int(text.get("weight") or 400) >= 650)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, float(text.get("tracking") or 0))
    return font


def _draw_text(painter: QPainter, layer: dict, fill_override: str | None, time: float = 0.) -> None:
    text = layer["text"]
    content = text.get("content") or ""
    font = _font(text)
    painter.setFont(font)
    metrics = painter_metrics(font)
    width = metrics.horizontalAdvance(content)
    baseline = (metrics.ascent() - metrics.descent()) / 2
    align = text.get("align") or "center"
    if align == "left":
        origin = 0.0
    elif align == "right":
        origin = -width
    else:
        origin = -width / 2
    color = QColor(fill_override or text.get("fill") or "#ffffff")
    painter.setPen(color)
    kind = normalize_motion(layer.get("motion"))["preset"]
    u = progress(layer, time)
    if kind not in ("letters", "typewriter") or u >= 1:
        painter.drawText(QPointF(origin, baseline), content)
        return
    # Qt's boundaries preserve accented letters, emoji and joined characters.
    finder = QTextBoundaryFinder(QTextBoundaryFinder.BoundaryType.Grapheme, content)
    # Boundary offsets use UTF-16, unlike Python string indices.
    encoded = content.encode("utf-16-le")
    clusters = []
    start = 0
    while True:
        end = finder.toNextBoundary()
        if end < 0:
            break
        clusters.append(encoded[start*2:end*2].decode("utf-16-le"))
        start = end
    if kind == "typewriter":
        visible = "".join(clusters[:int(len(clusters)*u)])
        painter.save()
        painter.setClipRect(QRectF(origin, -metrics.height(), metrics.horizontalAdvance(visible), metrics.height()*2), Qt.ClipOperation.IntersectClip)
        painter.drawText(QPointF(origin, baseline), content)
        painter.restore()
        return
    prefix = ""
    parent_opacity = painter.opacity()
    for index, cluster in enumerate(clusters):
        amount = letter_progress(u, index, len(clusters))
        if amount > 0:
            painter.save()
            painter.setOpacity(parent_opacity * amount)
            painter.drawText(QPointF(origin + metrics.horizontalAdvance(prefix), baseline + 16*(1-amount)), cluster)
            painter.restore()
        prefix += cluster


def _draw_shape(painter: QPainter, layer: dict, fill_override: str | None) -> None:
    shape = layer["shape"]
    rect = QRectF(-shape["width"] / 2, -shape["height"] / 2, shape["width"], shape["height"])
    path = QPainterPath()
    kind = shape.get("kind")
    if kind in ("ellipse", "ring"):
        path.addEllipse(rect)
    else:
        radius = min(float(shape.get("radius") or 0), min(rect.width(), rect.height()) / 2)
        path.addRoundedRect(rect, radius, radius)
    fill = "none" if kind == "ring" else (fill_override or shape.get("fill") or "none")
    stroke = shape.get("stroke") or "none"
    width = float(shape.get("strokeWidth") or 0)
    if fill and fill != "none":
        painter.fillPath(path, QColor(fill))
    if stroke and stroke != "none" and width > 0:
        pen = QPen(QColor(stroke))
        pen.setWidthF(width)
        pen.setCosmetic(False)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)


def _draw_solid(painter: QPainter, layer: dict, fill_override: str | None) -> None:
    solid = layer["solid"]
    rect = QRectF(-solid["width"] / 2, -solid["height"] / 2, solid["width"], solid["height"])
    painter.fillRect(rect, QColor(fill_override or solid.get("color") or "#111111"))


def _draw_image(painter: QPainter, layer: dict, time: float = 0.0) -> None:
    image = layer.get("image") or {}
    path = image.get("path") or ""
    if str(path).lower().endswith((".gif", ".webp")):
        frame = gif_frame(path, max(0.0, time - float(layer.get("in", 0))))
        if not frame.isNull():
            painter.drawImage(content_rect(layer), frame)
            return
    pixmap = _PIXMAPS.get(path)
    if pixmap is None and path:
        pixmap = QPixmap(path)
        _PIXMAPS[path] = pixmap
    if pixmap is None or pixmap.isNull():
        painter.fillRect(content_rect(layer), QColor("#333333"))
        return
    rect = QRectF(-image["width"] / 2, -image["height"] / 2, image["width"], image["height"])
    painter.drawPixmap(rect, pixmap, QRectF(0, 0, pixmap.width(), pixmap.height()))


def _paint_with_effects(painter: QPainter, layer: dict, effects: list, time: float = 0.0) -> None:
    rect = content_rect(layer)
    pad = 36
    for effect in effects:
        pad = max(pad, int(effect.get("amount") or effect.get("blur") or 0) * 3 + 24)
        pad = max(pad, int(abs(effect.get("x") or 0) + abs(effect.get("y") or 0) + (effect.get("blur") or 0)) + 8)
    left = int(math.floor(rect.left())) - pad
    top = int(math.floor(rect.top())) - pad
    width = max(2, int(math.ceil(rect.width())) + pad * 2)
    height = max(2, int(math.ceil(rect.height())) + pad * 2)
    plate = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    plate.fill(0)
    local = QPainter(plate)
    try:
        local.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        local.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        local.translate(-left, -top)
        draw_content(local, layer, time=time)
    finally:
        local.end()

    shadow = next((item for item in effects if item.get("type") == "shadow"), None)
    glow = next((item for item in effects if item.get("type") == "glow"), None)
    blur = next((item for item in effects if item.get("type") == "blur"), None)
    if shadow:
        tinted = _tint(plate, shadow.get("color") or "#000000", float(shadow.get("opacity") or 0.5))
        tinted = _soften(tinted, float(shadow.get("blur") or 12))
        painter.drawImage(QPointF(left + float(shadow.get("x") or 0), top + float(shadow.get("y") or 0)), tinted)
    if glow:
        tinted = _tint(plate, glow.get("color") or "#6ea8ff", float(glow.get("opacity") or 0.8))
        tinted = _soften(tinted, float(glow.get("amount") or 16))
        painter.save()
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        painter.drawImage(QPointF(left, top), tinted)
        painter.restore()
    sharp = _soften(plate, float(blur.get("amount") or 0)) if blur else plate
    painter.drawImage(QPointF(left, top), sharp)


def _tint(image: QImage, color: str, opacity: float) -> QImage:
    tinted = QImage(image)
    painter = QPainter(tinted)
    try:
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        qcolor = QColor(color)
        qcolor.setAlpha(max(0, min(255, int(255 * opacity))))
        painter.fillRect(tinted.rect(), qcolor)
    finally:
        painter.end()
    return tinted


def _soften(image: QImage, amount: float) -> QImage:
    if amount < 0.8:
        return image
    factor = max(2, int(amount / 2))
    small_w = max(1, image.width() // factor)
    small_h = max(1, image.height() // factor)
    small = image.scaled(small_w, small_h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return small.scaled(image.width(), image.height(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def clear_pixmap(path: str | None = None) -> None:
    clear_animation(path)
    if path is None:
        _PIXMAPS.clear()
        _OPAQUE_CACHE.clear()
    else:
        _PIXMAPS.pop(path, None)
        _OPAQUE_CACHE.pop(path, None)
