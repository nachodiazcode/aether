"""Render the original full-color illustration with 2-joint articulated typing, depressing keycaps, and natural blinks."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / 'data/media/creative-cafe-hq'
FF = '/opt/homebrew/bin/ffmpeg'
IMG2WEBP = '/opt/homebrew/bin/img2webp'
CPP = ROOT / 'tools/cafe_float_motion.cpp'


def main():
    frames = MEDIA / 'frames'
    frames.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='aether-hq-') as temp_str:
        temp = Path(temp_str)
        source = temp / 'source.rgb'
        blink = temp / 'blink.rgba'
        binary = temp / 'cafe-motion'
        for src, pix, dest in ((MEDIA / 'original.png', 'rgb24', source), (MEDIA / 'blink-patch.png', 'rgba', blink)):
            subprocess.run(
                [FF, '-y', '-v', 'error', '-i', str(src), '-vf', 'scale=1600:900:flags=lanczos',
                 '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', pix, str(dest)],
                check=True,
            )
        subprocess.run(['/usr/bin/clang++', '-std=c++17', '-O3', str(CPP), '-o', str(binary)], check=True)
        print('Rendering improved café animation frames...')
        producer = subprocess.Popen([str(binary), str(source), str(blink), '--hq8'], stdout=subprocess.PIPE)
        encoder = subprocess.Popen(
            [FF, '-y', '-v', 'error', '-f', 'rawvideo', '-pixel_format', 'rgb24',
             '-video_size', '1600x900', '-framerate', '60', '-i', '-',
             '-vf', 'fps=24', '-c:v', 'png', '-compression_level', '2',
             str(frames / '%04d.png')],
            stdin=producer.stdout,
        )
        assert producer.stdout is not None
        producer.stdout.close()
        if encoder.wait() or producer.wait():
            raise RuntimeError('HQ render failed')

    out = MEDIA / 'creative-cafe-hq.webp'
    print('Compiling WebP animation...')
    command = [IMG2WEBP, '-loop', '0', '-lossless', '-m', '2']
    for i, frame in enumerate(sorted(frames.glob('*.png'))[:192]):
        command += ['-d', str((42, 41, 42)[i % 3]), str(frame)]
    command += ['-o', str(out)]
    subprocess.run(command, check=True)
    print(f'Improved animation saved to {out}')


if __name__ == '__main__':
    main()
