"""Export the six-minute café composition, animating the entrance only once."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import subprocess
import tempfile
from PySide6.QtWidgets import QApplication
from aether.project_io import load_project_file
from aether.paint import render_image,tight_bytes

root=Path(__file__).resolve().parents[1]
app=QApplication([])
p=load_project_file(root/'data/projects/Lofi Chill for Inspiration HQ.aether')
ff='/opt/homebrew/bin/ffmpeg'
with tempfile.TemporaryDirectory(prefix='aether-title-') as tmp:
 tmp=Path(tmp)
 for name,start,seconds in (('intro',0,8),('steady',8,8),('middle',168,24)):
  out=tmp/(name+'.mp4')
  command=[ff,'-y','-f','rawvideo','-pix_fmt','rgb24','-s',f"{p['width']}x{p['height']}",'-r','24','-i','-','-an','-c:v','libx264','-preset','fast','-crf','17','-pix_fmt','yuv420p',str(out),'-loglevel','error']
  proc=subprocess.Popen(command,stdin=subprocess.PIPE)
  for i in range(seconds*24):proc.stdin.write(tight_bytes(render_image(p,start+i/24)))
  proc.stdin.close()
  if proc.wait():raise RuntimeError('No se pudo renderizar la composición')
  print(name+' ready',flush=True)
 playlist=tmp/'sequence.txt'
 playlist.write_text("file 'intro.mp4'\n"+"file 'steady.mp4'\n"*20+"file 'middle.mp4'\n"+"file 'steady.mp4'\n"*21)
 output=root/'data/exports/lofi-chill-for-inspiration-subscribe-6min.mp4'
 subprocess.run([ff,'-y','-f','concat','-safe','0','-i',str(playlist),'-i',p['audio'],'-map','0:v:0','-map','1:a:0','-af','apad','-t','360','-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',str(output),'-loglevel','error'],check=True)
 print(output)
