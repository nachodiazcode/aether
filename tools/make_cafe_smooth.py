"""Create restrained 60 fps illustration motion with floating-point sampling."""
from pathlib import Path
import argparse
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
MEDIA=ROOT/'data/media/creative-cafe-smooth'
OUT=ROOT/'data/exports/lofi-smooth'
FF='/opt/homebrew/bin/ffmpeg'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expressive',action='store_true',help='Render more visible typing and subtle lip motion')
    expressive=parser.parse_args().expressive
    media=ROOT/'data/media/creative-cafe-expressive-60' if expressive else MEDIA
    output=ROOT/'data/exports/lofi-coffee' if expressive else OUT
    loop=output/('typing-loop-4k60.mp4' if expressive else 'scene-loop-4k60.mp4')
    webp=media/('cafe-expressive-60.webp' if expressive else 'cafe-smooth.webp')
    media.mkdir(parents=True,exist_ok=True);output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='aether-smooth-') as temp:
        temp=Path(temp);frames=temp/'frames';frames.mkdir()
        source=temp/'source.rgb';blink=temp/'blink.rgba';binary=temp/'cafe-motion'
        for src,pix,dest in ((ROOT/'data/media/creative-cafe-hq/original.png','rgb24',source),(ROOT/'data/media/creative-cafe-hq/blink-patch.png','rgba',blink)):
            subprocess.run([FF,'-y','-v','error','-i',str(src),'-vf','scale=1600:900:flags=lanczos','-frames:v','1','-f','rawvideo','-pix_fmt',pix,str(dest)],check=True)
        subprocess.run(['/usr/bin/clang++','-std=c++17','-O3',str(ROOT/'tools/cafe_float_motion.cpp'),'-o',str(binary)],check=True)
        motion=[str(binary),str(source),str(blink)]
        if expressive:motion.append('--expressive')
        producer=subprocess.Popen(motion,stdout=subprocess.PIPE)
        encoder=subprocess.Popen([FF,'-y','-v','error','-f','rawvideo','-pixel_format','rgb24','-video_size','1600x900','-framerate','60','-i','-',
            '-map','0:v','-c:v','png','-compression_level','2',str(frames/'%04d.png'),
            '-map','0:v','-vf','scale=3840:2160:flags=lanczos','-c:v','libx264','-preset','fast','-crf','18','-pix_fmt','yuv420p',
            str(loop)],stdin=producer.stdout)
        producer.stdout.close()
        if encoder.wait() or producer.wait():raise RuntimeError('Scene render failed')
        command=['/opt/homebrew/bin/img2webp','-loop','0','-lossless','-m','1']
        files=sorted(frames.glob('*.png'))
        if len(files)!=720:raise RuntimeError('Expected 720 scene frames')
        for i,frame in enumerate(files):command+=['-d',str(((i+1)*1000)//60-(i*1000)//60),str(frame)]
        subprocess.run(command+['-o',str(webp)],check=True)
        samples=((0,'reference'),(22,'typing'),(113,'blink'),(350,'lips')) if expressive else ((0,'reference'),(22,'typing'),(113,'blink'))
        for i,name in samples:
            (media/f'{name}.png').write_bytes(files[i].read_bytes())
    subprocess.run([FF,'-y','-v','error','-i',str(loop),'-vf','scale=1280:720','-c:v','libx264','-preset','fast','-crf','20',str(output/('typing-preview-60fps.mp4' if expressive else 'scene-preview-60fps.mp4'))],check=True)
    print('Smooth scene assets ready',flush=True)

if __name__=='__main__':main()
