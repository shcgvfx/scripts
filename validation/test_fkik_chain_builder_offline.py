"""Offline behaviour test for controller/fkik_chain_builder.py.

Maya modules are replaced with stubs so the pure functions can be exercised
without Maya. Nothing in the scene is touched.
"""
import json
import math
import os
import sys
import types

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTROLLER = os.path.join(SCRIPTS, 'controller')
USER_SETUP = os.path.join(os.environ.get('USERPROFILE', ''), 'Documents', 'maya',
                          '2027', 'scripts', 'userSetup.py')
RESULTS = os.path.join(SCRIPTS, 'validation', 'results', 'fkik_chain_builder_offline_test.json')


class MVector:
    """Minimal stand-in for maya.api.OpenMaya.MVector."""

    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = float(x), float(y), float(z)

    def __add__(self, other):
        return MVector(self.x + other.x, self.y + other.y, self.z + other.z)

    def __sub__(self, other):
        return MVector(self.x - other.x, self.y - other.y, self.z - other.z)

    def __mul__(self, other):
        if isinstance(other, MVector):
            return self.x * other.x + self.y * other.y + self.z * other.z
        return MVector(self.x * other, self.y * other, self.z * other)

    def length(self):
        return math.sqrt(self.x ** 2 + self.y ** 2 + self.z ** 2)

    def normal(self):
        length = self.length()
        return MVector(self.x / length, self.y / length, self.z / length)


def install_stubs():
    maya = types.ModuleType('maya')
    cmds = types.ModuleType('maya.cmds')
    api = types.ModuleType('maya.api')
    om = types.ModuleType('maya.api.OpenMaya')
    ui = types.ModuleType('maya.OpenMayaUI')
    pyside = types.ModuleType('PySide6')
    widgets = types.ModuleType('PySide6.QtWidgets')
    shiboken = types.ModuleType('shiboken6')
    om.MVector = MVector
    ui.MQtUtil = types.SimpleNamespace(mainWindow=lambda: None)
    widgets.QDialog = object
    widgets.QVBoxLayout = object
    widgets.QFormLayout = object
    widgets.QHBoxLayout = object
    widgets.QLabel = object
    widgets.QLineEdit = object
    widgets.QPushButton = object
    widgets.QDoubleSpinBox = object
    widgets.QMessageBox = object
    widgets.QWidget = object
    shiboken.wrapInstance = lambda pointer, cls: None
    maya.cmds = cmds
    maya.api = api
    maya.OpenMayaUI = ui
    api.OpenMaya = om
    pyside.QtWidgets = widgets
    sys.modules.update({
        'maya': maya, 'maya.cmds': cmds, 'maya.api': api,
        'maya.api.OpenMaya': om, 'maya.OpenMayaUI': ui,
        'PySide6': pyside, 'PySide6.QtWidgets': widgets, 'shiboken6': shiboken,
    })


def main():
    install_stubs()
    if CONTROLLER not in sys.path:
        sys.path.insert(0, CONTROLLER)
    import fkik_chain_builder as tool

    results = []

    def check(name, ok, detail=''):
        results.append({'name': name, 'ok': bool(ok), 'detail': str(detail)})

    check('joint_base strips the driver suffix',
          tool.joint_base('L_shoulder_drv_jnt') == 'L_shoulder',
          tool.joint_base('L_shoulder_drv_jnt'))
    check('joint_base keeps a plain name', tool.joint_base('M_spine1') == 'M_spine1')
    check('translation matrix keeps the position',
          tool.translation_matrix((1.0, 2.0, 3.0))[12:15] == [1.0, 2.0, 3.0])
    check('F letter has three strokes', len(tool.letter_strokes('F', 0, 1, 1, 0.1)) == 3)
    check('R letter has five strokes', len(tool.letter_strokes('R', 0, 1, 1, 0.1)) == 5)

    identity = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
                0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]
    shifted = list(identity)
    shifted[12], shifted[13], shifted[14] = 3.0, -2.0, 5.0
    mapped = tool.control_target_matrix(identity, identity, shifted)
    check('control target matrix maps a rigid offset',
          all(abs(a - b) < 1e-9 for a, b in zip(mapped, shifted)), mapped)
    check('world matrices match', tool.world_matrices_match(identity, list(identity)))
    check('world matrices differ', not tool.world_matrices_match(identity, shifted))

    library = tool.pose_library_update('', 'original', [{'uuid': 'A', 'path': '|a', 'values': {}}])
    check('pose library round trip',
          tool.pose_library_get(library, 'original')[0]['uuid'] == 'A')
    check('pose filter keeps wanted ids',
          len(tool.filter_pose(tool.pose_library_get(library, 'original'), ['A'])) == 1)

    pole = tool.pole_position((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 0.0, 2.0), 1.0)
    check('pole position leaves the chain axis', abs(pole[2]) > 1e-6 or abs(pole[1]) > 1e-6, pole)
    bent = tool.pole_position((0.0, 0.0, 0.0), (1.0, 0.0, 1.0), (0.0, 0.0, 2.0), 1.0)
    check('pole position follows the bend side', bent[0] > 0.5, bent)
    straight = tool.pole_position((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 2.0, 0.0), 1.0)
    check('pole position works for a straight chain',
          all(abs(v) < 10 for v in straight), straight)

    block = tool.user_setup_block()
    check('block has both markers',
          tool.USER_SETUP_BEGIN in block and tool.USER_SETUP_END in block)
    check('block imports the module', 'import fkik_chain_builder' in block)
    setup = open(USER_SETUP, encoding='utf-8').read() if os.path.exists(USER_SETUP) else ''
    start = setup.find(tool.USER_SETUP_BEGIN)
    end = setup.find(tool.USER_SETUP_END)
    installed = setup[start:end + len(tool.USER_SETUP_END)].replace('\r\n', '\n') if start != -1 else ''
    check('installed block matches the module block',
          installed == block.rstrip('\n'), installed[:120])

    # Saved metadata: the current attribute names win, the older names still read.
    class FakeCmds:
        def __init__(self, attrs, plugs):
            self.attrs, self.plugs, self.deleted = dict(attrs), dict(plugs), []

        def getAttr(self, plug):
            if plug not in self.attrs:
                raise RuntimeError('No such attribute: ' + plug)
            return self.attrs[plug]

        def ls(self, pattern, **kwargs):
            return list(self.plugs.get(pattern, []))

        def attributeQuery(self, attr, node=None, exists=False):
            return (node + '.' + attr) in self.attrs

        def addAttr(self, node, longName=None, dataType=None):
            self.attrs[node + '.' + longName] = None

        def setAttr(self, plug, value=None, type=None):
            self.attrs[plug] = value

        def deleteAttr(self, plug):
            self.deleted.append(plug)
            self.attrs.pop(plug, None)

    real_cmds = tool.cmds
    tool.capture_pose = lambda controls: []
    fake = FakeCmds({'|rig.' + tool.LEGACY_RIG_ATTRIBUTE: '{"version": 2}'}, {})
    tool.cmds = fake
    plug, value = tool.read_saved_attribute('|rig', tool.RIG_ATTRIBUTE,
                                            tool.LEGACY_RIG_ATTRIBUTE)
    check('older attribute name still reads',
          plug.endswith('.' + tool.LEGACY_RIG_ATTRIBUTE) and value == '{"version": 2}', plug)
    fake.attrs['|rig.' + tool.RIG_ATTRIBUTE] = '{"version": 2, "new": true}'
    plug, value = tool.read_saved_attribute('|rig', tool.RIG_ATTRIBUTE,
                                            tool.LEGACY_RIG_ATTRIBUTE)
    check('current attribute name wins', plug.endswith('.' + tool.RIG_ATTRIBUTE)
          and value.endswith('"new": true}'), plug)
    try:
        tool.read_saved_attribute('|rig', 'seamlessMissing', 'olderMissing')
        check('missing attribute raises', False)
    except ValueError:
        check('missing attribute raises', True)

    fake.plugs = {'*.' + tool.RIG_ATTRIBUTE: ['|rig.' + tool.RIG_ATTRIBUTE],
                  '*.' + tool.LEGACY_RIG_ATTRIBUTE: ['|rig.' + tool.LEGACY_RIG_ATTRIBUTE,
                                                      '|old.' + tool.LEGACY_RIG_ATTRIBUTE]}
    check('rig roots list every container once', tool.rig_roots() == ['|rig', '|old'],
          tool.rig_roots())

    fake = FakeCmds({'|rig.' + tool.LEGACY_RIG_ATTRIBUTE: '{}',
                     '|rig.' + tool.LEGACY_POSE_ATTRIBUTE: '{}'}, {})
    tool.cmds = fake
    tool.write_rig_metadata('|rig', {'version': 2}, [])
    check('metadata is written to the current names',
          json.loads(fake.attrs['|rig.' + tool.RIG_ATTRIBUTE]) == {'version': 2}
          and '|rig.' + tool.POSE_ATTRIBUTE in fake.attrs, sorted(fake.attrs))
    check('older attribute copies are removed',
          sorted(fake.deleted) == sorted(['|rig.' + tool.LEGACY_RIG_ATTRIBUTE,
                                          '|rig.' + tool.LEGACY_POSE_ATTRIBUTE]), fake.deleted)
    tool.cmds = real_cmds

    failed = [entry for entry in results if not entry['ok']]
    report = {'result': 'PASS' if not failed else 'FAIL', 'checks': results}
    os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
    with open(RESULTS, 'w', encoding='utf-8') as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    for entry in results:
        print('{}: {}{}'.format('ok' if entry['ok'] else 'FAIL', entry['name'],
                                '' if entry['ok'] else ' -> ' + entry['detail']))
    print('result:', report['result'])
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
