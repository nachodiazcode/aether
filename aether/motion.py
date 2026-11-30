"""Non-destructive entrance presets, evaluated relative to each layer's in point."""
from __future__ import annotations

import math
from .easing import ease_unit

PRESETS = (
    ('none', 'Sin animación', 'La capa aparece inmediatamente.'),
    ('fade', 'Desvanecer', 'Aparece suavemente, sin desplazarse.'),
    ('slide_up', 'Desde abajo', 'Sube con una desaceleración suave.'),
    ('slide_left', 'Desde un lado', 'Entra desde la izquierda y se detiene suavemente.'),
    ('zoom', 'Acercamiento', 'Crece ligeramente mientras aparece.'),
    ('bounce', 'Rebote suave', 'Entra con un pequeño rebote.'),
    ('typewriter', 'Escritura', 'Revela el texto letra por letra.'),
    ('letters', 'Letras en cascada', 'Cada letra sube y aparece por separado.'),
)
KINDS = {key for key, _, _ in PRESETS}


def normalize_motion(raw):
    raw = raw if isinstance(raw, dict) else {}
    def number(key, default, low, high):
        try:
            value = float(raw.get(key, default))
        except (ValueError, TypeError):
            value = default
        return max(low, min(high, value)) if math.isfinite(value) else default
    return {'preset': raw.get('preset') if raw.get('preset') in KINDS else 'none',
            'duration': number('duration', 1.2, .1, 10),
            'delay': number('delay', 0, 0, 60)}


def progress(layer, time):
    motion = normalize_motion(layer.get('motion'))
    return max(0., min(1., (time-float(layer.get('in', 0))-motion['delay'])/motion['duration']))


def entrance(layer, time):
    """Additional local translation, scale and opacity; never modifies keyframes."""
    kind = normalize_motion(layer.get('motion'))['preset']
    u = progress(layer, time)
    if kind == 'none':
        return 0., 0., 1., 1.
    e = ease_unit(u, 'easeOut')
    dx = -40*(1-e) if kind == 'slide_left' else 0.
    dy = 32*(1-e) if kind == 'slide_up' else 0.
    scale = .9+.1*e if kind == 'zoom' else 1.
    if kind == 'bounce':
        scale = .88+.12*ease_unit(u, 'backOut')
        dy = 20*(1-ease_unit(u, 'backOut'))
    # Per-letter presets manage opacity while drawing text; other layers fade.
    alpha = 1. if kind in ('letters','typewriter') and layer.get('type') == 'text' else e
    return dx, dy, scale, alpha


def letter_progress(u, index, count):
    start = .65*index/max(1, count-1)
    return ease_unit(max(0., min(1., (u-start)/.35)), 'easeOut')
