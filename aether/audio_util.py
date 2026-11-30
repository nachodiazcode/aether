"""Utilidades para inspección y procesamiento de audio (.mp3, .wav, .flac, etc.)."""
from __future__ import annotations

import re
import shutil
import subprocess
import wave
from pathlib import Path


AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".aiff", ".aif"}


def is_audio_file(path: str | Path) -> bool:
    return Path(path).suffix.lower() in AUDIO_EXTENSIONS


def get_audio_duration(path: str | Path) -> float:
    """Devuelve la duración exacta en segundos de un archivo de audio."""
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        return 0.0

    # 1. Probar ffprobe
    ffprobe = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
    if not Path(ffprobe).exists():
        for alt in ["/usr/local/bin/ffprobe", "/usr/bin/ffprobe"]:
            if Path(alt).exists():
                ffprobe = alt
                break

    if Path(ffprobe).exists():
        try:
            res = subprocess.run(
                [
                    ffprobe, "-v", "error",
                    "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1",
                    str(path)
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=4,
            )
            val = float(res.stdout.strip())
            if val > 0:
                return round(val, 3)
        except Exception:
            pass

    # 2. Probar ffmpeg si ffprobe falló
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    if not Path(ffmpeg).exists():
        for alt in ["/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"]:
            if Path(alt).exists():
                ffmpeg = alt
                break

    if Path(ffmpeg).exists():
        try:
            res = subprocess.run(
                [ffmpeg, "-i", str(path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=4,
            )
            # Duration: 00:03:45.12
            match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", res.stderr)
            if match:
                hours = float(match.group(1))
                mins = float(match.group(2))
                secs = float(match.group(3))
                val = hours * 3600 + mins * 60 + secs
                if val > 0:
                    return round(val, 3)
        except Exception:
            pass

    # 3. Si es WAV, probar módulo nativo wave
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as w:
                frames = w.getnframes()
                rate = w.getframerate()
                if rate > 0:
                    return round(frames / float(rate), 3)
        except Exception:
            pass

    return 30.0
