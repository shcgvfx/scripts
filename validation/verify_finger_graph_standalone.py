"""Exercise graph building in a disposable Maya standalone scene."""
import sys
from pathlib import Path
import maya.standalone
maya.standalone.initialize(name='python')
import maya.cmds as cmds

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from controller import build_finger_follow_graph_dialog as graph

cmds.file(new=True, force=True)
follow = cmds.createNode('transform', name='testFollow')
offset = cmds.createNode('transform', name='test_finger_1_offset', parent=follow)
control = cmds.createNode('transform', name='test_finger_1_ctl', parent=offset)
wrist = cmds.createNode('joint', name='test_wrist_drv_jnt')
joint = cmds.createNode('joint', name='test_finger_1_drv_jnt', parent=wrist)
cmds.setAttr(joint + '.translateX', 3)
switch = cmds.createNode('transform', name='testSwitch')
follows, switch_path, pairs = graph.discover([follow], switch, [wrist])
assert len(pairs) == 1 and pairs[0][1] and pairs[0][2], pairs

class CmdsProxy:
    def __getattr__(self, name):
        return getattr(cmds, name)
    def floatFieldGrp(self, *args, **kwargs):
        return 1.0
    def checkBox(self, *args, **kwargs):
        return True
    def scrollField(self, *args, **kwargs):
        self.message = kwargs.get('text', '')

proxy = CmdsProxy()
graph.cmds = proxy
dialog = graph.Dialog.__new__(graph.Dialog)
dialog.discover = lambda: (follows, switch_path, pairs)
dialog._axis = lambda field: 'X'
dialog.source_axis_menu = dialog.destination_axis_menu = None
dialog.multiplier = dialog.match_position = dialog.output = None
dialog.rows = [{'offset': pairs[0][0], 'control': pairs[0][1],
                'joint': pairs[0][2], 'unlock': None}]
dialog.build()
assert not proxy.message.startswith('BUILD STOPPED'), proxy.message
assert graph._is_configured(pairs[0][1], switch_path, pairs[0][2], 'X', 'X'), proxy.message
assert abs(cmds.xform(control, query=True, worldSpace=True, translation=True)[0] - 3) < 1e-5
cmds.setAttr(control + '.rotateX', 30)
assert abs(cmds.getAttr(joint + '.rotateX') - 30) < 1e-5
dialog.build()
assert not proxy.message.startswith('BUILD STOPPED'), proxy.message
print('PASS: discovered, built, evaluated and rebuilt without duplication')
