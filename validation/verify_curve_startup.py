"""Exercise full Qt startup with Maya scene commands isolated."""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import sys
import types
import importlib.util
from pathlib import Path
try:
    from PySide6.QtWidgets import QApplication, QMainWindow
    import shiboken6 as shiboken
except ImportError:
    from PySide2.QtWidgets import QApplication, QMainWindow
    import shiboken2 as shiboken

class Commands:
    def about(self, **kwargs):
        return 'en_US' if kwargs.get('uil') else 20240000
    def window(self, *args, **kwargs):
        return False
    control = window
    def __getattr__(self, name):
        return lambda *args, **kwargs: 'test_' + name

maya = types.ModuleType('maya')
maya.cmds = Commands()
maya.mel = types.SimpleNamespace()
maya.OpenMayaUI = types.SimpleNamespace(MQtUtil=types.SimpleNamespace(fullName=lambda ptr: 'layout', mainWindow=lambda: None))
sys.modules['maya'] = maya
app = QApplication.instance() or QApplication([])
parent_window = QMainWindow()
maya.OpenMayaUI.MQtUtil.mainWindow = lambda: shiboken.getCppPointer(parent_window)[0]
path = Path(__file__).resolve().parents[1] / 'controller/curveRecreator_py3/curveRecreator.py'
spec = importlib.util.spec_from_file_location('curveRecreator', str(path))
module = importlib.util.module_from_spec(spec)
sys.modules['curveRecreator'] = module
module.__file__ = r'C:\Users\tkd14\Documents\maya\scripts\curveRecreator\curveRecreator.py'
exec(compile(path.read_text(encoding='utf-8'), str(path), 'exec'), module.__dict__)
window = module.StartUI()
assert window.isVisible()
print('PASS full startup; presets:', window.widget().presetsTreeWidget.topLevelItemCount())
second = module.StartUI()
assert second.isVisible() and second is not window
assert module._window is second
second.widget().TextlineEdit.setText('test')
second.widget()._Control_CreatorUI__ButtonEnable()
assert second.widget().CreateTextButton.isEnabled()
second.widget().Color_comboBox.setCurrentIndex(1)
print('PASS reopen, text callback, RGB callback')
window.close()
second.close()
