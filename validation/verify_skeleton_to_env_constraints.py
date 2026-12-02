"""Standalone Maya test; creates an in-memory scene only."""
import os
import sys
import maya.standalone
maya.standalone.initialize(name="python")
import maya.cmds as cmds

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skeleton import skeleton_to_env_constraints_dialog as tool

source_root = cmds.group(empty=True, name="test_source")
env_root = cmds.group(empty=True, name="test_env")
driver = cmds.createNode("transform", name="test_driver")
source = cmds.createNode("joint", name="part_drv_jnt", parent=source_root)
env = cmds.createNode("joint", name="part_env", parent=env_root)
cmds.parentConstraint(driver, source, maintainOffset=True)
rows = tool.compare(source_root, env_root, "_drv_jnt", "_env")
assert len(rows) == 1 and rows[0]['status'] == 'READY', rows
other = cmds.createNode("joint", name="other_drv_jnt", parent=source_root)
cmds.orientConstraint(driver, other, maintainOffset=True)
selected_rows = tool.compare("", env_root, "_drv_jnt", "_env", [source])
assert len(selected_rows) == 1 and selected_rows[0]['source'].endswith('|part_drv_jnt'), selected_rows
cmds.parentConstraint(source, env, maintainOffset=True)
rows = tool.compare("", env_root, "_drv_jnt", "_env", [source])
assert rows[0]['status'] == 'SKIP' and 'Already connected' in rows[0]['reason'], rows
cmds.delete(cmds.listRelatives(env, children=True, type="parentConstraint"))
cmds.setAttr(env + '.translateX', lock=True)
rows = tool.compare("", env_root, "_drv_jnt", "_env", [source])
assert rows[0]['status'] == 'SKIP' and 'Locked or connected' in rows[0]['reason'], rows
print('PASS: ready, selected only, existing connection, locked channel')
maya.standalone.uninitialize()
