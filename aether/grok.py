"""Grok vía la API de xAI. Solo se usa si existe XAI_API_KEY. La clave no sale del proceso."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

from .model import sanitize

API_URL = "https://api.x.ai/v1/responses"
MODEL = "grok-4.7"

SYSTEM = """Eres el director de un estudio de motion graphics. Respondes solo con un objeto JSON, sin markdown.
El usuario escribe en español o en inglés. El texto de las capas usa sus palabras, no las traduzcas.
La composición es para escritorio salvo que pida vertical, historia, reel o 1:1.
Esquema:
{
  "version": 1,
  "name": "nombre corto",
  "width": 1920,
  "height": 1080,
  "fps": 30,
  "duration": 5,
  "background": "#05070e",
  "backgroundTop": "#10182c",
  "vignette": true,
  "layers": [
    {
      "id": "t1",
      "name": "Título",
      "type": "text",
      "in": 0,
      "out": 5,
      "visible": true,
      "locked": false,
      "blend": "normal",
      "transform": {
        "x": 960, "y": 500,
        "scaleX": 100, "scaleY": 100,
        "rotation": 0,
        "opacity": {"keys": [{"t": 0, "v": 0, "ease": "easeOut"}, {"t": 0.6, "v": 100, "ease": "easeOut"}]},
        "anchorX": 0, "anchorY": 0
      },
      "effects": [],
      "text": {"content": "HOLA", "size": 120, "weight": 800, "tracking": 16, "fill": "#f4f7fb", "align": "center", "font": "display"}
    }
  ]
}
type puede ser text, shape, solid o image. No uses image.
shape: {"kind": "rect"|"ellipse"|"ring", "width", "height", "fill", "stroke", "strokeWidth", "radius"}.
fill o stroke pueden ser "none".
blend: normal, screen, multiply, add.
ease: linear, easeIn, easeOut, easeInOut, backOut.
Un número solo es un valor quieto. Una curva es {"keys":[{"t","v","ease"}]}.
La capa 0 es la de delante. Entre 4 y 10 capas. Anima entradas con opacity y posición o escala.
Mantén el texto dentro del cuadro. duration entre 1 y 20. Si te piden editar, devuelve el proyecto completo modificado.
"""


def available() -> bool:
    return bool(os.environ.get("XAI_API_KEY"))


def generate(prompt: str, mode: str, project: dict | None) -> dict:
    key = os.environ.get("XAI_API_KEY", "")
    if not key:
        raise RuntimeError("No hay XAI_API_KEY.")
    if mode == "edit" and project is not None:
        user = (
            "Edita esta composición según el pedido. Devuelve el proyecto completo.\n"
            f"Pedido: {prompt}\n"
            f"Proyecto:\n{json.dumps(project, ensure_ascii=False)}"
        )
    else:
        user = f"Crea la composición.\nPedido: {prompt}"
    body = json.dumps({
        "model": MODEL,
        "input": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user[:24000]},
        ],
    }).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"Grok respondió {exc.code}. {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"No pude llegar a Grok. {exc.reason}") from exc
    return sanitize(_parse_json(_text(payload)))


def _text(payload: dict) -> str:
    if isinstance(payload.get("output_text"), str) and payload["output_text"].strip():
        return payload["output_text"]
    chunks = []
    for item in payload.get("output") or []:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("text"):
                    chunks.append(str(part["text"]))
        elif isinstance(item.get("text"), str):
            chunks.append(item["text"])
    if chunks:
        return "\n".join(chunks)
    choices = payload.get("choices") or []
    if choices and isinstance(choices[0], dict):
        message = choices[0].get("message") or {}
        if message.get("content"):
            return str(message["content"])
    raise RuntimeError("Grok no devolvió texto.")


def _parse_json(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start < 0 or end <= start:
            raise RuntimeError("Grok no devolvió JSON.") from None
        data = json.loads(cleaned[start:end + 1])
    if not isinstance(data, dict):
        raise RuntimeError("Grok no devolvió un proyecto.")
    return data
