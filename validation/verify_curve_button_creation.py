"""Exercise actual Qt click signals and real Maya curve creation together."""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import sys
import types
from pathlib import Path
import maya.standalone
maya.standalone.initialize(name='python')
import maya
from maya import cmds as real_cmds
try:
    from PySide6.QtWidgets import QApplication, QMainWindow
    import shiboken6 as shiboken
except ImportError:
    from PySide2.QtWidgets import QApplication, QMainWindow
    import shiboken2 as shiboken


class Commands:
    def about(self, **kwargs):
        return 'en_US' if kwargs.get('uil') else real_cmds.about(**kwargs)
    def window(self, *args, **kwargs):
        return False
    control = window
    def gridLayout(self, *args, **kwargs):
        return 'testLayout'
    def button(self, *args, **kwargs):
        return 'testButton'
    def __getattr__(self, name):
        return getattr(real_cmds, name)


app = QApplication.instance() or QApplication([])
parent = QMainWindow()
namespace = {'__file__': str(Path.home() / 'Documents/maya/scripts/curveRecreator/curveRecreator.py')}
original_cmds, original_ui = maya.cmds, maya.OpenMayaUI if hasattr(maya, 'OpenMayaUI') else None
maya.cmds = Commands()
maya.OpenMayaUI = types.SimpleNamespace(MQtUtil=types.SimpleNamespace(
    fullName=lambda ptr: 'testLayout', mainWindow=lambda: shiboken.getCppPointer(parent)[0]))
source = Path(__file__).resolve().parents[1] / 'controller/curveRecreator_py3/curveRecreator.py'
exec(compile(source.read_text(encoding='utf-8'), str(source), 'exec'), namespace)
window = namespace['StartUI']()
ui = window.widget()
for index in range(ui.presetsTreeWidget.topLevelItemCount()):
    real_cmds.file(new=True, force=True)
    item = ui.presetsTreeWidget.topLevelItem(index)
    ui.presetsTreeWidget.setCurrentItem(item)
    ui.CreatePresetButton.click()
    selected = real_cmds.ls(selection=True) or []
    shapes = real_cmds.listRelatives(selected, allDescendents=True, type='nurbsCurve') or []
    assert shapes, item.text(0)
    print('PASS Qt button -> real Maya creation:', item.text(0), len(shapes))
window.close()
maya.cmds = original_cmds
if original_ui is not None:
    maya.OpenMayaUI = original_ui
maya.standalone.uninitialize()
