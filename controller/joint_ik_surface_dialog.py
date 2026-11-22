"""Maya 2024/2027. Select start/end joints, then run this file in a Python tab.

Surface is a creation-time snapshot. Distance is measured from the chosen
interior joint, along (polygon area centroid -> joint), in scene units.
Size is the full controller CV bounding-box width in scene units.
"""
import math
import re
import runpy
from pathlib import Path

from maya import cmds
from maya.api import OpenMaya as om

WINDOW = 'mcaJointIKSurfaceDialog'


def joint_chain(start, end):
    resolved = []
    for node in (start, end):
        found = cmds.ls(node, long=True, type='joint') or []
        if len(found) != 1:
            raise ValueError('Each input must identify exactly one joint.')
        resolved.append(found[0])
    start, end = resolved
    chain = [end]
    while chain[-1] != start:
        parent = cmds.listRelatives(chain[-1], parent=True, fullPath=True) or []
        if not parent or cmds.nodeType(parent[0]) != 'joint':
            raise ValueError('End must descend from Start through joints only.')
        chain.append(parent[0])
    chain.reverse()
    if len(chain) < 3:
        raise ValueError('At least three joints are needed for a polygon surface.')
    return chain


def surface_geometry(points):
    p = [om.MVector(*v) for v in points]
    scale = max((v - p[0]).length() for v in p)
    eps = max(scale * 1e-7, 1e-10)
    for i, a in enumerate(p):
        if any((a - b).length() <= eps for b in p[i + 1:]):
            raise ValueError('Coincident joint positions cannot form this polygon.')
    normal = om.MVector()
    for a, b in zip(p, p[1:] + p[:1]):
        normal += (a - p[0]) ^ (b - p[0])
    if normal.length() <= eps * scale:
        raise ValueError('Joint positions are collinear or polygon area is zero.')
    normal.normalize()
    if any(abs((v - p[0]) * normal) > eps * 10 for v in p):
        raise ValueError('Joints are not coplanar. A single flat face is required.')
    x = (p[1] - p[0]).normal()
    y = normal ^ x
    uv = [((v - p[0]) * x, (v - p[0]) * y) for v in p]
    def cross(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def on(a, b, c):
        return (abs(cross(a,b,c)) <= eps*scale and
                min(a[0],b[0])-eps <= c[0] <= max(a[0],b[0])+eps and
                min(a[1],b[1])-eps <= c[1] <= max(a[1],b[1])+eps)
    for i in range(len(p)):
        for j in range(i+1, len(p)):
            if j == i+1 or (i == 0 and j == len(p)-1):
                continue
            a,b = uv[i],uv[(i+1)%len(p)]
            c,d = uv[j],uv[(j+1)%len(p)]
            if (cross(a,b,c)*cross(a,b,d) < 0 and cross(c,d,a)*cross(c,d,b) < 0) or any(
                    (on(a,b,c),on(a,b,d),on(c,d,a),on(c,d,b))):
                raise ValueError('Joint order creates a self-intersecting polygon.')
    weight = 0.0
    centroid = om.MVector()
    for i in range(1, len(p)-1):
        area = ((p[i]-p[0]) ^ (p[i+1]-p[0])) * normal
        centroid += (p[0]+p[i]+p[i+1]) * (area/3.0)
        weight += area
    centroid /= weight
    index = min(range(1, len(p)-1), key=lambda i: (p[i]-centroid).length())
    direction = p[index]-centroid
    if direction.length() <= eps:
        raise ValueError('Center joint coincides with polygon centroid; direction is undefined.')
    return centroid, normal, index, direction.normal()


def find_preset():
    roots = [Path(cmds.internalVar(userScriptDir=True)),
             Path.home() / 'Documents/maya/scripts']
    import sys
    roots.extend(Path(v) for v in sys.path if v)
    for root in roots:
        for folder in (root / 'curveRecreator/Curves', root / 'Curves'):
            for name in ('MoveControl.py', 'moveController.py'):
                path = folder / name
                if path.is_file():
                    return path
    raise ValueError('curveRecreator MoveControl.py preset was not found.')


def build(start, end, distance=20.0, size=15.0, controller=True,
          pole_vector=True, prefix=''):
    if not math.isfinite(distance) or not math.isfinite(size) or size <= 0:
        raise ValueError('Distance must be finite and size must be positive.')
    if pole_vector and not controller:
        raise ValueError('Pole vector requires a controller.')
    chain = joint_chain(start, end)
    points = [cmds.xform(j, query=True, worldSpace=True, translation=True) for j in chain]
    centroid, normal, index, direction = surface_geometry(points)
    preset = find_preset() if controller else None
    # Overlapping IK solvers must not be silently stacked on an existing rig.
    for handle in cmds.ls(type='ikHandle', long=True) or []:
        affected = cmds.ikHandle(handle, query=True, jointList=True) or []
        affected = cmds.ls(affected, long=True) if affected else []
        if set(chain[:-1]).intersection(affected):
            raise ValueError('Existing IK overlaps this chain: ' + handle)
    prefix = re.sub(r'[^a-zA-Z0-9_]', '_', prefix.strip() or chain[-1].split('|')[-1].split(':')[-1])
    if prefix[:1].isdigit():
        prefix = 'rig_' + prefix
    if not cmds.undoInfo(query=True, state=True):
        raise ValueError('Enable Undo before creating the rig.')
    selection = cmds.ls(selection=True, long=True) or []
    group = None
    cmds.undoInfo(openChunk=True, chunkName='JointIKSurface')
    try:
        group = cmds.group(empty=True, name=prefix+'_ikSurface_grp')
        mesh = cmds.polyCreateFacet(point=points, constructionHistory=False,
                                    name=prefix+'_joint_surface')[0]
        mesh = cmds.parent(mesh, group)[0]
        handle, effector = cmds.ikHandle(startJoint=chain[0], endEffector=chain[-1],
                                        solver='ikRPsolver', name=prefix+'_ikh')
        handle = cmds.parent(handle, group)[0]
        result = dict(group=group, surface=mesh, ik_handle=handle, effector=effector,
                      center_joint=chain[index], controller=None)
        if controller:
            namespace = runpy.run_path(str(preset), run_name='__curve_preset__')
            created = namespace.get('list')
            if not isinstance(created, list) or not created or not cmds.objExists(created[0]):
                raise RuntimeError('MoveControl preset did not return its curve list.')
            ctrl = cmds.rename(created[0], prefix+'_move_ctrl')
            shapes = cmds.listRelatives(ctrl, shapes=True, fullPath=True, type='nurbsCurve') or []
            if not shapes:
                raise RuntimeError('MoveControl has no curve shapes.')
            cvs = [cv for s in shapes for cv in cmds.ls(s+'.cv[*]', flatten=True)]
            coords = [cmds.pointPosition(cv, local=True) for cv in cvs]
            width = max(max(v[a] for v in coords)-min(v[a] for v in coords) for a in range(3))
            if width <= 1e-10:
                raise RuntimeError('MoveControl preset has zero size.')
            center = [(max(v[a] for v in coords)+min(v[a] for v in coords))/2 for a in range(3)]
            for cv, v in zip(cvs, coords):
                cmds.xform(cv, objectSpace=True, translation=[(v[a]-center[a])*size/width for a in range(3)])
            offset = cmds.group(empty=True, name=prefix+'_move_offset', parent=group)
            ctrl = cmds.parent(ctrl, offset)[0]
            cmds.setAttr(ctrl+'.rotateX', 90.0)
            # MoveControl lies in XZ; local Y is the polygon normal, local Z points outward.
            z = direction
            x = (normal ^ z).normal()
            pos = om.MVector(*points[index]) + direction*distance
            cmds.xform(offset, worldSpace=True, matrix=[
                x.x,x.y,x.z,0, normal.x,normal.y,normal.z,0,
                z.x,z.y,z.z,0, pos.x,pos.y,pos.z,1])
            result.update(controller=ctrl, offset=offset)
            if pole_vector:
                result['pole_vector'] = cmds.poleVectorConstraint(ctrl, handle)[0]
        cmds.select(result['controller'] or handle, replace=True)
    except Exception:
        cmds.undoInfo(closeChunk=True)
        if group is not None:
            cmds.undo()
        if selection:
            cmds.select(selection, replace=True)
        raise
    else:
        cmds.undoInfo(closeChunk=True)
    return result


class JointIKSurfaceDialog:
    def __init__(self):
        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)
        cmds.window(WINDOW, title='Joint IK + Surface + Move Controller [D20 / PV ON / End Name / RX90 / Size15]', widthHeight=(540, 390))
        cmds.columnLayout(adjustableColumn=True, rowSpacing=9)
        cmds.text(label='Select start, then end joint (parent -> descendant).', align='left')
        self.start = cmds.textFieldGrp(label='Start joint')
        self.end = cmds.textFieldGrp(label='End joint')
        cmds.button(label='Load two selected joints', command=self.load)
        self.prefix = cmds.textFieldGrp(label='Name prefix (editable)')
        self.controller = cmds.checkBox(label='Create MoveControl controller', value=True)
        self.distance = cmds.floatFieldGrp(label='Distance from joint', value1=20, precision=3)
        self.size = cmds.floatFieldGrp(label='Controller full width', value1=15, precision=3)
        self.pole = cmds.checkBox(label='Connect controller as IK pole vector', value=True)
        cmds.text(label='Direction: polygon center -> nearest interior joint -> outward.\n'
                  'Negative distance reverses direction. Units: current scene units.\n'
                  'Surface is a snapshot. Coplanar, non-crossing joints required.', align='left')
        cmds.button(label='Create IK + Surface + Controller', height=36, command=self.create)
        self.status = cmds.text(label='', align='left', wordWrap=True)
        cmds.showWindow(WINDOW)
        if len(cmds.ls(selection=True) or []) == 2:
            self.load()

    def load(self, *_):
        try:
            selected = cmds.ls(selection=True, long=True) or []
            if len(selected) != 2 or any(cmds.nodeType(j) != 'joint' for j in selected):
                raise ValueError('Select exactly two joints: start, then end.')
            chain = joint_chain(*selected)
            cmds.textFieldGrp(self.start, edit=True, text=chain[0])
            cmds.textFieldGrp(self.end, edit=True, text=chain[-1])
            cmds.textFieldGrp(self.prefix, edit=True, text=chain[-1].split('|')[-1].split(':')[-1])
            cmds.text(self.status, edit=True, label='Chain: '+ ' -> '.join(j.split('|')[-1] for j in chain))
        except Exception as error:
            cmds.text(self.status, edit=True, label=str(error))

    def create(self, *_):
        try:
            result = build(cmds.textFieldGrp(self.start, query=True, text=True),
                           cmds.textFieldGrp(self.end, query=True, text=True),
                           distance=cmds.floatFieldGrp(self.distance, query=True, value1=True),
                           size=cmds.floatFieldGrp(self.size, query=True, value1=True),
                           controller=cmds.checkBox(self.controller, query=True, value=True),
                           pole_vector=(cmds.checkBox(self.controller, query=True, value=True) and
                                        cmds.checkBox(self.pole, query=True, value=True)),
                           prefix=cmds.textFieldGrp(self.prefix, query=True, text=True))
            cmds.text(self.status, edit=True, label='Created: '+result['group']+' | Center: '+result['center_joint'].split('|')[-1])
        except Exception as error:
            cmds.text(self.status, edit=True, label=str(error))
            cmds.warning(str(error))


def show():
    return JointIKSurfaceDialog()


if __name__ == '__main__':
    show()
