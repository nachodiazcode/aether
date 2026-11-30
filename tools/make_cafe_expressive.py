"""Build a longer café loop with staggered typing and subtle facial motion."""
from pathlib import Path
import os
import subprocess

ROOT = Path(__file__).resolve().parents[1]
NATURAL = os.environ.get('AETHER_CAFE_VERSION') == '3'
MEDIA = ROOT / ('data/media/creative-cafe-natural' if NATURAL else 'data/media/creative-cafe-expressive')
FF = '/opt/homebrew/bin/ffmpeg'

def spot(x, y, rx, ry):
    return f'exp(-((X-{x})/{rx})^2-((Y-{y})/{ry})^2)'

def main():
    frames = MEDIA / 'frames'
    frames.mkdir(parents=True, exist_ok=True)
    # All frequencies complete whole cycles in twelve seconds, including pauses.
    gate = '(0.15+0.85*pow(sin(PI*T/6),2))'
    fingers = [(587,674,10,18,29,0), (607,676,11,19,31,1.1),
               (628,694,11,19,26,2), (650,704,12,18,33,3.2),
               (673,711,13,17,23,4.1)]
    typing = '+'.join(f'4.5*{gate}*sin(2*PI*T*{n}/12+{phase})*{spot(x,y,rx,ry)}'
                      for x,y,rx,ry,n,phase in fingers)
    if NATURAL:
        # Place the bending field on the fingertips, rather than the knuckles.
        # Brief key presses alternate between fingers; every phrase has a rest.
        fingers = [(579,692,10,24,17,0.04),(596,706,10,25,19,0.25),
                   (619,715,10,24,23,0.13),(628,722,9,24,21,0.39),
                   (645,726,10,24,16,0.51)]
        taps = []
        for x0,y0,rx,ry,n,phase in fingers:
            clock = f'mod(T+{phase},{12/n})'
            press = f'if(lt({clock},0.22),pow(sin(PI*{clock}/0.22),2),0)'
            taps.append(f'-4.5*({press})*{spot(x0,y0,rx,ry)}')
        phrasing = 'if(lt(mod(T,4),3.1),1,0)*min(1,min(T/0.3,(12-T)/0.3))'
        typing = f'({"+".join(taps)})*({phrasing})'
    breath = f'1.4*sin(2*PI*T/6)*{spot(915,580,150,180)}'
    face = spot(823,420,65,80)
    mouth = spot(810,452,14,6)
    corner = spot(820,449,7,6)
    smile = 'pow(sin(PI*T/12),8)'
    x = f'128+if(between(X,700,950)*between(Y,300,530),1.2*sin(2*PI*T/12)*{face}+1.8*{smile}*{mouth},0)+if(lt(X,300)*lt(Y,520),1.6*sin(2*PI*T/12)*{spot(110,210,100,180)},0)'
    y = f'128+if(between(X,550,710)*between(Y,630,770),({typing}),0)+if(between(X,700,1200)*between(Y,400,820),{breath},0)+if(between(X,700,950)*between(Y,300,530),1.1*sin(2*PI*T/12)*{face}-2.2*{smile}*{corner},0)'
    if NATURAL:
        # A small wrist adjustment follows the phrase, with the laptop fixed.
        x += f'+if(between(X,560,800)*between(Y,640,740),1.6*sin(2*PI*T/4)*{spot(705,685,75,30)},0)'
    chain = '[0:v]scale=1600:900,format=rgba[scene];'
    last = 'scene'
    # Uneven blink spacing avoids a metronomic expression.
    chain += '[1:v]scale=1600:900,split=4[b0][b1][b2][b3];'
    for i, start in enumerate((2.1, 5.8, 6.15, 10.0)):
        chain += f'[b{i}]trim=duration=0.25,fade=t=in:st=0:d=0.042:alpha=1,fade=t=out:st=0.125:d=0.083:alpha=1,setpts=PTS-STARTPTS+{start}/TB[c{i}];'
        chain += f'[{last}][c{i}]overlay=eof_action=pass[s{i}];'
        last = f's{i}'
    chain += f'[{last}]format=gbrp[base];'
    x = x.replace('X', '(X*4)').replace('Y', '(Y*4)')
    y = y.replace('X', '(X*4)').replace('Y', '(Y*4)')
    chain += f"nullsrc=s=400x225:r=24:d=12,format=gray,geq=lum='floor(({x})+0.5)',scale=1600:900:flags=bilinear,format=gbrp[x];"
    chain += f"nullsrc=s=400x225:r=24:d=12,format=gray,geq=lum='floor(({y})+0.5)',scale=1600:900:flags=bilinear,format=gbrp[y];"
    chain += '[base][x][y]displace=edge=smear,format=rgba[out]'
    subprocess.run([FF,'-y','-loglevel','error','-loop','1','-framerate','24','-i',
        str(ROOT/'data/media/creative-cafe-hq/original.png'),'-loop','1','-framerate','24','-i',
        str(ROOT/'data/media/creative-cafe-hq/blink-patch.png'),'-filter_complex',chain,
        '-map','[out]','-t','12',str(frames/'%04d.png')],check=True)
    command = ['/opt/homebrew/bin/img2webp','-loop','0','-lossless','-m','4']
    for i, frame in enumerate(sorted(frames.glob('*.png'))):
        command += ['-d',str((42,41,42)[i%3]),str(frame)]
    subprocess.run(command+['-o',str(MEDIA/'cafe-expressive.webp')],check=True)
    print('Animación expresiva lista',flush=True)

if __name__ == '__main__':
    main()
