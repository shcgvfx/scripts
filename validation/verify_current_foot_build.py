"""Build on the actual caller-specified chain temporarily, then undo."""
import importlib.util
import json
import traceback
from pathlib import Path
import maya.cmds as c
hip,toe,*mode = ARGUMENTS
path = Path(__file__).resolve().parents[1]/'controller/build_foot_rig.py'
spec = importlib.util.spec_from_file_location('current_foot_build_check',str(path))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
chain = module._chain(hip,toe)
before = {n:c.xform(n,q=True,ws=True,m=True) for n in chain}
nodes = set(c.ls(long=True))
modified = c.file(q=True,modified=True)
namespace = 'mcaCurrentFootVerification'
while c.namespace(exists=namespace):
    namespace += 'X'
result = {}
built = False
try:
    if mode == ['inputs']:
        original_build = module.build_foot_rig
        def isolated_build(h,t,requested_namespace,bank_mode):
            return original_build(h,t,namespace,bank_mode)
        module.build_foot_rig = isolated_build
        result['build'] = module.build_input_chain(chain)
    else:
        result['build'] = module.build_foot_rig(hip,toe,namespace,'keep')
    built = True
    result['positions'] = {n:c.xform(n,q=True,ws=True,t=True) for n in chain}
    if mode == ['inputs']:
        import math
        align = module._alignment()
        plan = align.make_plan(chain[2],chain[3],chain[4],result['build']['root'],'heel_pivot')
        for n,p in plan['targets'].items():
            assert math.dist(align.position(n),p)<1e-5, n
        roles = plan['roles']
        pivot,heel,cbank,ebank = [align.position(roles[r]) for r in ('Pivot','Heel','CBank','EBank')]
        assert abs(math.dist(pivot,cbank)-math.dist(pivot,ebank))<1e-5
        dot = sum((cbank[i]-ebank[i])*(pivot[i]-heel[i]) for i in (0,2))
        assert abs(dot)<1e-5, dot
        result['input_path_and_original_coordinates'] = True
        result['banks_equal_distance_and_perpendicular'] = True
    result['passed'] = True
except Exception:
    result['error'] = traceback.format_exc()
finally:
    if built:
        c.undo()
    c.file(modified=modified)
result['nodes_restored'] = set(c.ls(long=True))==nodes
result['matrices_restored'] = all(max(abs(a-b) for a,b in zip(m,c.xform(n,q=True,ws=True,m=True)))<1e-5 for n,m in before.items())
destination = Path(__file__).resolve().parent/'results/current_foot_build_verification.json'
destination.write_text(json.dumps(result,indent=2),encoding='utf-8')
_mcp_maya_results = json.dumps(result)
