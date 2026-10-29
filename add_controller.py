import maya.cmds as cmds

for jnt in cmds.ls(sl=1):
    ctrl, x = cmds.circle(nr=(1,0,0), name=f"{jnt.rsplit('_', 1)[0]}_ctrl")
    cmds.delete(x)
    
    offset = cmds.createNode("transform", name = f"{jnt.rsplit('_',1)[0]}_offset")
    placement = cmds.createNode("transform", name = f"{jnt.rsplit('_',1)[0]}_placement")
    
    cmds.parent(offset, placement)
    cmds.parent(ctrl, offset)
    cmds.matchTransform(offset, jnt)
    