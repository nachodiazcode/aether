"""Rutas del proyecto y carga opcional de XAI_API_KEY desde .env."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent

if getattr(sys, "frozen", False):
    DATA = Path.home() / "Library" / "Application Support" / "Aether"
else:
    DATA = ROOT / "data"

MEDIA = DATA / "media"
EXPORTS = DATA / "exports"


def ensure_dirs() -> None:
    MEDIA.mkdir(parents=True, exist_ok=True)
    EXPORTS.mkdir(parents=True, exist_ok=True)
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled_data = Path(sys._MEIPASS) / "data"
        if bundled_data.is_dir():
            bundled_projects = bundled_data / "projects"
            target_projects = DATA / "projects"
            if bundled_projects.is_dir() and not target_projects.exists():
                shutil.copytree(bundled_projects, target_projects)
            bundled_media = bundled_data / "media"
            if bundled_media.is_dir():
                for item in bundled_media.iterdir():
                    dest = MEDIA / item.name
                    if not dest.exists():
                        if item.is_dir():
                            shutil.copytree(item, dest)
                        else:
                            shutil.copy2(item, dest)
            for json_file in bundled_data.glob("*.json"):
                dest = DATA / json_file.name
                if not dest.exists():
                    shutil.copy2(json_file, dest)


def load_env() -> None:
    candidates = [
        ROOT / ".env",
        DATA / ".env",
        Path.home() / ".aether.env",
        Path.home() / ".env",
    ]
    for env_path in candidates:
        if not env_path.is_file():
            continue
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value

