"""Maya 2024/2027 standalone: Ball-frame alignment and RotationControl geometry."""
import importlib.util
import json
import math
from pathlib import Path
import maya.standalone
maya.standalone.initialize(name='python')
import maya.cmds as c
import maya.api.OpenMaya as om

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('foot_rotation_check', str(root/'controller/build_foot_rig.py'))
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
c.undoInfo(state=True)
checks = []
for side, sign in (('l', 1), ('r', -1)):
    c.file(new=True, force=True)
    c.select(clear=True)
    joints = [c.joint(name=side+'_rotationFixture#', position=(sign*x,y,z))
              for x,y,z in ((15,100,0),(16,55,5),(18,12,-10),(20,4,2),(22,1,12))]
    c.joint(joints[0], e=True, orientJoint='xyz', secondaryAxisOrient='yup', children=True, zeroScaleOrient=True)
    points = [c.xform(j,q=True,ws=True,t=True) for j in joints]
    ball = c.xform(joints[3],q=True,ws=True,m=True)
    expected_axes = [-om.MVector(ball[8:11]).normal(), om.MVector(ball[4:7]).normal(), om.MVector(ball[0:3]).normal()]
    result = builder.build_foot_rig(joints[0], joints[-1], 'rotationVerification', 'heel_pivot')
    ctrl = result['controls']['rotate']
    pv = result['controls']['pole']
    assert math.dist(c.xform(pv,q=True,ws=True,t=True),c.xform(result['pole_group'],q=True,ws=True,t=True))<1e-5
    assert max(abs(v) for v in c.getAttr(pv+'.translate')[0])<1e-5
    pv_matrix = c.xform(pv,q=True,ws=True,m=True)
    pv_shapes = c.listRelatives(pv,shapes=True,fullPath=True)
    pv_cvs = {s:c.xform(s+'.cv[*]',q=True,ws=True,t=True) for s in pv_shapes}
    # Recreate an off-center group, retaining controller world placement,
    # then exercise the same fix used by build and PV repair.
    gp = c.xform(result['pole_group'],q=True,ws=True,t=True)
    c.xform(result['pole_group'],ws=True,t=[gp[0]+7,gp[1]-3,gp[2]+11])
    c.xform(pv,ws=True,m=pv_matrix)
    builder._center_pole_group(pv,result['pole_group'])
    assert max(abs(a-b) for a,b in zip(pv_matrix,c.xform(pv,q=True,ws=True,m=True)))<1e-5
    for s,coords in pv_cvs.items():
        assert max(abs(a-b) for a,b in zip(coords,c.xform(s+'.cv[*]',q=True,ws=True,t=True)))<1e-5
    matrix = c.xform(ctrl,q=True,ws=True,m=True)
    for index,i in enumerate((0,4,8)):
        assert (om.MVector(matrix[i:i+3]).normal()-expected_axes[index]).length()<1e-6
    assert max(abs(v) for v in c.getAttr(ctrl+'.rotate')[0])<1e-6
    shapes = c.listRelatives(ctrl,shapes=True,type='nurbsCurve')
    assert len(shapes)==8, len(shapes)
    for j,p in zip(joints,points):
        assert math.dist(c.xform(j,q=True,ws=True,t=True),p)<1e-3
    pivot = builder._alignment().make_plan(joints[2],joints[3],joints[4],result['root'])['roles']['Pivot']
    roles = builder._alignment().make_plan(joints[2],joints[3],joints[4],result['root'])['roles']
    # Check physical rotation axes, including the joint hierarchy driven by
    # each channel, rather than only checking channel values/connections.
    for axis_index,channel in enumerate('XYZ'):
        for angle in (-0.5,0.5):
            before = {n:om.MMatrix(c.xform(n,q=True,ws=True,m=True)) for n in roles.values()}
            c.setAttr(ctrl+'.rotate'+channel,angle)
            moving = 0
            expected = expected_axes[axis_index]
            for n,old in before.items():
                new = om.MMatrix(c.xform(n,q=True,ws=True,m=True))
                delta = om.MTransformationMatrix(old.inverse()*new).rotation(asQuaternion=True)
                direction,radians = delta.asAxisAngle()
                if abs(math.sin(radians/2))>1e-6:
                    assert abs(direction.normal()*expected)>0.9999,(channel,n,list(direction),list(expected))
                    moving += 1
            assert moving, channel
            c.setAttr(ctrl+'.rotate'+channel,0)
    c.setAttr(ctrl+'.rotateY',7)
    assert abs(c.getAttr(pivot+'.rotateY')-7)<1e-5
    c.setAttr(ctrl+'.rotateY',0)
    toe_handle = result['handles'][2]
    rest_toe = c.xform(toe_handle,q=True,ws=True,t=True)
    for weight in (0,0.5,1):
        c.setAttr(ctrl+'.Weight',weight)
        for angle in (-45,-30,-15,0,15,30,45):
            c.setAttr(ctrl+'.rotateX',angle)
            position = c.xform(toe_handle,q=True,ws=True,t=True)
            assert position[1]>=-1e-5,(side,weight,angle,position)
            if angle>=0:
                assert math.dist(position,rest_toe)<1e-4,(side,weight,angle,position,rest_toe)
            else:
                assert position[1]>rest_toe[1],(side,angle,position,rest_toe)
            assert abs(c.getAttr(roles['Heel']+'.rotateX')-min(angle,0))<1e-5
            assert abs(c.getAttr(roles['Toe']+'.rotateX')-max(angle,0)*weight)<1e-5
            assert abs(c.getAttr(roles['Ball']+'.rotateX')-max(angle,0)*(1-weight))<1e-5
    c.setAttr(ctrl+'.rotateX',0)
    checks.append({'side':side,'mapping':['-Ball Z','+Ball Y','+Ball X'],'physical_axes_verified_both_signs':True,'zero_rotate_channels':True,
                   'rotation_control_shapes':len(shapes),'initial_pose_preserved':True,'rotate_graph_evaluates':True,
                   'pv_group_origin_matches_control':True,'pv_shape_world_positions_preserved':True,
                   'toe_ground_clearance_verified':True,'weights_tested':[0,0.5,1],'roll_degrees_tested':[-45,-30,-15,0,15,30,45]})
output = {'passed':True,'checks':checks}
(root/'validation/results/foot_rotation_control.json').write_text(json.dumps(output,indent=2),encoding='utf-8')
print(json.dumps(output))
maya.standalone.uninitialize()
