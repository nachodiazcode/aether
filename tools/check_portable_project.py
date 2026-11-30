"""Check round-trip and invalid archive handling without starting Qt."""
from pathlib import Path
import tempfile
import zipfile

from aether.model import blank_project, make_image, dumps
from aether.project_io import save_project_file, load_project_file

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    image = root/'picture.png'; image.write_bytes(b'image fixture')
    audio = root/'audio.mp3'; audio.write_bytes(b'audio fixture')
    p = blank_project('Portable test')
    p.update(duration=360, audio=str(audio))
    p['layers'] = [make_image('Animation', str(image), 480, 270, 960, 540, 0, 360)]
    target = root/'project.aether'
    save_project_file(target, p)
    image.unlink(); audio.unlink()
    restored = load_project_file(target, root/'unpacked')
    assert restored['duration'] == 360
    assert Path(restored['audio']).read_bytes() == b'audio fixture'
    assert Path(restored['layers'][0]['image']['path']).read_bytes() == b'image fixture'
    assert p['audio'] == str(audio), 'saving must not mutate the source project'
    with zipfile.ZipFile(target) as archive:
        assert 'project.json' in archive.namelist()
    bad = root/'invalid.aether'
    p['audio'] = '../outside.mp3'
    with zipfile.ZipFile(bad, 'w') as archive:
        archive.writestr('project.json', dumps(p))
        archive.writestr('../outside.mp3', b'bad')
    try:
        load_project_file(bad, root/'unpacked')
    except ValueError:
        pass
    else:
        raise AssertionError('invalid archive path accepted')
    assert not (root/'outside.mp3').exists()
print('Portable project checks ok')
