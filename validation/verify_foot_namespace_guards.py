"""Synthetic namespace cleanup checks; undo all fixture changes."""
import importlib.util
import json
from pathlib import Path
import maya.cmds as c
path = Path(__file__).resolve().parents[1]/'controller/build_foot_rig.py'
spec = importlib.util.spec_from_file_location('foot_namespace_guards',str(path))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
before = set(c.ls(long=True))
selection,modified = c.ls(sl=True,long=True) or [],c.file(q=True,modified=True)
ns = 'mcaFootNamespaceGuard'
while c.namespace(exists=':'+ns):
    ns += 'X'
passed = []
c.undoInfo(openChunk=True,chunkName='Temporary namespace guard fixture')
try:
    c.namespace(add=':'+ns)
    node = c.createNode('blendColors',name=ns+':blendColors1')
    outside = c.createNode('transform',name='mcaFootNamespaceOutside#')
    c.connectAttr(node+'.outputR',outside+'.translateX')
finally:
    c.undoInfo(closeChunk=True)
try:
    try:
        module._namespace_reuse_nodes(ns)
    except RuntimeError as error:
        assert 'connected outside' in str(error)
        passed.append('external_connection_protected')
    else:
        raise AssertionError('External connection was not protected')
finally:
    c.undo()
c.undoInfo(openChunk=True,chunkName='Temporary unknown namespace node')
try:
    c.namespace(add=':'+ns)
    c.createNode('network',name=ns+':customData')
finally:
    c.undoInfo(closeChunk=True)
try:
    try:
        module.clear_unused_namespace(ns)
    except RuntimeError as error:
        assert 'unrelated nodes' in str(error)
        passed.append('unrelated_node_protected')
    else:
        raise AssertionError('Unrelated namespace node was deleted')
finally:
    c.undo()
c.undoInfo(openChunk=True,chunkName='Temporary cleanup namespace')
try:
    c.namespace(add=':'+ns)
    c.createNode('blendColors',name=ns+':blendColors1')
    c.ikSolver(name=ns+':footRPsolver',solverType='ikRPsolver')
finally:
    c.undoInfo(closeChunk=True)
cleaned = False
try:
    assert len(module._namespace_reuse_nodes(ns))==2
    module.clear_unused_namespace(ns)
    cleaned = True
    assert not c.namespace(exists=':'+ns)
    passed.append('explicit_cleanup_removes_namespace_and_leftovers')
finally:
    if cleaned:
        c.undo()
        assert len(module._namespace_reuse_nodes(ns))==2
        passed.append('cleanup_undo_restores_leftovers')
    c.undo()
assert set(c.ls(long=True))==before
c.select(selection,r=True) if selection else c.select(clear=True)
c.file(modified=modified)
result = {'passed':True,'checks':passed,'original_scene_restored':True}
destination = Path(__file__).resolve().parent/'results/foot_namespace_guard_verification.json'
destination.write_text(json.dumps(result,indent=2),encoding='utf-8')
_mcp_maya_results = json.dumps(result)
