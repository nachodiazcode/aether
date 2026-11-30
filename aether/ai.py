"""Elige Grok si hay clave y, si no, el director local."""

from __future__ import annotations

from . import grok
from .director import direct, edit_project


def engine_label() -> str:
    if grok.available():
        return "Grok"
    return "Director local"


def respond(prompt: str, mode: str, project: dict, selected_id: str | None = None) -> tuple[dict, str]:
    prompt = (prompt or "").strip()
    if not prompt:
        raise ValueError("Escribe qué quieres ver.")
    if grok.available():
        try:
            result = grok.generate(prompt, mode, project if mode == "edit" else None)
            who = "Grok"
            if mode == "edit":
                return result, f"{who} editó la composición."
            return result, f"{who} armó la composición."
        except Exception as exc:
            fallback = str(exc)
        local, note = _local(prompt, mode, project, selected_id)
        return local, f"Grok no respondió ({fallback}). {note}"
    return _local(prompt, mode, project, selected_id)


def _local(prompt: str, mode: str, project: dict, selected_id: str | None) -> tuple[dict, str]:
    if mode == "edit":
        return edit_project(prompt, project, selected_id)
    project = direct(prompt)
    return project, "Director local: composición nueva a partir de tu frase."
