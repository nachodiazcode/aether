"""Prepare an animated six-second sip from an illustrated coffee pose."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / 'data/media/creative-cafe-coffee'
FFMPEG = '/opt/homebrew/bin/ffmpeg'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('pose', nargs='?', type=Path, default=MEDIA / 'coffee-pose.png')
    parser.add_argument('cx', nargs='?', type=float, default=748.0, help='Cup center x in the 1600x900 frame')
    parser.add_argument('cy', nargs='?', type=float, default=416.0, help='Cup center y in the 1600x900 frame')
    parser.add_argument('rx', nargs='?', type=float, default=96.0)
    parser.add_argument('ry', nargs='?', type=float, default=64.0)
    args = parser.parse_args()
    MEDIA.mkdir(parents=True, exist_ok=True)
    blink_pose = MEDIA / 'coffee-blink.png'
    if not blink_pose.exists():
        blink_pose = args.pose
    with tempfile.TemporaryDirectory(prefix='aether-sip-') as scratch:
        scratch = Path(scratch)
        source = scratch / 'pose.rgb'
        blink = scratch / 'blink.rgb'
        binary = scratch / 'coffee-sip'
        for src, dst in ((args.pose, source), (blink_pose, blink)):
            subprocess.run([FFMPEG, '-y', '-v', 'error', '-i', str(src),
                            '-vf', 'scale=1600:900:force_original_aspect_ratio=increase:flags=lanczos,crop=1600:900',
                            '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', str(dst)], check=True)
        subprocess.run(['/usr/bin/clang++', '-std=c++17', '-O3',
                        str(ROOT / 'tools/coffee_sip_motion.cpp'), '-o', str(binary)], check=True)
        with subprocess.Popen([str(binary), str(source), str(blink), str(args.cx), str(args.cy),
                               str(args.rx), str(args.ry)], stdout=subprocess.PIPE) as motion:
            subprocess.run([FFMPEG, '-y', '-v', 'error', '-f', 'rawvideo', '-pixel_format', 'rgb24',
                            '-video_size', '1600x900', '-framerate', '60', '-i', '-',
                            '-c:v', 'png', '-compression_level', '2', str(scratch / 'frame-%04d.png')],
                           stdin=motion.stdout, check=True)
            if motion.wait():
                raise RuntimeError('Coffee motion render failed')
        frames = sorted(scratch.glob('frame-*.png'))
        if len(frames) != 360:
            raise RuntimeError(f'Expected 360 frames, got {len(frames)}')
        command = ['/opt/homebrew/bin/img2webp', '-lossless', '-loop', '0', '-m', '1']
        for i, frame in enumerate(frames):
            delay = (i + 1) * 1000 // 60 - i * 1000 // 60
            command += ['-d', str(delay), str(frame)]
        subprocess.run(command + ['-o', str(MEDIA / 'coffee-sip-60.webp')], check=True)
        (MEDIA / 'sip-preview.png').write_bytes(frames[125].read_bytes())
    print('Coffee cutaway animation ready', flush=True)


if __name__ == '__main__':
    main()
