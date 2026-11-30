"""Portable .aether projects include the composition and its media in one file."""
from __future__ import annotations

import copy
import hashlib
import os
from pathlib import Path
import tempfile
import zipfile

from .model import dumps, loads
from .paths import MEDIA

MAX_BYTES = 1024 * 1024 * 1024


def _references(project):
    if project.get('audio'):
        yield project, 'audio'
    for layer in project['layers']:
        if layer['type'] == 'image' and layer['image'].get('path'):
            yield layer['image'], 'path'
        if layer['type'] == 'audio' and layer.get('audio', {}).get('path'):
            yield layer['audio'], 'path'


def save_project_file(path, project):
    path = Path(path)
    if path.suffix.lower() != '.aether':
        path.write_text(dumps(project), encoding='utf-8')
        return
    packed = copy.deepcopy(project)
    assets = {}
    for owner, key in _references(packed):
        source = Path(owner[key])
        if not source.is_file():
            raise ValueError(f'No encuentro el medio: {source.name}')
        if source not in assets:
            assets[source] = f'media/{len(assets):04d}{source.suffix.lower()}'
        owner[key] = assets[source]
    if sum(p.stat().st_size for p in assets) > MAX_BYTES:
        raise ValueError('El proyecto supera el límite de 1 GB.')
    # Write beside the destination and replace only after the entire package succeeds.
    fd, temp = tempfile.mkstemp(dir=path.parent, suffix='.aether.tmp')
    os.close(fd)
    try:
        with zipfile.ZipFile(temp, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('project.json', dumps(packed))
            for source, name in assets.items():
                archive.write(source, name)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def load_project_file(path, media_root=None):
    path = Path(path)
    if path.suffix.lower() != '.aether':
        return loads(path.read_text(encoding='utf-8'))
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    target = Path(media_root or MEDIA) / ('project-' + digest.hexdigest()[:20])
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > 10000 or sum(info.file_size for info in infos) > MAX_BYTES:
                raise ValueError('El paquete de proyecto es demasiado grande.')
            project = loads(archive.read('project.json').decode('utf-8'))
            refs = list(_references(project))
            # Read only referenced, flat media entries. Never extract arbitrary archive paths.
            for owner, key in refs:
                name = owner[key]
                parts = name.split('/')
                if len(parts) != 2 or parts[0] != 'media' or parts[1] in ('', '.', '..') or '\\' in name:
                    raise ValueError('Ruta de medio inválida en el proyecto.')
                archive.getinfo(name)
            target.mkdir(parents=True, exist_ok=True)
            for owner, key in refs:
                name = owner[key]
                dest = target / name.split('/')[1]
                if not dest.exists():
                    dest.write_bytes(archive.read(name))
                owner[key] = str(dest.resolve())
            return project
    except (zipfile.BadZipFile, KeyError, UnicodeError) as exc:
        raise ValueError('El archivo .aether está dañado o incompleto.') from exc
