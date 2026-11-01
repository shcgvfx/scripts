"""Temporarily verify existing-rig correction, then undo and compare scene."""
import importlib.util
import json
from pathlib import Path
import maya.cmds as c

root, ankle, ball, toe, bank = ARGUMENTS
path = Path(__file__).resolve().parents[1] / 'controller/align_foot_rig.py'
spec = importlib.util.spec_from_file_location('foot_alignment_check', str(path))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
nodes = c.ls(type='transform', long=True) + c.ls(type='joint', long=True) + c.ls(type='ikHandle', long=True)
nodes = list(set(nodes))
before = {n: c.xform(n, q=True, ws=True, m=True) for n in nodes}
links = {n: sorted(c.listConnections(n, c=True, p=True) or []) for n in nodes}
selection, modified = c.ls(sl=True, long=True), c.file(q=True, modified=True)
applied = False
try:
    plan = mod.align_foot_rig(ankle, ball, toe, root, bank, dry_run=False)
    applied = True
    for node, old in links.items():
        assert sorted(c.listConnections(node, c=True, p=True) or []) == old, node
    checked = {n: c.xform(n, q=True, ws=True, t=True) for n in plan['targets']}
finally:
    if applied:
        c.undo()
    c.select(selection, r=True) if selection else c.select(clear=True)
    c.file(modified=modified)
for n, matrix in before.items():
    assert max(abs(a-b) for a, b in zip(matrix, c.xform(n,q=True,ws=True,m=True))) < 1e-5, n
result = {'passed': True, 'targets': checked, 'connections_preserved': True,
          'undo_restored_scene': True}
destination = Path(__file__).resolve().parent / 'results/foot_alignment_verification.json'
destination.write_text(json.dumps(result, indent=2), encoding='utf-8')
_mcp_maya_results = json.dumps(result)
