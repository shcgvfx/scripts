# -*- coding: utf-8 -*-
"""Maya 2024: execute this Python file to open the joint aim dialog.

Select the joints to orient (not the whole hierarchy unless desired).
+X aims at the unique selected child, or the average of immediate children
when ambiguous. Local +Z/-Z uses Object Up at the last
joint's original position. Collinear cases use its original world Z axis
(Y if necessary) to construct an Object Up point. Leaves are skipped.
Only selected non-leaf joints are oriented. Child world transforms are
preserved through local compensation. Preserve Children is OFF on exit.
Existing constraints are never removed. Ctrl+Z undoes one run.
Intended for an unbound skeleton, before skinning/IK/animation.
"""
import math
import maya.cmds as cmds
import maya.api.OpenMaya as om


WINDOW = "mcaSkeletonAimDialog"
TOLERANCE = 1e-5


def _path(uuid):
    paths = cmds.ls(uuid, long=True) or []
    if len(paths) != 1:
        raise RuntimeError("Joint was deleted or instanced: " + uuid)
    return paths[0]


def _uuid(node):
    return cmds.ls(node, uuid=True)[0]


def _matrix(node):
    return cmds.xform(node, query=True, worldSpace=True, matrix=True)


def _position(node):
    return om.MVector(*cmds.xform(node, query=True, worldSpace=True, translation=True))


def _joint_children(node):
    return cmds.listRelatives(node, children=True, fullPath=True, type="joint") or []


def _end_joint(node):
    while True:
        children = _joint_children(node)
        if len(children) != 1:
            return node
        node = children[0]


def _aim_reference(node, selected):
    """Return target, Up endpoint and a description, without editing nodes."""
    children = _joint_children(node)
    chosen = [child for child in children if child in selected]
    if len(children) == 1 or len(chosen) == 1:
        child = chosen[0] if len(chosen) == 1 else children[0]
        return _position(child), _end_joint(child), "child: " + child
    target = om.MVector()
    for child in children:
        target += _position(child)
    target /= len(children)
    return target, node, "average of {} children".format(len(children))


def _up_position(origin, target, end):
    direction = target - origin
    if direction.length() < TOLERANCE:
        raise RuntimeError("Child overlaps its parent; no aim direction")
    aim = direction.normal()
    point = _position(end)
    up = point - origin
    if up.length() > TOLERANCE and (aim ^ up.normal()).length() > 1e-4:
        return list(point), "end position"
    # Object Up uses a POSITION, not object rotation. An offset proxy turns
    # the end joint's saved axis into a valid position for straight bones.
    matrix = _matrix(end)
    for start, axis_name in ((8, "Z"), (4, "Y"), (0, "X")):
        axis = om.MVector(*matrix[start:start + 3]).normal()
        if (aim ^ axis).length() > 1e-4:
            return list(origin + axis * direction.length()), "end {} axis (collinear fallback)".format(axis_name)
    raise RuntimeError("Cannot determine Object Up from end joint")


def _check_transform(node):
    if cmds.referenceQuery(node, isNodeReferenced=True):
        raise RuntimeError("Referenced node: " + node)
    if cmds.lockNode(node, query=True, lock=True)[0]:
        raise RuntimeError("Locked node: " + node)
    if len(cmds.ls(node, long=True, allPaths=True)) != 1:
        raise RuntimeError("Instanced node: " + node)
    attrs = [kind + axis for kind in ("translate", "rotate", "scale", "rotateAxis") for axis in "XYZ"]
    if cmds.nodeType(node) == "joint":
        attrs += ["jointOrient" + axis for axis in "XYZ"]
    for attr in attrs:
        plug = node + "." + attr
        if not cmds.getAttr(plug, settable=True) or cmds.listConnections(plug, source=True, destination=False):
            raise RuntimeError("Locked/driven channel: " + plug)
    if cmds.listConnections(node, source=False, destination=True, type="skinCluster"):
        raise RuntimeError("Skinned joint: " + node)
    if cmds.listConnections(node, type="ikHandle") or cmds.listConnections(node, type="ikEffector"):
        raise RuntimeError("IK joint: " + node)
    if cmds.listRelatives(node, shapes=True, fullPath=True):
        raise RuntimeError("Direct shape children are not supported: " + node)
    current = node
    identity = [1.0 if i % 5 == 0 else 0.0 for i in range(16)]
    while current:
        for attr, expected in (("scale", (1, 1, 1)), ("shear", (0, 0, 0)),
                               ("rotatePivot", (0, 0, 0)), ("scalePivot", (0, 0, 0)),
                               ("rotatePivotTranslate", (0, 0, 0)), ("scalePivotTranslate", (0, 0, 0))):
            value = cmds.getAttr(current + "." + attr)[0]
            if any(abs(a - b) > TOLERANCE for a, b in zip(value, expected)):
                raise RuntimeError("Non-default {} on {}".format(attr, current))
        if not cmds.getAttr(current + ".inheritsTransform"):
            raise RuntimeError("inheritsTransform is off: " + current)
        offset = cmds.getAttr(current + ".offsetParentMatrix")
        if any(abs(a - b) > TOLERANCE for a, b in zip(offset, identity)):
            raise RuntimeError("Non-identity offsetParentMatrix: " + current)
        parents = cmds.listRelatives(current, parent=True, fullPath=True) or []
        current = parents[0] if parents else None


def aim_selected_joints(z_sign=1, twist_degrees=0.0):
    """Aim selected joints while preserving child world transforms.

    Aim and Up references retain the original chain-based calculation.
    A runtime error rolls back the whole run.
    """
    if z_sign not in (-1, 1):
        raise ValueError("Z sign must be +1 or -1")
    if not math.isfinite(twist_degrees) or not -180.0 <= twist_degrees <= 180.0:
        raise ValueError("Twist angle must be between -180 and 180 degrees")
    context = None if cmds.about(batch=True) else "Move"
    if context and not cmds.manipMoveContext(context, exists=True):
        raise RuntimeError("Maya Move context is unavailable")
    try:
        if context:
            cmds.manipMoveContext(context, edit=True, preserveChildPosition=True)
        return _aim_selected_joints(z_sign, twist_degrees)
    finally:
        if context:
            cmds.manipMoveContext(context, edit=True, preserveChildPosition=False)


def _aim_selected_joints(z_sign, twist_degrees=0.0):
    selection = cmds.ls(selection=True, long=True) or []
    selected = cmds.ls(selection=True, long=True, type="joint") or []
    if not selected:
        raise RuntimeError("Select joints first")
    if not cmds.undoInfo(query=True, state=True):
        raise RuntimeError("Enable Undo before running")
    jobs, report = [], []
    for node in sorted(set(selected), key=lambda n: n.count("|")):
        children = _joint_children(node)
        if not children:
            report.append("SKIP leaf: " + node)
            continue
        _check_transform(node)
        for child in cmds.listRelatives(node, children=True, fullPath=True) or []:
            _check_transform(child)
        origin = _position(node)
        target, end, reference = _aim_reference(node, set(selected))
        if (target - origin).length() < TOLERANCE:
            report.append("SKIP undefined aim (target overlaps joint): " + node)
            continue
        up, method = _up_position(origin, target, end)
        # Rotate the reference Up about the fixed parent-to-child aim axis.
        # Rodrigues' formula uses a right-handed positive angle about +X.
        axis = (target - origin).normal()
        vector = om.MVector(*up) - origin
        angle = math.radians(twist_degrees)
        vector = (vector * math.cos(angle) + (axis ^ vector) * math.sin(angle)
                  + axis * (axis * vector) * (1.0 - math.cos(angle)))
        up = list(origin + vector)
        method = reference + "; " + method
        method += "; twist {:.2f} deg".format(twist_degrees)
        jobs.append((_uuid(node), list(target), up, method))
    if not jobs:
        return report

    # Capture the complete affected hierarchy before any edits, including
    # descendants below unselected joints. Only oriented axes may differ.
    affected = set()
    for uid, _, _, _ in jobs:
        node = _path(uid)
        affected.add(node)
        affected.update(cmds.listRelatives(
            node, allDescendents=True, fullPath=True, type="transform") or [])
    before = {_uuid(node): _matrix(node) for node in affected}
    oriented = {job[0] for job in jobs}
    selected_ids = [_uuid(n) for n in selection]
    context = None if cmds.about(batch=True) else "Move"
    if context and not cmds.manipMoveContext(context, exists=True):
        raise RuntimeError("Maya Move context is unavailable")
    cmds.undoInfo(openChunk=True, chunkName="MCA Aim Selected Joints")
    failed = None
    try:
        if context:
            cmds.manipMoveContext(context, edit=True, preserveChildPosition=True)
        for uuid, target, up, method in jobs:
            node = _path(uuid)
            children = cmds.listRelatives(node, children=True, fullPath=True) or []
            saved = [(_uuid(child), before[_uuid(child)]) for child in children]
            # The tool setting alone does not compensate scripted constraints.
            # Isolate children and restore their original world transforms.
            for child_id, matrix in saved:
                child = cmds.parent(_path(child_id), world=True, relative=True)[0]
                cmds.xform(child, worldSpace=True, matrix=matrix)
            target_proxy = cmds.createNode("transform", name="mcaAimTarget#", skipSelect=True)
            up_proxy = cmds.createNode("transform", name="mcaAimUp#", skipSelect=True)
            cmds.xform(target_proxy, worldSpace=True, translation=target)
            cmds.xform(up_proxy, worldSpace=True, translation=up)
            constraint = cmds.aimConstraint(
                target_proxy, node, aimVector=(1, 0, 0),
                upVector=(0, 0, z_sign), worldUpType="object",
                worldUpObject=up_proxy, maintainOffset=False)[0]
            # Force evaluation and bake before removing its driving connection.
            rotation = cmds.getAttr(node + ".rotate")[0]
            cmds.delete(constraint)
            cmds.setAttr(node + ".rotate", *rotation, type="double3")
            # Original freeze method: children are detached, so Maya cannot
            # propagate the freeze into the chain below this joint.
            cmds.makeIdentity(node, apply=True, translate=False, rotate=True, scale=False)
            cmds.delete(target_proxy, up_proxy)
            for child_id, matrix in saved:
                child = cmds.parent(_path(child_id), node, relative=True)[0]
                cmds.xform(child, worldSpace=True, matrix=matrix)
                now = _matrix(child)
                if any(abs(a - b) > TOLERANCE for a, b in zip(now, matrix)):
                    raise RuntimeError("Child world transform preservation failed: " + child)
            matrix = _matrix(node)
            x = om.MVector(*matrix[:3]).normal()
            direction = (om.MVector(*target) - _position(node)).normal()
            if x * direction < 1.0 - TOLERANCE:
                raise RuntimeError("X alignment verification failed: " + node)
            if any(abs(v) > TOLERANCE for v in cmds.getAttr(node + ".rotate")[0]):
                raise RuntimeError("Freeze verification failed: " + node)
            report.append("AIM +X / Z {:+d}: {} [{}]".format(z_sign, node, method))

        for uid, original in before.items():
            now = _matrix(_path(uid))
            indices = range(12, 15) if uid in oriented else range(16)
            if any(abs(now[i] - original[i]) > TOLERANCE for i in indices):
                raise RuntimeError("Skeleton preservation failed: " + _path(uid))
        cmds.select([_path(uuid) for uuid in selected_ids], replace=True)
    except Exception as exc:
        failed = exc
    finally:
        cmds.undoInfo(closeChunk=True)
        if failed is not None:
            cmds.undo()
        if context:
            cmds.manipMoveContext(context, edit=True, preserveChildPosition=False)
    if failed is not None:
        raise RuntimeError("No changes kept; rolled back: {}".format(failed)) from failed
    return report


def show_dialog():
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)
    window = cmds.window(WINDOW, title="Joint Aim - Axes Only / Preserve Skeleton", widthHeight=(560, 330))
    cmds.columnLayout(adjustableColumn=True, rowSpacing=8)
    cmds.text(label="선택 joint만 처리 | 선택 자식 1개 방향, 모호하면 전체 자식 평균", align="left")
    cmds.text(label="Up: 끝 joint 또는 첫 분기. 일직선이면 기준 joint 축 사용.", align="left")
    mode = cmds.radioButtonGrp(numberOfRadioButtons=2, label="입력 방식",
                               labelArray2=("각도 (°)", "정규화 (-1~1)"), select=1)
    degrees = cmds.floatSliderGrp(
        label="Z Twist (degrees)", field=True, minValue=-180.0, maxValue=180.0,
        fieldMinValue=-180.0, fieldMaxValue=180.0, value=0.0, precision=2, step=1.0)
    normalized = cmds.floatSliderGrp(
        label="Z Twist (-1 to 1)", field=True, minValue=-1.0, maxValue=1.0,
        fieldMinValue=-1.0, fieldMaxValue=1.0, value=0.0, precision=3, step=0.01,
        visible=False)
    angle_label = cmds.text(label="0.00° = 0.000 | 0: 기존 +Z, ±180°: 기존 -Z", align="left")

    def update_angle(*_):
        is_degrees = cmds.radioButtonGrp(mode, query=True, select=True) == 1
        if is_degrees:
            angle = cmds.floatSliderGrp(degrees, query=True, value=True)
            cmds.floatSliderGrp(normalized, edit=True, value=angle / 180.0)
        else:
            angle = cmds.floatSliderGrp(normalized, query=True, value=True) * 180.0
            cmds.floatSliderGrp(degrees, edit=True, value=angle)
        cmds.text(angle_label, edit=True, label="{:.2f}° = {:.3f} | +X 방향 유지".format(
            angle, angle / 180.0))

    def switch_mode(*_):
        is_degrees = cmds.radioButtonGrp(mode, query=True, select=True) == 1
        cmds.floatSliderGrp(degrees, edit=True, visible=is_degrees)
        cmds.floatSliderGrp(normalized, edit=True, visible=not is_degrees)
        update_angle()

    cmds.radioButtonGrp(mode, edit=True, changeCommand=switch_mode)
    for slider in (degrees, normalized):
        cmds.floatSliderGrp(slider, edit=True, changeCommand=update_angle, dragCommand=update_angle)
    cmds.text(label="Preserve Children ON → 모양 유지하며 Aim + Freeze → OFF", align="left")
    cmds.text(label="자식 로컬 값은 보정됨. 말단·방향 없는 평균 건너뜀. 스킨·입력 연결 중단.", align="left")
    output = cmds.scrollField(editable=False, wordWrap=False, height=140)

    def apply(*_):
        try:
            update_angle()
            angle = cmds.floatSliderGrp(degrees, query=True, value=True)
            result = aim_selected_joints(twist_degrees=angle)
            cmds.scrollField(output, edit=True, text="\n".join(result) + "\n완료. Undo: Ctrl+Z")
        except Exception as exc:
            cmds.scrollField(output, edit=True, text=str(exc))
            cmds.warning(str(exc))

    cmds.button(label="선택 Joint 정렬 + Freeze Rotation", height=36, command=apply)
    cmds.showWindow(window)
    return window


if __name__ == "__main__":
    show_dialog()
