import maya.standalone
maya.standalone.initialize(name="python")
import maya.cmds as c
import runpy
m=runpy.run_path(r"C:/Users/tkd14/Documents/mca_preferences/MCAEditor/scripts/skeleton/aim_joint_dialog.py",run_name="test")
outputs=[]
for sign in (1,-1):
 c.file(new=True,force=True)
 a=c.joint(position=(0,0,0))
 b=c.joint(position=(3,4,2))
 c.setAttr(a+".rotate",17,23,31)
 before=c.xform(b,q=True,ws=True,m=True)
 c.select(a)
 m["aim_selected_joints"](sign)
 after=c.xform(b,q=True,ws=True,m=True)
 assert max(abs(x-y) for x,y in zip(before,after))<1e-5
 outputs.append(c.xform(a,q=True,ws=True,m=True))
assert max(abs(outputs[0][i]-outputs[1][i]) for i in range(3))<1e-5
assert max(abs(outputs[0][i]+outputs[1][i]) for i in range(4,11) if i!=7)<1e-5
print("PASS: both signs, fixed X, reversed Y/Z, child matrix preserved")
