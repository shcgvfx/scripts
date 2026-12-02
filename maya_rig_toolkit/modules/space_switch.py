"""Discrete parent-space switching with explicit world-pose compensation."""
from maya_rig_toolkit.core.transactions import undo_chunk


_ROTATE_ORDERS = {
    0: "kXYZ", 1: "kYZX", 2: "kZXY",
    3: "kXZY", 4: "kYXZ", 5: "kZYX",
}


def validate_space_targets(cmds, space_targets, required_keys):
    """Validate a named set of distinct transform targets for a switch module."""
    if space_targets is None:
        return None
    required_keys = tuple(required_keys)
    if set(space_targets) != set(required_keys):
        raise ValueError("space_targets에는 다음 항목을 모두 지정해야 합니다: %s" %
                         ", ".join(required_keys))
    canonical = {}
    identities = []
    for label, node in space_targets.items():
        matches = cmds.ls(node, long=True) or []
        if len(matches) != 1:
            raise ValueError("%s space target이 없거나 이름이 모호합니다: %s" % (label, node))
        resolved = matches[0]
        if cmds.nodeType(resolved) not in ("transform", "joint"):
            raise ValueError("%s space target이 transform/joint가 아닙니다: %s" % (label, node))
        uid = cmds.ls(resolved, uuid=True) or [resolved]
        identities.append(uid[0])
        canonical[label] = resolved
    if len(set(identities)) != len(identities):
        raise ValueError("space target은 서로 다른 transform이어야 합니다.")
    return canonical


def _incoming_plugs(cmds, plug):
    return cmds.listConnections(plug, source=True, destination=False, plugs=True) or []


def _assert_switchable_plug(cmds, plug, key, frame):
    if cmds.getAttr(plug, lock=True):
        raise RuntimeError("잠긴 채널은 space 전환에 사용할 수 없습니다: " + plug)
    incoming = _incoming_plugs(cmds, plug)
    if incoming and not key:
        raise RuntimeError("키 옵션 없이 입력 연결 채널은 변경할 수 없습니다: %s <- %s" %
                           (plug, ", ".join(incoming)))
    for source in incoming:
        source_node = source.split(".", 1)[0]
        if not cmds.nodeType(source_node).startswith("animCurve"):
            raise RuntimeError("space 전환은 애니메이션 곡선 외의 입력 연결을 수정하지 않습니다: %s <- %s" %
                               (plug, source))
    if key and incoming and (cmds.keyframe(plug, query=True, time=(frame, frame),
                                            keyframeCount=True) or 0):
        raise RuntimeError("현재 프레임에 기존 키가 있습니다. 해당 키를 보존하기 위해 전환을 중단합니다: " + plug)
    return incoming


def _space_parent_constraint(cmds, driven, target_count, attribute):
    metadata_plug = driven + ".spaceConstraintMessage"
    if cmds.objExists(metadata_plug):
        linked = cmds.listConnections(metadata_plug, source=True, destination=False,
                                      type="parentConstraint") or []
        if len(set(linked)) == 1:
            constraint = list(set(linked))[0]
            targets = cmds.parentConstraint(constraint, query=True, targetList=True) or []
            if len(targets) == target_count:
                return constraint, targets
        raise RuntimeError("spaceConstraintMessage가 유효한 parentConstraint를 가리키지 않습니다: " + metadata_plug)
    candidates = set(cmds.listConnections(driven, source=True, destination=False,
                                         type="parentConstraint") or [])
    matches = []
    for constraint in candidates:
        targets = cmds.parentConstraint(constraint, query=True, targetList=True) or []
        if len(targets) == target_count:
            matches.append((constraint, targets))
    if len(matches) != 1:
        raise RuntimeError("space switching 전용 parentConstraint를 하나로 특정할 수 없습니다: " + driven)
    return matches[0]


def _set_keyed_plug(cmds, plug, value, key, incoming):
    if incoming:
        cmds.setKeyframe(plug, value=value)
    else:
        cmds.setAttr(plug, value)
        if key:
            cmds.setKeyframe(plug)


def _assert_stepped_curve(cmds, plug, frame):
    """Do not change interpolation on a pre-existing non-step curve segment."""
    incoming = _incoming_plugs(cmds, plug)
    if not incoming:
        return
    times = cmds.keyframe(plug, query=True, timeChange=True) or []
    previous = [float(value) for value in times if float(value) < float(frame)]
    if not previous:
        return
    previous_time = max(previous)
    tangents = cmds.keyTangent(plug, query=True, time=(previous_time, previous_time),
                               outTangentType=True) or []
    if tangents and tangents[0] not in ("step", "stepnext"):
        raise RuntimeError("기존 키 보간을 바꾸지 않도록 stepped tangent가 아닌 채널의 space 전환을 중단합니다: " + plug)


def _key_step_value(cmds, plug, value, frame, incoming):
    _set_keyed_plug(cmds, plug, value, True, incoming)
    times = cmds.keyframe(plug, query=True, timeChange=True) or []
    previous = [float(item) for item in times if float(item) < float(frame)]
    if previous:
        previous_time = max(previous)
        cmds.keyTangent(plug, edit=True, time=(previous_time, previous_time), outTangentType="step")
    cmds.keyTangent(plug, edit=True, time=(frame, frame), outTangentType="step")


def preview_space_switch(cmds, driven, spaces):
    driven_matches = cmds.ls(driven, long=True) or []
    if len(driven_matches) != 1 or cmds.nodeType(driven_matches[0]) != "transform":
        raise ValueError("space group은 존재하는 transform이어야 합니다.")
    if len(spaces) < 2:
        raise ValueError("space switching에는 두 개 이상의 target이 필요합니다.")
    resolved = []
    for node in spaces:
        matches = cmds.ls(node, long=True) or []
        if len(matches) != 1:
            raise ValueError("존재하지 않거나 이름이 모호한 space target: " + node)
        if cmds.nodeType(matches[0]) not in ("transform", "joint"):
            raise ValueError("space target은 transform/joint여야 합니다: " + node)
        resolved.append(matches[0])
    identities = [(cmds.ls(node, uuid=True) or [node])[0] for node in resolved]
    if len(set(identities)) != len(identities):
        raise ValueError("space target이 중복되었습니다.")
    return {"driven": driven_matches[0], "spaces": resolved, "dryRun": True}


def create_space_switch(cmds, driven, spaces, attribute="space", name=None,
                        default_index=0, labels=None, attribute_host=None):
    """Create a parentConstraint whose target weights are selected by an enum."""
    preview = preview_space_switch(cmds, driven, spaces)
    driven, spaces = preview["driven"], preview["spaces"]
    if attribute_host is None:
        attribute_host = driven
    host_matches = cmds.ls(attribute_host, long=True) or []
    if len(host_matches) != 1 or cmds.nodeType(host_matches[0]) not in ("transform", "joint"):
        raise ValueError("space enum host는 존재하는 transform/joint여야 합니다: " + str(attribute_host))
    attribute_host = host_matches[0]
    if not 0 <= default_index < len(spaces):
        raise ValueError("기본 space 인덱스가 범위를 벗어났습니다.")
    if cmds.attributeQuery(attribute, node=attribute_host, exists=True):
        raise RuntimeError("속성이 이미 존재합니다: %s.%s" % (attribute_host, attribute))
    metadata_attribute = "spaceConstraintMessage"
    if cmds.attributeQuery(metadata_attribute, node=driven, exists=True):
        raise RuntimeError("space constraint metadata 속성이 이미 존재합니다: %s.%s" %
                           (driven, metadata_attribute))
    prefix = name or driven.rsplit("|", 1)[-1]
    labels = list(labels) if labels is not None else [
        node.rsplit("|", 1)[-1].rsplit(":", 1)[-1] for node in spaces]
    if len(labels) != len(spaces) or any(not label or ":" in label for label in labels):
        raise ValueError("space enum label 수가 target 수와 같고 빈 값/콜론이 없어야 합니다.")
    if len(set(labels)) != len(labels):
        raise ValueError("space enum label이 중복되었습니다.")
    labels = ":".join(labels)
    created = []
    metadata_created = False
    try:
        cmds.addAttr(attribute_host, longName=attribute, attributeType="enum",
                     enumName=labels, keyable=True)
        cmds.setAttr("%s.%s" % (attribute_host, attribute), default_index)
        constraint = cmds.parentConstraint(
            spaces, driven, maintainOffset=True,
            name=prefix + "_parentConstraint",
        )[0]
        created.append(constraint)
        cmds.addAttr(driven, longName=metadata_attribute, attributeType="message", hidden=True)
        metadata_created = True
        cmds.connectAttr(constraint + ".message", driven + "." + metadata_attribute)
        targets = cmds.parentConstraint(constraint, query=True, targetList=True) or []
        if len(targets) != len(spaces):
            raise RuntimeError("parentConstraint target 수가 입력 space 수와 다릅니다.")
        for index in range(len(spaces)):
            condition = cmds.createNode("condition", name="%s_space%d_condition" % (prefix, index))
            created.append(condition)
            cmds.setAttr(condition + ".operation", 0)  # Equal
            cmds.setAttr(condition + ".secondTerm", index)
            cmds.setAttr(condition + ".colorIfTrueR", 1.0)
            cmds.setAttr(condition + ".colorIfFalseR", 0.0)
            cmds.connectAttr("%s.%s" % (attribute_host, attribute), condition + ".firstTerm")
            weight = "%s.target[%d].targetWeight" % (constraint, index)
            cmds.connectAttr(condition + ".outColorR", weight, force=True)
        return {"driven": driven, "attributeHost": attribute_host,
                "attribute": attribute, "constraint": constraint,
                "conditions": created[1:], "spaces": list(spaces), "createdNodes": created}
    except Exception:
        for node in reversed(created):
            if cmds.objExists(node):
                cmds.delete(node)
        if metadata_created and cmds.attributeQuery(metadata_attribute, node=driven, exists=True):
            cmds.deleteAttr(driven + "." + metadata_attribute)
        if cmds.attributeQuery(attribute, node=attribute_host, exists=True):
            cmds.deleteAttr("%s.%s" % (attribute_host, attribute))
        raise


def switch_space(cmds, driven, placement_group, attribute, new_index, key=False,
                 attribute_host=None):
    """Change the enum and compensate placement in world space to avoid a pop.

    When ``key`` is true, keys the selector and per-target constraint offsets
    at the current frame. Placement animation channels remain untouched.
    Existing keys are retained. With ``key=False``, connected or locked
    selector/offset channels are rejected rather than overwritten.
    """
    resolved_nodes = []
    for node in (driven, placement_group):
        matches = cmds.ls(node, long=True) or []
        if len(matches) != 1 or cmds.nodeType(matches[0]) != "transform":
            raise ValueError("transform 노드가 필요합니다: " + node)
        resolved_nodes.append(matches[0])
    driven, placement_group = resolved_nodes
    if attribute_host is None:
        attribute_host = driven
    host_matches = cmds.ls(attribute_host, long=True) or []
    if len(host_matches) != 1 or cmds.nodeType(host_matches[0]) not in ("transform", "joint"):
        raise ValueError("space enum host는 존재하는 transform/joint여야 합니다: " + str(attribute_host))
    attribute_host = host_matches[0]
    plug = "%s.%s" % (attribute_host, attribute)
    if not cmds.attributeQuery(attribute, node=attribute_host, exists=True):
        raise ValueError("space enum 속성이 없습니다: " + plug)
    enum = cmds.attributeQuery(attribute, node=attribute_host, listEnum=True) or []
    count = len(enum[0].split(":")) if enum else 0
    if not 0 <= new_index < count:
        raise ValueError("선택한 space 인덱스가 범위를 벗어났습니다.")
    frame = cmds.currentTime(query=True)
    incoming = _assert_switchable_plug(cmds, plug, key, frame)
    if key:
        _assert_stepped_curve(cmds, plug, frame)
    old_index = int(cmds.getAttr(plug))
    if not 0 <= old_index < count:
        raise RuntimeError("현재 space enum 값이 유효 범위를 벗어났습니다: " + plug)
    constraint, targets = _space_parent_constraint(cmds, driven, count, attribute)
    if not 0 <= new_index < len(targets):
        raise RuntimeError("constraint target 순서와 space enum 항목 수가 다릅니다: " + constraint)
    target_nodes = [(cmds.ls(target, long=True) or [target])[0] for target in targets]
    target = target_nodes[new_index]
    driven_world = cmds.xform(driven, query=True, worldSpace=True, matrix=True)
    placement_world = cmds.xform(placement_group, query=True, worldSpace=True, matrix=True)
    offset_plugs = ["%s.target[%d].targetOffset%s%s" % (constraint, new_index, component, axis)
                    for component in ("Translate", "Rotate") for axis in "XYZ"]
    offset_inputs = {channel: _assert_switchable_plug(cmds, channel, key, frame)
                     for channel in offset_plugs}
    if key:
        for channel in offset_plugs:
            _assert_stepped_curve(cmds, channel, frame)
    old_offset_plugs = ["%s.target[%d].targetOffset%s%s" % (constraint, old_index, component, axis)
                        for component in ("Translate", "Rotate") for axis in "XYZ"]
    old_offset_inputs = {}
    if key and old_index != new_index:
        old_offset_inputs = {channel: _assert_switchable_plug(cmds, channel, key, frame)
                             for channel in old_offset_plugs}
        for channel in old_offset_plugs:
            _assert_stepped_curve(cmds, channel, frame)
    auto_key = cmds.autoKeyframe(query=True, state=True)
    changed = False
    try:
        cmds.autoKeyframe(state=False)
        with undo_chunk(cmds, "Switch %s Space" % driven):
            changed = True
            if key:
                # Seal the outgoing space's offset at the switch frame so a
                # later key cannot reshape its earlier active interval.
                if old_index != new_index:
                    for channel in old_offset_plugs:
                        value = cmds.getAttr(channel)
                        _key_step_value(cmds, channel, value, frame, old_offset_inputs[channel])
            _set_keyed_plug(cmds, plug, new_index, key, incoming)
            cmds.dgdirty(allPlugs=True)
            cmds.refresh(force=True)
            target_world = cmds.xform(target, query=True, worldSpace=True, matrix=True)
            import maya.api.OpenMaya as om
            offset_matrix = om.MMatrix(driven_world) * om.MMatrix(target_world).inverse()
            offset_transform = om.MTransformationMatrix(offset_matrix)
            offset_translation = offset_transform.translation(om.MSpace.kTransform)
            offset_rotation = offset_transform.rotation(asQuaternion=False)
            target_rotate_order = int(cmds.getAttr(target + ".rotateOrder"))
            order_name = _ROTATE_ORDERS.get(target_rotate_order)
            if order_name is None:
                raise RuntimeError("지원하지 않는 space target rotateOrder입니다: " + target)
            offset_rotation.reorderIt(getattr(om.MEulerRotation, order_name))
            values = {
                "TranslateX": offset_translation.x,
                "TranslateY": offset_translation.y,
                "TranslateZ": offset_translation.z,
                "RotateX": om.MAngle(offset_rotation.x).asDegrees(),
                "RotateY": om.MAngle(offset_rotation.y).asDegrees(),
                "RotateZ": om.MAngle(offset_rotation.z).asDegrees(),
            }
            for suffix, value in values.items():
                channel = "%s.target[%d].targetOffset%s" % (constraint, new_index, suffix)
                if key:
                    _key_step_value(cmds, channel, value, frame, offset_inputs[channel])
                else:
                    cmds.setAttr(channel, value)
            cmds.dgdirty(allPlugs=True)
            cmds.refresh(force=True)
            after = cmds.xform(placement_group, query=True, worldSpace=True, matrix=True)
            delta = max(abs(float(a) - float(b)) for a, b in zip(placement_world, after))
            if delta > 1e-4:
                raise RuntimeError("space 전환 후 world matrix가 보존되지 않았습니다 (delta %.8f)." % delta)
    except Exception:
        if changed:
            try:
                cmds.undo()
            except Exception as rollback_error:
                raise RuntimeError("space 전환이 실패했고 Undo rollback도 실패했습니다: %s" %
                                   rollback_error)
        raise
    finally:
        cmds.autoKeyframe(state=auto_key)
    return {"space": new_index, "placement": placement_group,
            "attributeHost": attribute_host, "worldMatrixPreserved": True,
            "keyed": bool(key), "keysDeleted": False,
            "keyedChannels": (offset_plugs + old_offset_plugs + [plug]) if key else []}
