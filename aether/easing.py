"""Interpolación de fotogramas clave. Los valores estáticos son números."""

from __future__ import annotations


def ease_unit(u: float, kind: str) -> float:
    if u <= 0:
        return 0.0
    if u >= 1:
        return 1.0
    if kind == "easeIn":
        return u * u * u
    if kind == "easeOut":
        return 1 - (1 - u) ** 3
    if kind == "easeInOut":
        if u < 0.5:
            return 4 * u * u * u
        return 1 - ((-2 * u + 2) ** 3) / 2
    if kind == "backOut":
        c1 = 1.70158
        c3 = c1 + 1
        return 1 + c3 * (u - 1) ** 3 + c1 * (u - 1) ** 2
    return u


def sample(prop, time: float, default: float = 0.0) -> float:
    """Lee un valor estático o una curva en el segundo `time`."""
    if prop is None or isinstance(prop, bool):
        return float(default)
    if isinstance(prop, (int, float)):
        return float(prop)
    if isinstance(prop, dict):
        keys = prop.get("keys")
        if isinstance(keys, list) and keys:
            ordered = sorted(keys, key=lambda item: float(item.get("t", 0)))
            t = float(time)
            first = ordered[0]
            last = ordered[-1]
            if t <= float(first.get("t", 0)):
                return float(first.get("v", default))
            if t >= float(last.get("t", 0)):
                return float(last.get("v", default))
            for left, right in zip(ordered, ordered[1:]):
                t0 = float(left.get("t", 0))
                t1 = float(right.get("t", 0))
                if t0 <= t <= t1:
                    span = t1 - t0
                    unit = 0.0 if span <= 1e-8 else (t - t0) / span
                    kind = right.get("ease") or left.get("ease") or "linear"
                    mix = ease_unit(unit, str(kind))
                    v0 = float(left.get("v", default))
                    v1 = float(right.get("v", default))
                    return v0 + (v1 - v0) * mix
            return float(last.get("v", default))
    return float(default)


def key_at(prop, time: float, fps: float) -> bool:
    if not isinstance(prop, dict) or not isinstance(prop.get("keys"), list):
        return False
    tol = 0.49 / max(float(fps), 1.0)
    return any(abs(float(key.get("t", 0)) - float(time)) <= tol for key in prop["keys"])


def write_value(prop, time: float, value: float, fps: float, auto_key: bool, ease: str):
    """Escribe el valor en el playhead.

    Si la propiedad ya tiene curva y el playhead no está sobre un key,
    desplaza toda la curva para que el valor actual coincida.
    Con auto-key, crea el fotograma clave.
    """
    value = float(value)
    time = float(time)
    if not isinstance(prop, dict) or not isinstance(prop.get("keys"), list):
        return value
    tol = 0.49 / max(float(fps), 1.0)
    keys = prop["keys"]
    for key in keys:
        if abs(float(key.get("t", 0)) - time) <= tol:
            key["v"] = value
            return prop
    if auto_key:
        keys.append({"t": time, "v": value, "ease": ease or "easeOut"})
        keys.sort(key=lambda item: float(item.get("t", 0)))
        return prop
    current = sample(prop, time, value)
    delta = value - current
    for key in keys:
        key["v"] = float(key.get("v", 0)) + delta
    return prop


def toggle_key(prop, time: float, fps: float, ease: str):
    """Crea o quita el fotograma clave del playhead. Sin keys, vuelve a número."""
    time = float(time)
    if not isinstance(prop, dict) or not isinstance(prop.get("keys"), list):
        return {"keys": [{"t": time, "v": float(prop if isinstance(prop, (int, float)) and not isinstance(prop, bool) else 0), "ease": ease or "easeOut"}]}
    tol = 0.49 / max(float(fps), 1.0)
    keys = prop["keys"]
    for index, key in enumerate(list(keys)):
        if abs(float(key.get("t", 0)) - time) <= tol:
            current = sample(prop, time)
            keys.pop(index)
            if not keys:
                return current
            return prop
    keys.append({"t": time, "v": sample(prop, time), "ease": ease or "easeOut"})
    keys.sort(key=lambda item: float(item.get("t", 0)))
    return prop


def shift_keys(prop, source_time: float, dest_time: float, fps: float) -> None:
    if not isinstance(prop, dict) or not isinstance(prop.get("keys"), list):
        return
    tol = 0.49 / max(float(fps), 1.0)
    for key in prop["keys"]:
        if abs(float(key.get("t", 0)) - float(source_time)) <= tol:
            key["t"] = float(dest_time)
    prop["keys"].sort(key=lambda item: float(item.get("t", 0)))
