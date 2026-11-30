"""Create a subtle, seamless typing loop from the supplied café illustration."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path('/Users/nachovinilo/Documents/loficofe.png')
OUTPUT = ROOT / 'data/media/lofi-chica-escribiendo.gif'
# Local displacement only around each hand; the room and face stay still.
left = 'exp(-((X-365)/28)^2-((Y-403)/16)^2)'
right = 'exp(-((X-415)/40)^2-((Y-419)/18)^2)'
x = f'128+1.2*sin(2*PI*T*2)*{left}+1.2*sin(2*PI*T*2.5)*{right}'
y = f'128+2.2*sin(2*PI*T*2)*{left}+2.4*sin(2*PI*T*2.5+PI/2)*{right}'
filters = (
    '[0:v]trim=duration=4,scale=960:540,format=yuv444p[base];'
    f"nullsrc=s=960x540:r=12:d=4,geq=lum='{x}':cb=128:cr=128,format=gray[x];"
    f"nullsrc=s=960x540:r=12:d=4,geq=lum='{y}':cb=128:cr=128,format=gray[y];"
    '[base][x][y]displace=edge=smear,split[a][b];'
    '[a]palettegen=stats_mode=full: max_colors=256[pal];'
    '[b][pal]paletteuse=dither=sierra2_4a[out]'
)
subprocess.run([
    '/opt/homebrew/bin/ffmpeg', '-y', '-loop', '1', '-framerate', '12',
    '-i', str(SOURCE), '-filter_complex', filters, '-map', '[out]',
    '-t', '4', '-loop', '0', str(OUTPUT), '-loglevel', 'error'
], check=True)
print(OUTPUT)
