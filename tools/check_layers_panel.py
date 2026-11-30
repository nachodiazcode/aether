"""Check readable layer controls and editing after the sidebar refresh."""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PySide6.QtWidgets import QApplication, QToolButton
from aether.ui.main_window import MainWindow
from aether.ui.app import STYLE
from aether.project_io import load_project_file

app = QApplication([])
app.setStyle('Fusion')
app.setStyleSheet(STYLE)
w = MainWindow()
w.project = load_project_file('data/projects/Cafe-lofi-expresivo-4K.aether')
w.bind()
w.set_selected(None)
assert all(not b.isEnabled() for b in w.layer_actions)
layer = w.project['layers'][0]
w.set_selected(layer['id'])
assert all(b.isEnabled() for b in w.layer_actions)
for width in (1280,1440):
    w.resize(width,850)
    w.show()
    app.processEvents()
    assert w.width() == width
    row = w._rows[layer['id']]
    for button in row.findChildren(QToolButton):
        assert button.width() >= button.sizeHint().width(), button.text()
    assert row.width() >= 260
w.layer_search.setText('inexistente')
assert w._rows[layer['id']].isHidden()
w.layer_search.clear()
w.preview.setFocus()
assert not w._rows[layer['id']].isHidden()
w.duplicate_selected()
assert len(w.project['layers']) == 2
w.undo_action()
assert len(w.project['layers']) == 1
w.grab().save('/tmp/aether-layers-v3.png')
w.close()
print('Sidebar: widths, selection, search, duplicate and undo OK')
