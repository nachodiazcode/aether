"""Time-based GIF/WebP decoding shared by preview and export, with bounded memory."""
from collections import OrderedDict

from PySide6.QtGui import QImage, QImageReader

# Keep only the current frame per source, never the entire decoded animation.
_READERS: OrderedDict = OrderedDict()


def clear_animation(path=None):
    if path is None:
        _READERS.clear()
    else:
        _READERS.pop(path, None)


def gif_frame(path: str, seconds: float) -> QImage:
    state = _READERS.get(path)
    if state is None:
        state = {"reader": QImageReader(path), "start": 0.0, "end": 0.0, "elapsed_ms": 0,
                 "total": None, "image": QImage()}
        _READERS[path] = state
        while len(_READERS) > 8:
            _READERS.popitem(last=False)
    _READERS.move_to_end(path)
    target = max(0.0, seconds)
    if state["total"]:
        target %= state["total"]
    if target < state["start"]:
        state.update(reader=QImageReader(path), start=0.0, end=0.0, elapsed_ms=0, image=QImage())
    while state["image"].isNull() or target >= state["end"]:
        reader = state["reader"]
        frame = reader.read()
        if frame.isNull():
            if state["end"] <= 0:
                return state["image"]
            state["total"] = state["end"]
            target %= state["total"]
            state.update(reader=QImageReader(path), start=0.0, end=0.0, elapsed_ms=0, image=QImage())
            continue
        state["start"] = state["end"]
        # WebP supports millisecond delays. A 20 ms floor slows 60 fps media
        # (16/17 ms frames) to 50 fps and moves its interaction cues out of sync.
        # Accumulate the source's integer milliseconds so the loop boundary
        # stays exact even after hundreds of frames.
        state["elapsed_ms"] += max(1, reader.nextImageDelay())
        state["end"] = state["elapsed_ms"] / 1000
        state["image"] = frame
    return state["image"]
