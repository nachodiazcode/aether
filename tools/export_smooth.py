"""Build the editable Aether montage and export the 4K60 video in sections."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from aether.model import kf, make_image, make_shape, make_text
from aether.paint import render_image, tight_bytes
from aether.project_io import load_project_file, save_project_file

FFMPEG = '/opt/homebrew/bin/ffmpeg'
FPS = 60


def _fade(layer, start, end, peak=100):
    layer['transform']['opacity'] = kf([(start, 0), (start + 1, peak), (end - 1, peak), (end, 0)], 'easeInOut')
    return layer


def build_project(coffee):
    base_path = ROOT / 'data/exports/lofi-creativity-engagement/Chill-Lofi-for-Creativity.aether'
    if base_path.is_file():
        project = load_project_file(base_path)
    else:
        project = load_project_file(ROOT / 'data/projects/Cafe-lofi-natural-4K.aether')
        title = _fade(make_text('Título · Chill Lofi', 'Chill Lofi', 230, 1770, 0, 10, size=104, align='left', fill='#fff0d0', font='display'), 0, 10)
        subtitle = _fade(make_text('Título · for Creativity', 'for Creativity', 234, 1880, 0, 10, size=84, align='left', fill='#fff0d0', weight=400), 0, 10)
        brand = _fade(make_text('Canal · Lofi Acuarela', 'LOFI ACUARELA', 238, 1980, 0, 10, size=36, tracking=5, align='left', fill='#e2c392'), 0, 10)
        plate = _fade(make_shape('Sombra del título', 'rect', 810, 1860, 1320, 370, 0, 10, fill='#241b17', radius=32), 0, 10, 70)
        button = _fade(make_image('Like · Subscribe · Campanita · 60 fps', str(ROOT / 'data/media/subscribe-smooth/subscribe-60fps.webp'), 850, 1850, 800, 240, 11, 21), 11, 21)
        button['transform'].update(scaleX=150, scaleY=150)
        project['layers'] = [button, title, subtitle, brand, plate] + project['layers']
    project.update(name='Chill Lofi for Creativity · 4K60', fps=FPS)
    cta = project['layers'][0]
    cta['image']['path'] = str(ROOT / 'data/media/subscribe-smooth/subscribe-60fps.webp')
    cta['name'] = 'Like · Subscribe · Campanita · 60 fps'
    scene = project['layers'][-1]
    scene['image']['path'] = str(ROOT / 'data/media/creative-cafe-expressive-60/cafe-expressive-60.webp')
    scene['name'] = 'Escritura · labios y parpadeos · 60 fps'
    if coffee:
        project['name'] = 'Chill Lofi for Creativity · Pausa para un café · 4K60'
        sip_path = str(ROOT / 'data/media/creative-cafe-coffee/coffee-sip-60.webp')
        for start in (84, 168, 264):
            sip = make_image(f'Pausa para un café · {start // 60}:{start % 60:02d}', sip_path,
                             1920, 1080, 1600, 900, start, start + 6)
            for key in ('scaleX', 'scaleY'):
                sip['transform'][key] = kf([(start, 240), (start + 6, 244)], 'easeInOut')
            sip['transform']['opacity'] = kf(
                [(start, 0), (start + 0.38, 100), (start + 5.62, 100), (start + 6, 0)],
                'easeInOut',
            )
            project['layers'].insert(0, sip)
    return project


def render_segment(project, path, start, seconds):
    frame_count = seconds * FPS
    command = [FFMPEG, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
               '-s', '3840x2160', '-r', str(FPS), '-i', '-', '-an', '-c:v', 'libx264',
               '-preset', 'fast', '-crf', '18', '-pix_fmt', 'yuv420p', str(path)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
        for i in range(frame_count):
            proc.stdin.write(tight_bytes(render_image(project, start + i / FPS)))
            if i % 180 == 0:
                print(f'{path.stem}: {i}/{frame_count}', flush=True)
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError(f'Falló el render de {path.name}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--coffee', action='store_true')
    args = parser.parse_args()
    app = QApplication([])
    folder = ROOT / ('data/exports/lofi-coffee' if args.coffee else 'data/exports/lofi-smooth')
    folder.mkdir(parents=True, exist_ok=True)
    project = build_project(args.coffee)
    save_project_file(folder / 'Chill-Lofi-for-Creativity-4K60.aether', project)
    for name, t in (('titulo', 3), ('subscribe', 14), ('escena', 28)):
        render_image(project, t, scale=.5).save(str(folder / f'preview-{name}.png'))
    if args.coffee:
        render_image(project, 86, scale=.5).save(str(folder / 'preview-cafe.png'))
    print('Escena editable 60fps guardada', flush=True)

    intro = folder / 'intro-24s-4k60.mp4'
    loop = folder / 'aether-loop-4k60.mp4'
    render_segment(project, intro, 0, 24)
    render_segment(project, loop, 24, 12)
    segments = [intro] + [loop] * 28
    if args.coffee:
        coffee = folder / 'pausa-cafe-12s-4k60.mp4'
        render_segment(project, coffee, 84, 12)
        # Each coffee block starts on a new typing loop, so its second half
        # can return to the same hand and lighting phase as the main scene.
        for index in (6, 13, 21):
            segments[index] = coffee
    playlist = folder / 'sequence.txt'
    playlist.write_text(''.join(f"file '{segment}'\n" for segment in segments))
    output = folder / 'Chill-Lofi-for-Creativity-4K60-6min.mp4'
    subprocess.run([FFMPEG, '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', str(playlist),
                    '-i', project['audio'], '-map', '0:v:0', '-map', '1:a:0', '-t', '360', '-c:v', 'copy',
                    '-af', 'apad,afade=t=in:d=2,afade=t=out:st=355:d=5', '-c:a', 'aac', '-b:a', '320k',
                    '-ar', '48000', '-movflags', '+faststart', str(output)], check=True)
    start, duration = (82, 12) if args.coffee else (0, 24)
    subprocess.run([FFMPEG, '-y', '-loglevel', 'error', '-ss', str(start), '-i', str(output), '-t', str(duration),
                    '-vf', 'scale=1920:1080', '-c:v', 'libx264', '-preset', 'fast', '-crf', '19', '-c:a', 'aac',
                    '-movflags', '+faststart', str(folder / f'preview-{duration}s-60fps.mp4')], check=True)
    print('Vídeo 4K60 de 6 minutos y muestra terminados', flush=True)


if __name__ == '__main__':
    main()
