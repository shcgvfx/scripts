"""Read-only verification of selection resolution; names supplied by caller."""
import importlib.util
import json
from pathlib import Path
import maya.cmds as c

root, hip, ankle, ball, toe = ARGUMENTS
path = Path(__file__).resolve().parents[1] / 'controller/align_foot_rig.py'
spec = importlib.util.spec_from_file_location('foot_selection_check', str(path))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
expected = {key: module.unique(value) for key, value in
            zip(('rig_root','ankle','ball','toe'), (root,ankle,ball,toe))}
before = set(c.ls(long=True))
selection = c.ls(sl=True,long=True) or []
cases = [[root], [root,hip], [ankle,root], [toe,root,ball,ankle],
         [root,hip]+(c.listRelatives(root,ad=True,fullPath=True) or [])]
for case in cases:
    assert module.selection_inputs(case) == expected, case
for case in ([hip], []):
    try:
        module.selection_inputs(case)
    except RuntimeError:
        pass
    else:
        raise AssertionError('Invalid selection accepted: '+str(case))
assert set(c.ls(long=True)) == before
assert (c.ls(sl=True,long=True) or []) == selection
result = {'passed':True, 'hip_selection':True, 'ankle_selection':True,
          'group_only_via_ik':True,
          'unordered_three_joints':True, 'drag_with_descendants':True,
          'incomplete_selection_rejected':True, 'scene_and_selection_unchanged':True}
destination = Path(__file__).resolve().parent / 'results/foot_selection_verification.json'
destination.write_text(json.dumps(result,indent=2),encoding='utf-8')
_mcp_maya_results = json.dumps(result)
