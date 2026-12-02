"""Exercise matching and safeguards in a temporary Maya standalone scene."""
import os
import sys
import maya.standalone
maya.standalone.initialize(name='python')
import maya.cmds as cmds
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skeleton import selected_drv_to_env_parent_dialog as tool

root = cmds.createNode('joint', name='env_root')
env = cmds.createNode('joint', name='part_env', parent=root)
driver = cmds.createNode('joint', name='part_drv_jnt')
driver = cmds.ls(driver, long=True)[0]
result = tool.compare(root, [driver], '_drv_jnt', '_env')
assert result[0]['status'] == 'READY', result
cmds.parentConstraint(driver, env, maintainOffset=True)
result = tool.compare(root, [driver], '_drv_jnt', '_env')
assert result[0]['status'] == 'SKIP' and 'Already' in result[0]['reason'], result
cmds.delete(cmds.listRelatives(env, children=True, type='parentConstraint'))
cmds.setAttr(env + '.rotateX', lock=True)
result = tool.compare(root, [driver], '_drv_jnt', '_env')
assert result[0]['status'] == 'SKIP' and 'Locked' in result[0]['reason'], result
print('PASS: matching, existing constraint, locked channel')
maya.standalone.uninitialize()
