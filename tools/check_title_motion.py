"""Render, persistence, undo and preview checks for title entrance presets."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import copy
from pathlib import Path
import tempfile
from PySide6.QtWidgets import QApplication
from aether.model import blank_project,make_text,loads,dumps
from aether.motion import PRESETS,normalize_motion
from aether.paint import render_image
from aether.ui.main_window import MainWindow
from aether.project_io import save_project_file,load_project_file

app=QApplication([])
p=blank_project();p.update(width=640,height=360,duration=8,vignette=False)
p['layers']=[make_text('Test','Café · idea ✨',320,180,1,8,size=36,font='sans')]
base=render_image(p,3)
empty=render_image({**p,'layers':[]},1)
for preset,_,_ in PRESETS:
 layer=p['layers'][0]
 layer['motion']={'preset':preset,'duration':1.2,'delay':.2}
 transform=copy.deepcopy(layer['transform'])
 assert render_image(p,3)==base,preset+' final position differs'
 if preset!='none':
  assert render_image(p,1)==empty,preset+' should begin hidden'
  assert render_image(p,1.8)!=base,preset+' should animate'
 assert layer['transform']==transform,'preset mutated keyframes'
 restored=loads(dumps(p))
 assert restored['layers'][0]['motion']['preset']==preset
assert normalize_motion({'preset':'bad','duration':float('nan'),'delay':-3})=={'preset':'none','duration':1.2,'delay':0}
with tempfile.TemporaryDirectory() as tmp:
 path=Path(tmp)/'motion.aether';save_project_file(path,p)
 assert load_project_file(path)['layers'][0]['motion']['preset']=='letters'
w=MainWindow();w.project=p;w.selected_id=p['layers'][0]['id'];w.bind()
w._apply_motion('slide_up')
assert w.current_layer()['motion']['preset']=='slide_up'
w.undo_action();assert w.current_layer()['motion']['preset']=='letters'
w._preview_motion()
end=w._motion_preview_end
w.play_origin=end+.1;w._tick()
assert not w.playing and abs(w.time-end)<.001
w.close()
print('All 8 title presets: render, Unicode, persistence, undo and bounded preview OK')
