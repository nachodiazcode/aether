"""Create a six-minute 4K café test with Aether's renderer."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from aether.paint import render_image, tight_bytes
from aether.project_io import save_project_file, load_project_file

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get('AETHER_EXPORT_DIR', str(ROOT / 'data/exports/lofi-4k')))
FF = '/opt/homebrew/bin/ffmpeg'

def main():
    app = QApplication([])
    OUT.mkdir(parents=True, exist_ok=True)
    project = json.loads((ROOT / 'data/creative-cafe-hq.aether.json').read_text())
    project.update(name='Café lofi · Prueba 4K · 6 minutos', width=3840, height=2160, vignette=False)
    project['layers'] = [copy.deepcopy(project['layers'][-1])]
    layer = project['layers'][0]
    layer['transform'].update(x=1920, y=1080, scaleX=240, scaleY=240)
    loop_seconds = 8
    if len(sys.argv) > 1:
        project = load_project_file(sys.argv[1])
        loop_seconds = 12
    save_project_file(OUT / 'Cafe-lofi-4K-6min.aether', project)
    render_image(project, 0, scale=0.5).save(str(OUT / 'vista-previa.png'))
    loop = OUT / 'bucle-4k.mp4'
    proc = subprocess.Popen([FF, '-y', '-loglevel', 'error', '-f', 'rawvideo',
        '-pix_fmt', 'rgb24', '-s', '3840x2160', '-r', '24', '-i', '-',
        '-an', '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
        '-pix_fmt', 'yuv420p', str(loop)], stdin=subprocess.PIPE)
    for i in range(loop_seconds * 24):
        proc.stdin.write(tight_bytes(render_image(project, i / 24)))
        if i % 48 == 0:
            print(f'Fotograma {i}/{loop_seconds * 24}', flush=True)
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError('Falló el render del bucle')
    subprocess.run([FF, '-y', '-loglevel', 'error', '-stream_loop', '-1', '-i', str(loop),
        '-stream_loop', '-1', '-i', project['audio'], '-map', '0:v:0', '-map', '1:a:0',
        '-t', '360', '-c:v', 'copy', '-af', 'afade=t=in:d=2,afade=t=out:st=355:d=5',
        '-c:a', 'aac', '-b:a', '320k', '-ar', '48000', '-movflags', '+faststart',
        str(OUT / 'Cafe-lofi-4K-6min.mp4')], check=True)
    print('Exportación terminada', flush=True)

if __name__ == '__main__':
    main()
