"""Check real 60 fps WebP timing, frame sampling, wrapping and backwards seeks."""
from pathlib import Path
import shutil
import subprocess
import tempfile

from PySide6.QtGui import QColor, QImage, QImageReader

from aether.animated import clear_animation, gif_frame

FPS = 60
COUNT = 600


def frame_color(index):
    return QColor(index % 256, index // 256, (index * 37) % 256)


def main():
    encoder = shutil.which('img2webp') or '/opt/homebrew/bin/img2webp'
    if not Path(encoder).is_file():
        raise RuntimeError('img2webp is required for the real WebP timing check')
    with tempfile.TemporaryDirectory(prefix='aether-timing-') as folder:
        folder = Path(folder)
        command = [encoder, '-loop', '0', '-lossless', '-m', '0']
        for index in range(COUNT):
            image = QImage(4, 4, QImage.Format.Format_ARGB32)
            image.fill(frame_color(index))
            source = folder / f'{index:04d}.png'
            assert image.save(str(source))
            # Floor boundaries keep exact i/FPS samples inside their own frame.
            delay = ((index + 1) * 1000 // FPS) - (index * 1000 // FPS)
            command += ['-d', str(delay), str(source)]
        path = str(folder / 'sixty-fps.webp')
        subprocess.run(command + ['-o', path], check=True, capture_output=True)

        reader = QImageReader(path)
        delays = []
        while True:
            image = reader.read()
            if image.isNull():
                break
            delays.append(reader.nextImageDelay())
        assert len(delays) == COUNT, len(delays)
        assert set(delays) == {16, 17}, set(delays)
        assert sum(delays) == 10000, sum(delays)

        clear_animation(path)
        for index in range(COUNT):
            frame = gif_frame(path, index / FPS)
            assert frame.pixelColor(0, 0) == frame_color(index), (
                'Wrong frame at an exact 60 fps sample', index,
                frame.pixelColor(0, 0).getRgb(), frame_color(index).getRgb())
        # A full ten seconds must wrap to zero, not continue to a delayed tail.
        assert gif_frame(path, 10 - 5e-9).pixelColor(0, 0) == frame_color(599)
        assert gif_frame(path, 10).pixelColor(0, 0) == frame_color(0)
        assert gif_frame(path, 12.5).pixelColor(0, 0) == frame_color(150)
        assert gif_frame(path, .5).pixelColor(0, 0) == frame_color(30)
        assert gif_frame(path, 359.999).pixelColor(0, 0) == frame_color(599)
        assert gif_frame(path, 360).pixelColor(0, 0) == frame_color(0)
        clear_animation(path)
    print('60 fps: 600 distinct frames, 16/17 ms delays, 10 s loop, exact samples and seeks OK')


if __name__ == '__main__':
    main()
