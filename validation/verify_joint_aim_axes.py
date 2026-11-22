"""Maya 2024/2027 standalone: signed aim axes and per-child Object Up."""
import importlib.util
from pathlib import Path
import maya.standalone
maya.standalone.initialize(name='python')
import maya.cmds as cmds
root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('aim', root / 'skeleton/aim_joint_dialog.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
count = 0
for aim in m.AXES:
    for up in m.AXES:
        if aim[-1] == up[-1]:
            continue
        cmds.file(new=True, force=True)
        cmds.undoInfo(state=True)
        nodes = [cmds.joint(position=p) for p in ((0,0,0),(2,3,1),(4,2,5),(7,1,3))]
        ids = [m._uuid(n) for n in nodes]
        original = [m._matrix(n) for n in nodes]
        cmds.select(clear=True)
        report = m.aim_selected_joints(joints=nodes, aim_axis=aim, up_axis=up, up_mode='child_axis')
        assert sum(r.startswith('AIM') for r in report) == 3
        assert not cmds.ls(type='aimConstraint')
        assert not cmds.ls('mcaAimTarget*', 'mcaAimUp*')
        for i, uid in enumerate(ids):
            node = m._path(uid)
            now = m._matrix(node)
            assert max(abs(a-b) for a,b in zip(now[12:15], original[i][12:15])) < 1e-5
            if i < 3:
                assert max(abs(v) for v in cmds.getAttr(node+'.rotate')[0]) < 1e-5
                idx = 'XYZ'.index(up[-1])*4
                actual = m.om.MVector(*now[idx:idx+3]).normal()
                if up.startswith('-'): actual *= -1
                expected = m.om.MVector(*original[i+1][idx:idx+3]).normal()
                if up.startswith('-'): expected *= -1
                direction = (m.om.MVector(*original[i+1][12:15])-m.om.MVector(*now[12:15])).normal()
                expected = (expected-direction*(direction*expected)).normal()
                assert actual*expected > 1-1e-5
        cmds.undo()
        for uid, saved in zip(ids, original):
            assert max(abs(a-b) for a,b in zip(m._matrix(m._path(uid)),saved)) < 1e-5
        count += 1
print('PASS:', count, 'signed axis combinations, explicit input, per-child Object Up, freeze, cleanup, Undo')
