# Maya 2024/2027: run this file to open a preview/apply dialog.
"""Align an existing reverse foot without changing its hierarchy or wiring.

Pivot = (ball.x, 0, ball.z); Heel = (ankle.x, 0, ankle.z).
Only translation is changed. Non-reverse children (controls and IK handles)
retain their world matrices, so their existing offsets and the driven leg pose
are preserved. Bank placement is an explicit option, never inferred.
"""
import math
import maya.cmds as cmds


def unique(name):
    nodes = cmds.ls(name, long=True) or []
    if len(nodes) != 1:
        raise RuntimeError('Expected one node: %s (found %d)' % (name, len(nodes)))
    return nodes[0]


def position(node):
    return cmds.xform(node, q=True, ws=True, t=True)


def selection_inputs(selection=None):
    """Resolve the selected foot through IK connections; no fixed L/R names."""
    selected = cmds.ls(sl=True,long=True,objectsOnly=True) if selection is None else cmds.ls(selection,long=True,objectsOnly=True)
    selected = selected or []
    candidates = []
    for node in set(selected):
        if cmds.nodeType(node) != 'transform':
            continue
        joints = cmds.listRelatives(node,ad=True,fullPath=True,type='joint') or []
        if all(sum(j.rsplit('|',1)[-1].rsplit(':',1)[-1].endswith('_Rev_'+r) for j in joints)==1
               for r in ('CBank','EBank','Pivot','Heel','Toe','Ball','Ankle')):
            candidates.append(node)
    candidates = [n for n in candidates if not any(n.startswith(p+'|') for p in candidates if p!=n)]
    if len(candidates)!=1:
        raise RuntimeError('Select exactly one foot ctrlGrp.')
    root = candidates[0]
    sources = [n for n in selected if cmds.nodeType(n)=='joint' and not n.startswith(root+'|')]
    spans = set()
    for handle in cmds.listRelatives(root,ad=True,fullPath=True,type='ikHandle') or []:
        start = unique(cmds.ikHandle(handle,q=True,startJoint=True))
        eff = unique(cmds.ikHandle(handle,q=True,endEffector=True))
        ends = cmds.listConnections(eff+'.translateX',s=True,d=False,type='joint') or []
        if len(ends)==1:
            end = unique(ends[0])
            if (cmds.listRelatives(end,p=True,fullPath=True) or [])==[start]:
                spans.add((start,end))
    chains = {(a,b,t) for a,b in spans for s,t in spans if b==s}
    if not chains and sources:
        pool = set(sources)
        for n in sources:
            pool.update(cmds.listRelatives(n,ad=True,fullPath=True,type='joint') or [])
        for leaf in pool:
            if cmds.listRelatives(leaf,children=True,type='joint'):
                continue
            branch = [leaf]
            while True:
                parent = cmds.listRelatives(branch[-1],p=True,fullPath=True) or []
                if not parent or cmds.nodeType(parent[0])!='joint':
                    break
                branch.append(parent[0])
            if len(branch)>=3 and all(n in branch for n in sources):
                chains.add(tuple(reversed(branch[:3])))
    if len(chains)!=1:
        raise RuntimeError('Cannot identify one foot through IK. Also select the source Ankle, Ball and Toe joints.')
    ankle,ball,toe = next(iter(chains))
    if any(n!=toe and not toe.startswith(n+'|') for n in sources):
        raise RuntimeError('Selected joints belong to a different foot.')
    make_plan(ankle,ball,toe,root,'keep')
    return dict(rig_root=root,ankle=ankle,ball=ball,toe=toe)


def align_selected(bank_mode='keep',dry_run=True):
    return align_foot_rig(bank_mode=bank_mode,dry_run=dry_run,**selection_inputs())


def make_plan(ankle='l_ankle', ball='l_ball', toe='l_toe',
              rig_root='L_Foot_ctrlGrp', bank_mode='keep'):
    root = unique(rig_root)
    joints = [unique(n) for n in (ankle, ball, toe)]
    if any(cmds.nodeType(n) != 'joint' for n in joints):
        raise RuntimeError('Ankle, Ball and Toe must be joints.')
    for parent, child in zip(joints, joints[1:]):
        if (cmds.listRelatives(child, p=True, fullPath=True) or []) != [parent]:
            raise RuntimeError('Expected the direct chain Ankle > Ball > Toe.')
    descendants = cmds.listRelatives(root, ad=True, fullPath=True, type='joint') or []
    roles = {}
    for role in ('CBank', 'EBank', 'Pivot', 'Heel', 'Toe', 'Ball', 'Ankle'):
        found = [n for n in descendants if n.split('|')[-1].split(':')[-1].endswith('_Rev_' + role)]
        if len(found) != 1:
            raise RuntimeError('Missing or ambiguous reverse joint: ' + role)
        roles[role] = found[0]
    order = ('CBank', 'EBank', 'Pivot', 'Heel', 'Toe', 'Ball', 'Ankle')
    for a, b in zip(order, order[1:]):
        if (cmds.listRelatives(roles[b], p=True, fullPath=True) or []) != [roles[a]]:
            raise RuntimeError('Reverse-foot hierarchy differs at ' + b)
    a, b, t = [position(n) for n in joints]
    desired = {'Ankle': a, 'Ball': b, 'Toe': t,
               'Pivot': [b[0], 0.0, b[2]], 'Heel': [a[0], 0.0, a[2]]}
    if bank_mode == 'heel_pivot':
        dx, dz = b[0] - a[0], b[2] - a[2]
        length = math.hypot(dx, dz)
        if length < 1e-6:
            raise RuntimeError('Heel and Pivot have coincident XZ positions.')
        normal = [dz / length, 0.0, -dx / length]
        old_c, old_e = position(roles['CBank']), position(roles['EBank'])
        # Preserve which side is CBank, and retain each bank's signed distance
        # from the old midpoint. New cross-line passes through ground Ball.
        delta = [old_c[i] - old_e[i] for i in range(3)]
        sign = 1 if sum(delta[i] * normal[i] for i in (0, 2)) >= 0 else -1
        half = math.hypot(delta[0], delta[2]) * .5
        if half < 1e-6:
            raise RuntimeError('Bank width is zero.')
        for role, side in (('CBank', sign), ('EBank', -sign)):
            desired[role] = [b[0] + side * half * normal[0], 0.0,
                             b[2] + side * half * normal[2]]
    elif bank_mode != 'keep':
        raise ValueError('bank_mode must be keep or heel_pivot')
    targets = {roles[role]: p for role, p in desired.items()}
    return {'targets': targets, 'sources': dict(zip(joints, (a, b, t))),
            'roles': roles, 'bank_mode': bank_mode}


def apply_plan(plan, manage_undo=True):
    if not cmds.undoInfo(q=True, state=True):
        raise RuntimeError('Enable Maya Undo before applying.')
    targets = plan['targets']
    # Snapshot every transform in the reverse subtree. Restore parent first;
    # translate only reverse joints to avoid touching their driven rotations.
    top = plan['roles']['CBank']
    nodes = [top] + (cmds.listRelatives(top, ad=True, fullPath=True) or [])
    nodes = sorted([n for n in nodes if cmds.objectType(n, isAType='transform')
                    and not cmds.nodeType(n).endswith('Constraint')], key=lambda n: n.count('|'))
    reverse = set(plan['roles'].values())
    matrices = {n: cmds.xform(n, q=True, ws=True, m=True) for n in nodes}
    parents = {n: cmds.listRelatives(n, p=True, fullPath=True) or [] for n in nodes}
    source_matrices = {n: cmds.xform(n, q=True, ws=True, m=True) for n in plan['sources']}
    for n in nodes:
        attrs = ['translate' + axis for axis in 'XYZ']
        if n not in reverse:
            attrs += ['rotate' + axis for axis in 'XYZ'] + ['scale' + axis for axis in 'XYZ']
        for attr in attrs:
            if not cmds.getAttr(n + '.' + attr, settable=True):
                raise RuntimeError('Locked or connected channel: ' + n + '.' + attr)
        if cmds.referenceQuery(n, isNodeReferenced=True):
            raise RuntimeError('Referenced rig cannot be edited: ' + n)
    if manage_undo:
        cmds.undoInfo(openChunk=True, chunkName='Align reverse foot coordinates')
    try:
        for n in nodes:
            if n in targets:
                cmds.xform(n, ws=True, t=targets[n])
            elif n not in reverse:
                cmds.xform(n, ws=True, m=matrices[n])
            # Unchanged bank positions must also survive ancestor transforms.
        for n, expected in targets.items():
            if math.dist(position(n), expected) > 1e-5:
                raise RuntimeError('Position verification failed: ' + n)
        for n, before in source_matrices.items():
            after = cmds.xform(n, q=True, ws=True, m=True)
            if max(abs(x-y) for x, y in zip(before, after)) > 1e-4:
                raise RuntimeError('Driven joint moved; correction rolled back: ' + n)
        for n, p in parents.items():
            if (cmds.listRelatives(n, p=True, fullPath=True) or []) != p:
                raise RuntimeError('Hierarchy changed: ' + n)
    except Exception:
        if manage_undo:
            cmds.undoInfo(closeChunk=True)
            cmds.undo()
        raise
    else:
        if manage_undo:
            cmds.undoInfo(closeChunk=True)
    return plan


def align_foot_rig(ankle='l_ankle', ball='l_ball', toe='l_toe',
                   rig_root='L_Foot_ctrlGrp', bank_mode='keep', dry_run=True):
    plan = make_plan(ankle, ball, toe, rig_root, bank_mode)
    for n, target in plan['targets'].items():
        print('%s: %s -> %s' % (n.split('|')[-1], position(n), target))
    return plan if dry_run else apply_plan(plan)


def show():
    window = 'mcaAlignReverseFoot'
    if cmds.window(window, exists=True):
        cmds.deleteUI(window)
    cmds.window(window, title='Reverse Foot: coordinate alignment v3', widthHeight=(620, 360))
    cmds.columnLayout(adj=True, rowSpacing=8)
    cmds.text(label='Select one L/R foot ctrlGrp. No selection = empty fields.',align='left')
    fields = [cmds.textFieldGrp(label=label, text=value) for label, value in (
        ('Rig group', ''), ('Ankle joint', ''),
        ('Ball joint', ''), ('Toe joint', ''))]
    def load_selection(quiet=False):
        try:
            inputs = selection_inputs()
        except RuntimeError as error:
            for field in fields:
                cmds.textFieldGrp(field,e=True,text='')
            if not quiet:
                cmds.warning(str(error))
            return
        for field,key in zip(fields,('rig_root','ankle','ball','toe')):
            cmds.textFieldGrp(field,e=True,text=inputs[key])
    cmds.button(label='Load from selection / 선택에서 가져오기',command=lambda *_:load_selection())
    cmds.text(label='Pivot = Ball XZ / Heel = Ankle XZ; world Y = 0', align='left')
    cmds.text(label='Hierarchy, wiring, IK target positions and leg pose are preserved.', align='left')
    mode = cmds.optionMenu(label='Bank positions')
    cmds.menuItem(label='Choose bank behavior before applying')
    cmds.menuItem(label='Keep current world positions')
    cmds.menuItem(label='Perpendicular to ground Heel -> Pivot, through Ball')
    def run(dry):
        choice = cmds.optionMenu(mode, q=True, select=True)
        if choice == 1:
            cmds.warning('Choose bank behavior first.')
            return
        root, ankle, ball, toe = [cmds.textFieldGrp(f, q=True, text=True).strip() for f in fields]
        align_foot_rig(ankle, ball, toe, root, 'keep' if choice == 2 else 'heel_pivot', dry)
    cmds.button(label='1. Preview coordinates (Output)', command=lambda *_: run(True))
    cmds.button(label='2. Apply (one Undo)', command=lambda *_: run(False))
    cmds.scriptJob(event=['SelectionChanged',lambda:load_selection(quiet=True)],parent=window)
    load_selection(quiet=True)
    cmds.showWindow(window)
    return {'window':window,'fields':fields}


if __name__ == '__main__':
    show()
