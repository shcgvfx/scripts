# Maya 2024/2027: run this file to open the builder. Keep all three asset files together.
"""Build the captured foot rig on a bare left or right five-joint leg chain.

Imports foot_rig_template.ma into a new namespace, preserving curve shapes,
reverse hierarchy and the captured roll/bank utility graph. Rebuilds the three
IK handles and pole-vector constraint on the supplied joints. The captured
orientConstraint has no output connection; that state is preserved explicitly.
Existing IK on the target chain is rejected, rather than double-driving it.
"""
import importlib.util
import math
import re
import runpy
from pathlib import Path
import maya.cmds as cmds
import maya.api.OpenMaya as om
import maya.mel as mel


def _asset_directory():
    candidates = []
    if globals().get('__file__'):
        candidates.append(Path(__file__).resolve().parent)
    candidates += [Path.cwd() / 'controller', Path.cwd(),
                   Path.home() / 'Documents/mca_preferences/MCAEditor/scripts/controller']
    for candidate in candidates:
        if all((candidate/name).is_file() for name in ('foot_rig_template.ma', 'align_foot_rig.py')):
            return candidate
    raise RuntimeError('Keep build_foot_rig.py, align_foot_rig.py and foot_rig_template.ma together. '
                       'Load this file by path if the asset directory has moved.')


ASSET_DIR = _asset_directory()

# Measured from foot_rig_template.ma (not from the currently posed scene).
_POLE_REFERENCE = ((9.847240674961037,94.84251957923016,1.882603491623882),
                   (13.354838600556018,53.42694253321614,-5.576643908211267),
                   (16.948723024317122,10.956165788328896,-13.224312896781246),
                   (24.28298707549041,0.6446411378679753,6.371969454954078),
                   (22.817357027156785,53.59031206103242,12.595440579460513))


def _alignment():
    spec = importlib.util.spec_from_file_location('mca_foot_alignment', str(ASSET_DIR / 'align_foot_rig.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _chain(hip, toe):
    align = _alignment()
    hip, toe = align.unique(hip), align.unique(toe)
    chain = [toe]
    while chain[-1] != hip:
        parent = cmds.listRelatives(chain[-1], p=True, fullPath=True) or []
        if not parent or cmds.nodeType(parent[0]) != 'joint':
            raise RuntimeError('Toe must descend from Hip through five joints.')
        chain.append(parent[0])
    chain.reverse()
    if len(chain) != 5:
        raise RuntimeError('Expected exactly Hip > Knee > Ankle > Ball > Toe.')
    return chain


def _frame(ankle, toe):
    forward = om.MVector(toe[0]-ankle[0], 0, toe[2]-ankle[2])
    if forward.length() < 1e-6:
        raise RuntimeError('Ankle and Toe coincide in the ground plane.')
    length = forward.length()
    forward.normalize()
    up = om.MVector(0, 1, 0)
    side = up ^ forward
    return om.MMatrix([side.x, side.y, side.z, 0, 0, 1, 0, 0,
                       forward.x, forward.y, forward.z, 0,
                       ankle[0], 0, ankle[2], 1]), length


def _side_name(name, mirrored):
    if mirrored and name.startswith('L_'):
        return 'R_'+name[2:]
    if mirrored and name.startswith('l_'):
        return 'r_'+name[2:]
    return name


def _mirror_channel_preserve_world(control):
    """Transfer the reflected parent frame into scaleX=-1 on the control.

    The asset has already been reflected by its root matrix. Changing the
    parent's frame at the same time preserves that world reflection exactly,
    avoiding a second reflection on nested foot-rotation controls.
    """
    parent = cmds.listRelatives(control,p=True,fullPath=True) or []
    if len(parent)!=1:
        raise RuntimeError('Expected a single controller group above '+control)
    world = om.MMatrix(cmds.xform(control,q=True,ws=True,m=True))
    cmds.setAttr(control+'.scaleX',-1.0)
    for axis in ('Y','Z'):
        cmds.setAttr(control+'.scale'+axis,abs(cmds.getAttr(control+'.scale'+axis)))
    local = om.MMatrix(cmds.getAttr(control+'.matrix'))
    offset = om.MMatrix(cmds.getAttr(control+'.offsetParentMatrix'))
    cmds.xform(parent[0],ws=True,m=list((local*offset).inverse()*world))
    after = cmds.xform(control,q=True,ws=True,m=True)
    if max(abs(a-b) for a,b in zip(list(world),after))>1e-5:
        raise RuntimeError('Mirrored controller frame could not be preserved: '+control)


def _rotation_frame(ball_matrix):
    """Controller X=-Ball Z, Y=Ball Y, Z=Ball X (right-handed frame)."""
    frame = list(ball_matrix)
    frame[0:3] = [-v for v in ball_matrix[8:11]]
    frame[8:11] = ball_matrix[0:3]
    return frame


def _repair_roll_graph(control, roles):
    """Split heel/toe roll using condition outputs, not its input colors.

    Positive X: roll about Toe/Ball according to Weight. Negative X: roll
    about Heel, lifting the toe target. Never add the same raw X to both.
    """
    prefix = control.rsplit('|',1)[-1].rsplit(':',1)[0]+':'
    condition = prefix+'condition2'
    blend = prefix+'blendColors1'
    for src,dst in (
            (condition+'.outColorR',blend+'.color1R'),
            (condition+'.outColorR',blend+'.color2G'),
            (condition+'.outColorG',prefix+'unitConversion11.input'),
            (blend+'.outputG',prefix+'unitConversion13.input')):
        cmds.connectAttr(src,dst,force=True)
    cmds.setAttr(blend+'.color1G',0)
    cmds.setAttr(blend+'.color2R',0)


def _ball_reverse_axes(plan, ball_matrix):
    """Align the actual roll/bank axes, preserving pivots and child matrices.

    Rotate channels remain owned by the captured utility graph. Static frame
    corrections live in offsetParentMatrix, before those rotations evaluate.
    """
    ball_matrix = _rotation_frame(ball_matrix)
    reverse = set(plan['roles'].values())
    top = plan['roles']['CBank']
    nodes = [top]+(cmds.listRelatives(top,ad=True,fullPath=True) or [])
    nodes = sorted([n for n in nodes if cmds.objectType(n,isAType='transform')
                    and not cmds.nodeType(n).endswith('Constraint')],key=lambda n:n.count('|'))
    worlds = {n:cmds.xform(n,q=True,ws=True,m=True) for n in nodes}
    for n in nodes:
        if not cmds.getAttr(n+'.offsetParentMatrix',settable=True):
            raise RuntimeError('Locked or driven offsetParentMatrix: '+n)
        if n in reverse:
            for axis in 'XYZ':
                plug = n+'.rotate'+axis
                if abs(cmds.getAttr(plug))>1e-7 and not cmds.getAttr(plug,settable=True):
                    raise RuntimeError('Reset foot roll/bank channels before aligning axes.')
    for n in nodes:
        desired = list(worlds[n])
        if n in reverse:
            for axis in 'XYZ':
                if cmds.getAttr(n+'.rotate'+axis,settable=True):
                    cmds.setAttr(n+'.rotate'+axis,0)
            for i in (0,4,8):
                axis = om.MVector(ball_matrix[i:i+3]).normal()
                size = om.MVector(desired[i:i+3]).length()
                desired[i:i+3] = [v*size for v in axis]
        parent = cmds.listRelatives(n,parent=True,fullPath=True) or []
        parent_world = om.MMatrix(cmds.xform(parent[0],q=True,ws=True,m=True)) if parent else om.MMatrix()
        local = om.MMatrix(cmds.getAttr(n+'.matrix'))
        correction = local.inverse()*om.MMatrix(desired)*parent_world.inverse()
        cmds.setAttr(n+'.offsetParentMatrix',*list(correction),type='matrix')
        actual = cmds.xform(n,q=True,ws=True,m=True)
        if max(abs(a-b) for a,b in zip(actual,desired))>1e-5:
            raise RuntimeError('Reverse-foot axis alignment failed: '+n)


def _ball_rotation_control(control, ball_matrix):
    """Install curveRecreator RotationControl and snapshot the Ball world axes."""
    ball_matrix = _rotation_frame(ball_matrix)
    shapes = cmds.listRelatives(control, shapes=True, fullPath=True, type='nurbsCurve') or []
    coords = [cmds.pointPosition(cv, local=True) for shape in shapes
              for cv in cmds.ls(shape+'.cv[*]', flatten=True)]
    width = max(max(p[i] for p in coords)-min(p[i] for p in coords) for i in range(3))
    preset = runpy.run_path(str(ASSET_DIR/'foot_rotation_control.py'), run_name='__curve_preset__')
    temporary = preset['list'][0]
    new_shapes = cmds.listRelatives(temporary, shapes=True, fullPath=True, type='nurbsCurve') or []
    cvs = [cv for shape in new_shapes for cv in cmds.ls(shape+'.cv[*]', flatten=True)]
    points = [cmds.pointPosition(cv, local=True) for cv in cvs]
    size = max(max(p[i] for p in points)-min(p[i] for p in points) for i in range(3))
    for cv,p in zip(cvs,points):
        cmds.xform(cv, objectSpace=True, translation=[v*width/size for v in p])
    cmds.delete(shapes)
    for shape in new_shapes:
        cmds.parent(shape, control, relative=True, shape=True)
    cmds.delete(temporary)
    world = cmds.xform(control,q=True,ws=True,m=True)
    desired = list(world)
    for i in (0,4,8):
        axis = om.MVector(ball_matrix[i:i+3]).normal()
        size = om.MVector(world[i:i+3]).length()
        desired[i:i+3] = [v*size for v in axis]
    parent = cmds.listRelatives(control,parent=True,fullPath=True)[0]
    local = om.MMatrix(cmds.getAttr(control+'.matrix'))
    offset = om.MMatrix(cmds.getAttr(control+'.offsetParentMatrix'))
    cmds.xform(parent,ws=True,m=list((local*offset).inverse()*om.MMatrix(desired)))
    actual = cmds.xform(control,q=True,ws=True,m=True)
    if max(abs(a-b) for a,b in zip(actual,desired))>1e-5:
        raise RuntimeError('Could not align rotation control to Ball axes.')


def pole_position(points, mirrored=False):
    """Template-relative distance/direction, projected across the target leg."""
    h,k,a,_,t = [om.MVector(p) for p in points]
    rh,rk,ra,rt,rp = [om.MVector(p) for p in _POLE_REFERENCE]
    source_frame,_ = _frame(ra,rt)
    target_frame,_ = _frame(a,t)
    offset = (rp-rk)*source_frame.inverse()
    if mirrored:
        offset.x = -offset.x
    offset = offset*target_frame
    axis = a-h
    if axis.length()<1e-6:
        raise RuntimeError('Hip and Ankle coincide.')
    offset -= axis*((offset*axis)/(axis*axis))
    if offset.length()<1e-6:
        raise RuntimeError('Cannot resolve a stable forward pole direction.')
    ratio = ((k-h).length()+(a-k).length())/((rk-rh).length()+(ra-rk).length())
    return list(k+offset*ratio)


def _match_knee_twist(handle, chain, points):
    """Keep the captured knee plane while placing its PV in front of the leg."""
    h,k,a = [om.MVector(p) for p in points[:3]]
    axis = (a-h).normal()
    desired = k-h-axis*((k-h)*axis)
    observed = om.MVector(cmds.xform(chain[1],q=True,ws=True,t=True))-h
    observed -= axis*(observed*axis)
    if min(desired.length(),observed.length())<1e-8:
        return
    angle = math.atan2(axis*(observed^desired),observed*desired)
    if cmds.currentUnit(q=True,angle=True)=='deg':
        angle = math.degrees(angle)
    original = cmds.getAttr(handle+'.twist')
    best = (math.dist(cmds.xform(chain[1],q=True,ws=True,t=True),points[1]),original)
    for value in (original+angle,original-angle):
        cmds.setAttr(handle+'.twist',value)
        error = math.dist(cmds.xform(chain[1],q=True,ws=True,t=True),points[1])
        if error<best[0]:
            best = (error,value)
    cmds.setAttr(handle+'.twist',best[1])


def _center_pole_group(control, group):
    """Put the PV group's transform origin at its control, preserving children.

    The captured asset stores most PV placement on the child's translate.
    Transfer that offset to the group so its displayed axes are at the PV.
    """
    if (cmds.listRelatives(control,parent=True,fullPath=True) or []) != (cmds.ls(group,long=True) or []):
        raise RuntimeError('PV control must be directly below its group.')
    children = cmds.listRelatives(group,children=True,fullPath=True) or []
    children = [n for n in children if cmds.objectType(n,isAType='transform')]
    worlds = {n:cmds.xform(n,q=True,ws=True,m=True) for n in children}
    for n,attrs in [(group,['translate'+a for a in 'XYZ'])]+[
            (n,[attr+a for attr in ('translate','rotate','scale') for a in 'XYZ']) for n in children]:
        for attr in attrs:
            if not cmds.getAttr(n+'.'+attr,settable=True):
                raise RuntimeError('Locked or driven PV placement channel: '+n+'.'+attr)
    position = cmds.xform(control,q=True,ws=True,t=True)
    cmds.xform(group,ws=True,t=position)
    for child,world in worlds.items():
        cmds.xform(child,ws=True,m=world)
        if max(abs(a-b) for a,b in zip(world,cmds.xform(child,q=True,ws=True,m=True)))>1e-5:
            raise RuntimeError('PV group centering moved a child: '+child)
    if math.dist(cmds.xform(group,q=True,ws=True,t=True),position)>1e-5:
        raise RuntimeError('PV group origin did not match its controller.')


def reposition_foot_pole(hip,toe,control,group,handle,manage_undo=True):
    """Repair existing PV placement without rebuilding or moving the leg."""
    chain = _chain(hip,toe)
    align = _alignment()
    control,group,handle = [align.unique(n) for n in (control,group,handle)]
    if (cmds.listRelatives(control,p=True,fullPath=True) or [])!=[group]:
        raise RuntimeError('PV controller must be directly below the supplied group.')
    constraints = cmds.listConnections(handle+'.poleVectorX',s=True,d=False,type='poleVectorConstraint') or []
    if len(constraints)!=1 or control not in (cmds.ls(cmds.poleVectorConstraint(constraints[0],q=True,targetList=True) or [],long=True) or []):
        raise RuntimeError('PV controller does not drive the supplied IK handle.')
    if not cmds.undoInfo(q=True,state=True):
        raise RuntimeError('Enable Maya Undo first.')
    for plug in [group+'.translate'+axis for axis in 'XYZ']+[handle+'.twist']:
        if not cmds.getAttr(plug,settable=True):
            raise RuntimeError('Locked or driven channel: '+plug)
    points = [cmds.xform(n,q=True,ws=True,t=True) for n in chain]
    mirrored = chain[0].rsplit('|',1)[-1].rsplit(':',1)[-1].lower().startswith('r_')
    pole = pole_position(points,mirrored)
    old = cmds.xform(control,q=True,ws=True,t=True)
    group_pos = cmds.xform(group,q=True,ws=True,t=True)
    if manage_undo:
        cmds.undoInfo(openChunk=True,chunkName='Repair foot pole-vector placement')
    try:
        cmds.xform(group,ws=True,t=[group_pos[i]+pole[i]-old[i] for i in range(3)])
        _center_pole_group(control,group)
        _match_knee_twist(handle,chain,points)
        for n,p in zip(chain,points):
            if math.dist(cmds.xform(n,q=True,ws=True,t=True),p)>1e-3:
                raise RuntimeError('PV repair would move the leg: '+n)
    except Exception:
        if manage_undo:
            cmds.undoInfo(closeChunk=True)
            cmds.undo()
        raise
    else:
        if manage_undo:
            cmds.undoInfo(closeChunk=True)
    return {'controller':control,'before':old,'after':pole,'twist':cmds.getAttr(handle+'.twist')}


def _namespace_reuse_nodes(namespace):
    """Return only isolated generator remnants, never an existing live rig."""
    if not namespace or not re.match(r'^[A-Za-z_][A-Za-z0-9_]*$',namespace):
        raise RuntimeError('Use a simple namespace, for example LFootRig.')
    absolute = ':'+namespace
    if not cmds.namespace(exists=absolute):
        return []
    if cmds.namespaceInfo(absolute,listOnlyNamespaces=True,recurse=True):
        raise RuntimeError('Namespace has child namespaces: '+namespace)
    nodes = cmds.namespaceInfo(absolute,listOnlyDependencyNodes=True,recurse=True,fullName=True) or []
    types = {name:kind for kind,name in re.findall(r'^createNode (\w+) -n "([^"]+)"',
        (ASSET_DIR/'foot_rig_template.ma').read_text(encoding='utf-8'),re.M)}
    types['footRPsolver'] = 'ikRPsolver'
    for n in nodes:
        if (cmds.objectType(n,isAType='dagNode') or types.get(n.rsplit(':',1)[-1])!=cmds.nodeType(n)
                or cmds.referenceQuery(n,isNodeReferenced=True)):
            raise RuntimeError('Namespace still contains rig or unrelated nodes: '+n)
        links = cmds.listConnections(n,c=True,p=True) or []
        for plug in links[1::2]:
            remote = plug.split('.',1)[0].rsplit('|',1)[-1].lstrip(':')
            if not remote.startswith(namespace+':') and remote not in ('ikSystem','defaultRenderUtilityList1'):
                raise RuntimeError('Namespace node is still connected outside the rig: '+plug)
    return nodes


def clear_unused_namespace(namespace='LFootRig'):
    nodes = _namespace_reuse_nodes(namespace)
    if not cmds.namespace(exists=':'+namespace):
        return []
    if not cmds.undoInfo(q=True,state=True):
        raise RuntimeError('Enable Maya Undo first.')
    current = cmds.namespaceInfo(currentNamespace=True)
    cmds.undoInfo(openChunk=True,chunkName='Remove unused foot rig namespace')
    try:
        cmds.namespace(setNamespace=':')
        if nodes:
            cmds.delete(nodes)
        cmds.namespace(removeNamespace=':'+namespace)
        if current.lstrip(':')!=namespace:
            cmds.namespace(setNamespace=current)
    except Exception:
        cmds.undoInfo(closeChunk=True)
        cmds.undo()
        raise
    else:
        cmds.undoInfo(closeChunk=True)
    return nodes


def build_foot_rig(hip='l_hip', toe='l_toe', namespace=None, bank_mode='keep'):
    """One undoable build. A fresh namespace prevents name collisions."""
    if not cmds.undoInfo(q=True, state=True):
        raise RuntimeError('Enable Maya Undo first.')
    if cmds.upAxis(q=True, axis=True) != 'y':
        raise RuntimeError('This ground-plane asset requires Maya Y-up.')
    if cmds.currentUnit(q=True, linear=True) != 'cm':
        raise RuntimeError('The captured asset uses centimeters; set scene units to cm.')
    chain = _chain(hip, toe)
    mirrored = chain[0].rsplit('|',1)[-1].rsplit(':',1)[-1].lower().startswith('r_')
    if namespace is None:
        namespace = 'RFootRig' if mirrored else 'LFootRig'
    leftovers = _namespace_reuse_nodes(namespace)
    if bank_mode not in ('keep', 'heel_pivot'):
        raise ValueError('Choose keep or heel_pivot bank placement.')
    for handle in cmds.ls(type='ikHandle', long=True) or []:
        driven = cmds.ikHandle(handle, q=True, jointList=True) or []
        if set(cmds.ls(driven, long=True) or []) & set(chain):
            raise RuntimeError('Target chain already has IK: ' + handle)
    matrices = {n: cmds.xform(n, q=True, ws=True, m=True) for n in chain}
    points = {n: cmds.xform(n, q=True, ws=True, t=True) for n in chain}
    for n in chain:
        if cmds.referenceQuery(n, isNodeReferenced=True):
            raise RuntimeError('Referenced target joint: ' + n)
        for attr in ('rotateX', 'rotateY', 'rotateZ'):
            if not cmds.getAttr(n+'.'+attr, settable=True):
                raise RuntimeError('Driven or locked target joint channel: ' + n+'.'+attr)
    template = ASSET_DIR / 'foot_rig_template.ma'
    if not template.is_file():
        raise RuntimeError('Missing ' + str(template))
    current_namespace = cmds.namespaceInfo(currentNamespace=True)
    prefix = namespace + ':'
    def node(name):
        return prefix + _side_name(name,mirrored)
    cmds.undoInfo(openChunk=True, chunkName='Build captured reverse foot rig')
    try:
        marker = cmds.createNode('transform', name='mcaFootBuildTransaction#')
        cmds.namespace(setNamespace=':')
        if leftovers:
            cmds.delete(leftovers)
        if not cmds.namespace(exists=':'+namespace):
            cmds.namespace(add=namespace)
        # file(import=True) splits Maya's undo history. Execute this trusted,
        # generated ASCII node section as MEL so creation shares our chunk.
        source = template.read_text(encoding='utf-8')
        source = source[source.index('createNode '):]
        names = re.findall(r'^createNode .*? -n "([^"]+)"', source, re.M)
        pattern = r'"(' + '|'.join(re.escape(n) for n in sorted(names,key=len,reverse=True)) + r')(?=[."])'
        source = re.sub(pattern, lambda match: '"' + node(match.group(1)), source)
        if mirrored:
            # Constraint weight aliases can also contain the captured side.
            source = re.sub(r'(?<=[".])L_', 'R_', source)
            source = re.sub(r'(?<=[".])l_', 'r_', source)
        mel.eval(source)
        cmds.namespace(setNamespace=':')
        source_a = cmds.xform(node('l_ankle'), q=True, ws=True, t=True)
        source_t = cmds.xform(node('l_toe'), q=True, ws=True, t=True)
        source_frame, source_length = _frame(source_a, source_t)
        target_frame, target_length = _frame(points[chain[2]], points[chain[4]])
        scale = target_length/source_length
        scaling = om.MMatrix([scale,0,0,0, 0,scale,0,0, 0,0,scale,0, 0,0,0,1])
        reflection = om.MMatrix([-1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]) if mirrored else om.MMatrix()
        mapping = source_frame.inverse() * reflection * scaling * target_frame
        for root in ('L_Foot_ctrlGrp', 'L_LegPV_ctrlGrp'):
            matrix = om.MMatrix(cmds.xform(node(root), q=True, ws=True, m=True))
            cmds.xform(node(root), ws=True, m=list(matrix * mapping))

        # Remove imported IK before its temporary source skeleton is deleted.
        cmds.delete([node(n) for n in ('L_Ankle_PV', 'L_Ball_ik', 'L_Toe_ik')])
        # Preserve the captured orientConstraint's target links. Its output was
        # disconnected in the source scene, and remains disconnected here.
        ancestor = chain[0]
        while True:
            parent = cmds.listRelatives(ancestor, p=True, fullPath=True) or []
            if not parent or cmds.nodeType(parent[0]) != 'joint':
                break
            ancestor = parent[0]
        constraint = node('L_AnkleCtrlGrp_orientConstraint1')
        for src, dst in (('rotate', 'targetRotate'), ('rotateOrder', 'targetRotateOrder'),
                         ('parentMatrix[0]', 'targetParentMatrix'), ('jointOrient', 'targetJointOrient')):
            cmds.connectAttr(ancestor+'.'+src, constraint+'.target[0].'+dst, force=True)
        cmds.delete(node('root'))
        if cmds.objExists(node('layer2')):
            cmds.delete(node('layer2'))

        # Place the ankle control's origin at the target ankle. Move its group
        # by a delta so the captured controller's local offsets remain intact.
        control = node('L_AnkleCtrl')
        group = node('L_Ankle_Ctrl_grp')
        old = cmds.xform(control, q=True, ws=True, t=True)
        group_p = cmds.xform(group, q=True, ws=True, t=True)
        cmds.xform(group, ws=True, t=[group_p[i]+points[chain[2]][i]-old[i] for i in range(3)])
        # Use the captured controller's front-of-knee placement and distance.
        # Twist compensation below preserves the target's current knee plane.
        pole = pole_position([points[n] for n in chain],mirrored)
        pv_group, pv_ctrl = node('L_LegPV_ctrlGrp'), node('l_leg_ctrl')
        old = cmds.xform(pv_ctrl, q=True, ws=True, t=True)
        p = cmds.xform(pv_group, q=True, ws=True, t=True)
        cmds.xform(pv_group, ws=True, t=[p[i]+pole[i]-old[i] for i in range(3)])
        _center_pole_group(pv_ctrl,pv_group)

        align = _alignment()
        plan = align.make_plan(chain[2], chain[3], chain[4], node('L_Foot_ctrlGrp'), bank_mode)
        align.apply_plan(plan, manage_undo=False)
        if mirrored:
            _mirror_channel_preserve_world(node('l_foot_ctrl'))
            _mirror_channel_preserve_world(node('l_foot_rotate_ctrl'))
        _ball_reverse_axes(plan, matrices[chain[3]])
        _ball_rotation_control(node('l_foot_rotate_ctrl'), matrices[chain[3]])
        _repair_roll_graph(node('l_foot_rotate_ctrl'),plan['roles'])
        # Preserve the current bend as the RP solver's reference, including
        # imported skeletons whose jointOrient does not encode their pose.
        for joint in chain:
            cmds.joint(joint,e=True,setPreferredAngles=True)
        solver = cmds.ikSolver(name=node('footRPsolver'),solverType='ikRPsolver',
                               epsilon=1e-8,maxIterations=200)
        handles = []
        for name, start, end, parent in (
                ('L_Ankle_PV', chain[0], chain[2], 'L_AnkleCtrl'),
                ('L_Ball_ik', chain[2], chain[3], 'L_Rev_Ball'),
                ('L_Toe_ik', chain[3], chain[4], 'L_Rev_Toe')):
            handle, effector = cmds.ikHandle(name=node(name), startJoint=start,
                                            endEffector=end, solver=solver)
            cmds.setAttr(handle+'.ikBlend', 0)
            handle = cmds.parent(handle, node(parent))[0]
            cmds.xform(handle, ws=True, t=points[end])
            handles.append(handle)
            for joint in chain:
                cmds.xform(joint, ws=True, m=matrices[joint])
        cmds.poleVectorConstraint(pv_ctrl, handles[0], name=node('L_Leg_PV_poleVectorConstraint1'))
        for handle in handles:
            cmds.setAttr(handle+'.ikBlend', 1)
        _match_knee_twist(handles[0],chain,[points[n] for n in chain])
        for joint in chain:
            after = cmds.xform(joint, q=True, ws=True, t=True)
            if math.dist(after, points[joint]) > 1e-3:
                raise RuntimeError('IK changed target joint position: %s; before=%s after=%s delta=%.9f' %
                                   (joint,points[joint],after,math.dist(after,points[joint])))
        cmds.select(node('L_Foot_ctrlGrp'), r=True)
        cmds.delete(marker)
        result = {'root': node('L_Foot_ctrlGrp'), 'pole_group': pv_group,
                  'handles': handles, 'namespace': namespace,
                  'side':'R' if mirrored else 'L',
                  'controls':{'foot':node('l_foot_ctrl'),'rotate':node('l_foot_rotate_ctrl'),
                              'ankle':node('L_AnkleCtrl'),'pole':pv_ctrl},
                  'orient_constraint_output': 'Disconnected, as in captured source'}
        cmds.namespace(setNamespace=current_namespace)
    except Exception:
        cmds.namespace(setNamespace=current_namespace)
        cmds.undoInfo(closeChunk=True)
        cmds.undo()
        raise
    else:
        cmds.undoInfo(closeChunk=True)
        return result


def selected_foot_chain(selection=None):
    """Accept the selected Hip or joints along exactly one five-joint branch."""
    selected = (cmds.ls(sl=True,long=True,type='joint') if selection is None else cmds.ls(selection,long=True,type='joint')) or []
    if not selected:
        raise RuntimeError('Select the original Hip joint or Hip > Knee > Ankle > Ball > Toe chain.')
    top = min(selected,key=lambda n:n.count('|'))
    if any(n!=top and not n.startswith(top+'|') for n in selected):
        raise RuntimeError('Select one source leg only.')
    chain = [top]
    while True:
        children = cmds.listRelatives(chain[-1],children=True,fullPath=True,type='joint') or []
        if not children:
            break
        if len(children)!=1:
            raise RuntimeError('Selected leg branches; select an unbranched Hip > Toe chain.')
        chain.append(children[0])
    if len(chain)!=5:
        raise RuntimeError('Select Hip, not Ankle: exactly five joints are required.')
    return chain


def build_selected_foot():
    return build_input_chain(selected_foot_chain())


def build_input_chain(inputs):
    if len(inputs)!=5 or not all(n.strip() for n in inputs):
        raise RuntimeError('Fill all five joint inputs: Hip, Knee, Ankle, Ball, Toe.')
    chain = [_alignment().unique(n.strip()) for n in inputs]
    if _chain(chain[0],chain[-1])!=chain:
        raise RuntimeError('Inputs must be the direct chain Hip > Knee > Ankle > Ball > Toe.')
    name = chain[0].rsplit('|',1)[-1].rsplit(':',1)[-1].lower()
    namespace = 'LFootRig' if name.startswith('l_') else 'RFootRig' if name.startswith('r_') else 'FootRig'
    return build_foot_rig(chain[0],chain[-1],namespace,'heel_pivot')


def show():
    window = 'mcaBuildReverseFoot'
    if cmds.window(window, exists=True):
        cmds.deleteUI(window)
    cmds.window(window, title='Build foot rig v6 - Ball-aligned rotation control', widthHeight=(650, 300))
    cmds.columnLayout(adj=True, rowSpacing=8)
    cmds.text(label='Select Hip or Hip > Knee > Ankle > Ball > Toe. No selection = empty inputs.',align='left')
    fields = [cmds.textFieldGrp(label=role+' joint',text='') for role in ('Hip','Knee','Ankle','Ball','Toe')]
    status = cmds.text(label='Select the five source joints or their Hip.',align='left')
    def load_selection():
        try:
            chain = selected_foot_chain()
        except RuntimeError as error:
            for field in fields:
                cmds.textFieldGrp(field,e=True,text='')
            cmds.text(status,e=True,label=str(error) if cmds.ls(sl=True) else 'No selection. Inputs are empty.')
            return
        for field,joint in zip(fields,chain):
            cmds.textFieldGrp(field,e=True,text=joint)
        cmds.text(status,e=True,label='Inputs ready: Hip > Knee > Ankle > Ball > Toe')
    def create(*_):
        inputs = [cmds.textFieldGrp(field,q=True,text=True).strip() for field in fields]
        try:
            result = build_input_chain(inputs)
        except RuntimeError as error:
            cmds.text(status,e=True,label=str(error))
            cmds.warning(str(error))
            return
        print(result)
    cmds.button(label='생성 / Create',height=40,command=create)
    cmds.scriptJob(event=['SelectionChanged',load_selection],parent=window)
    load_selection()
    cmds.showWindow(window)
    return {'window':window,'fields':fields,'status':status,'load_selection':load_selection}


if __name__ == '__main__':
    show()
