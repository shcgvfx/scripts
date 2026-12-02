"""Explicit, non-keying pose match primitives for completed rig modules."""
import math
from maya_rig_toolkit.core.matrix_utils import matrix_delta_report, matrix_max_delta
from maya_rig_toolkit.core.transactions import undo_chunk


POSE_TOLERANCE = 1e-4


def _assert_transform_editable(cmds, node):
    if not cmds.objExists(node) or cmds.nodeType(node) not in ("transform", "joint"):
        raise ValueError("변환 노드가 없습니다: " + node)
    for attr in ("translate", "rotate"):
        plug = node + "." + attr
        if cmds.getAttr(plug, lock=True):
            raise RuntimeError("잠긴 채널은 매칭하지 않습니다: " + plug)
        incoming = cmds.listConnections(plug, source=True, destination=False, plugs=True) or []
        if incoming:
            raise RuntimeError("입력 연결이 있는 채널은 매칭하지 않습니다: %s <- %s" % (plug, incoming))


def match_fk_controls(cmds, result_joints, placement_groups):
    """Match FK controls while preserving their current channel values and keys.

    Placement transforms compensate for the current OFFSET/CTL local matrix;
    animated control channels are never zeroed or rewritten by this operation.
    """
    if len(result_joints) != len(placement_groups) or not result_joints:
        raise ValueError("result joint와 FK Placement 그룹의 수가 같고 1개 이상이어야 합니다.")
    for joint, placement in zip(result_joints, placement_groups):
        if not cmds.objExists(joint) or cmds.nodeType(joint) != "joint":
            raise ValueError("result joint가 없습니다: " + joint)
        _assert_transform_editable(cmds, placement)
    from maya.api import OpenMaya as om2

    match_data = []
    for joint, placement in zip(result_joints, placement_groups):
        offset_groups = cmds.listRelatives(placement, children=True, type="transform",
                                           fullPath=True) or []
        if len(offset_groups) != 1:
            raise ValueError("Placement 아래 Offset 그룹을 하나로 특정할 수 없습니다: " + placement)
        controls = cmds.listRelatives(offset_groups[0], children=True, type="transform",
                                      fullPath=True) or []
        controls = [node for node in controls if node.rsplit("|", 1)[-1].endswith("_CTL")]
        if len(controls) != 1:
            raise ValueError("Offset 아래 Control을 하나로 특정할 수 없습니다: " + offset_groups[0])
        placement_matrix = om2.MMatrix(cmds.xform(placement, query=True, worldSpace=True,
                                                   matrix=True))
        control_matrix = om2.MMatrix(cmds.xform(controls[0], query=True, worldSpace=True,
                                                 matrix=True))
        relative_control_matrix = control_matrix * placement_matrix.inverse()
        target_matrix = om2.MMatrix(cmds.xform(joint, query=True, worldSpace=True,
                                                matrix=True))
        target_placement_matrix = relative_control_matrix.inverse() * target_matrix
        match_data.append((placement, target_placement_matrix))
    changed = []
    for placement, target_matrix in match_data:
        cmds.xform(placement, worldSpace=True, matrix=list(target_matrix))
        changed.append(placement)
    return {"matched": changed, "keyed": False, "keysDeleted": False}


def pole_vector_position(hip, knee, ankle, distance_multiplier=1.0):
    """Return a stable PV point by projecting the knee onto the hip-ankle axis."""
    if distance_multiplier <= 0:
        raise ValueError("pole vector 거리 배수는 0보다 커야 합니다.")
    axis = [ankle[i] - hip[i] for i in range(3)]
    length2 = sum(v * v for v in axis)
    if length2 < 1e-12:
        raise ValueError("hip과 ankle 위치가 같아 bend plane을 계산할 수 없습니다.")
    amount = sum((knee[i] - hip[i]) * axis[i] for i in range(3)) / length2
    projected = [hip[i] + amount * axis[i] for i in range(3)]
    normal = [knee[i] - projected[i] for i in range(3)]
    magnitude = math.sqrt(sum(v * v for v in normal))
    if magnitude < 1e-8:
        raise ValueError("관절이 일직선입니다. Rest/preferred angle에서 PV 방향을 정하세요.")
    segment_scale = math.sqrt(length2) * distance_multiplier
    return [knee[i] + normal[i] / magnitude * segment_scale for i in range(3)]


def match_ik_controls(cmds, hip_joint, knee_joint, ankle_joint,
                      ik_placement, pv_placement, distance_multiplier=1.0):
    """Place IK and PV controls at the active result pose without keying."""
    for joint in (hip_joint, knee_joint, ankle_joint):
        if not cmds.objExists(joint) or cmds.nodeType(joint) != "joint":
            raise ValueError("IK matching joint가 없습니다: " + joint)
    _assert_transform_editable(cmds, ik_placement)
    _assert_transform_editable(cmds, pv_placement)
    hip = cmds.xform(hip_joint, query=True, worldSpace=True, translation=True)
    knee = cmds.xform(knee_joint, query=True, worldSpace=True, translation=True)
    ankle = cmds.xform(ankle_joint, query=True, worldSpace=True, translation=True)
    pv = pole_vector_position(hip, knee, ankle, distance_multiplier)
    ankle_position = cmds.xform(ankle_joint, query=True, worldSpace=True, translation=True)
    ankle_rotation = cmds.xform(ankle_joint, query=True, worldSpace=True, rotation=True)
    cmds.xform(ik_placement, worldSpace=True, translation=ankle_position, rotation=ankle_rotation)
    cmds.xform(pv_placement, worldSpace=True, translation=pv)
    return {"ikPlacement": ik_placement, "pvPlacement": pv_placement,
            "poleVectorPosition": pv, "keyed": False, "keysDeleted": False}


def _validate_mode_channel(cmds, settings_control, attribute="ikFk"):
    if not cmds.objExists(settings_control) or cmds.nodeType(settings_control) != "transform":
        raise ValueError("IK/FK 설정 컨트롤이 없습니다: " + settings_control)
    plug = settings_control + "." + attribute
    if not cmds.attributeQuery(attribute, node=settings_control, exists=True):
        raise ValueError("IK/FK 설정 속성이 없습니다: " + plug)
    if cmds.getAttr(plug, lock=True):
        raise RuntimeError("잠긴 IK/FK 설정 속성은 변경하지 않습니다: " + plug)
    incoming = cmds.listConnections(plug, source=True, destination=False, plugs=True) or []
    if incoming:
        raise RuntimeError("키 또는 입력 연결이 있는 IK/FK 설정은 자동 전환하지 않습니다: %s <- %s" %
                           (plug, ", ".join(incoming)))
    if cmds.keyframe(plug, query=True, keyframeCount=True) or 0:
        raise RuntimeError("키가 있는 IK/FK 설정은 자동 전환하지 않습니다: " + plug)
    return plug


def _capture_world_matrices(cmds, nodes):
    return {node: cmds.xform(node, query=True, worldSpace=True, matrix=True)
            for node in nodes}


def _capture_world_poses(cmds, nodes):
    return {node: (cmds.xform(node, query=True, worldSpace=True, translation=True),
                   cmds.xform(node, query=True, worldSpace=True, rotation=True))
            for node in nodes}


def _verify_world_matrices(cmds, expected, tolerance=POSE_TOLERANCE):
    deltas = {}
    failures = []
    for node, matrix in expected.items():
        if not cmds.objExists(node):
            raise RuntimeError("포즈 검증 대상이 사라졌습니다: " + node)
        actual = cmds.xform(node, query=True, worldSpace=True, matrix=True)
        delta = matrix_max_delta(matrix, actual)
        deltas[node] = delta
        if delta > tolerance:
            components = matrix_delta_report(matrix, actual)
            failures.append("%s (matrix delta %.8f, translation %.8f, rotation %.5f°)" %
                            (node, delta, components["translationDistance"],
                             components["rotationDegrees"]))
    if failures:
        raise RuntimeError("IK/FK 전환 후 포즈가 달라졌습니다 (허용 %.8f): %s" %
                           (tolerance, "; ".join(failures)))
    return deltas


def _vector_sub(a, b):
    return [float(a[index]) - float(b[index]) for index in range(3)]


def _vector_dot(a, b):
    return sum(float(a[index]) * float(b[index]) for index in range(3))


def _vector_cross(a, b):
    return [a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0]]


def _vector_length(value):
    return math.sqrt(_vector_dot(value, value))


def _vector_scale(value, amount):
    return [float(component) * amount for component in value]


def _project_to_axis(point, origin, axis_unit):
    return [origin[index] + axis_unit[index] * _vector_dot(_vector_sub(point, origin), axis_unit)
            for index in range(3)]


def _rotate_vector(vector, axis_unit, angle):
    cosine, sine = math.cos(angle), math.sin(angle)
    cross = _vector_cross(axis_unit, vector)
    amount = _vector_dot(axis_unit, vector) * (1.0 - cosine)
    return [vector[index] * cosine + cross[index] * sine + axis_unit[index] * amount
            for index in range(3)]


def refine_pole_vector(cmds, result_joints, solver_joints, pv_placement,
                       distance_multiplier=1.0, tolerance=POSE_TOLERANCE,
                       max_iterations=8):
    """Iteratively align an RP solver's middle joint with a target pose plane.

    The initial analytic PV estimate can differ slightly from Maya's current
    solver plane when joints carry nontrivial rotations. This corrects that
    residual using evaluated solver output, without changing bone lengths.
    """
    if len(result_joints) < 3 or len(solver_joints) < 3:
        raise ValueError("pole vector 보정에는 result/solver chain의 joint 3개 이상이 필요합니다.")
    if distance_multiplier <= 0 or max_iterations < 1:
        raise ValueError("PV 거리 배수와 반복 횟수는 양수여야 합니다.")
    _assert_transform_editable(cmds, pv_placement)
    target_nodes, solver_nodes = [], []
    for node, output in ((name, target_nodes) for name in result_joints[:3]):
        matches = cmds.ls(node, long=True) or []
        if len(matches) != 1 or cmds.nodeType(matches[0]) != "joint":
            raise ValueError("result joint가 없거나 이름이 모호합니다: " + node)
        output.append(matches[0])
    for node in solver_joints[:3]:
        matches = cmds.ls(node, long=True) or []
        if len(matches) != 1 or cmds.nodeType(matches[0]) != "joint":
            raise ValueError("IK solver joint가 없거나 이름이 모호합니다: " + node)
        solver_nodes.append(matches[0])

    target_positions = [cmds.xform(node, query=True, worldSpace=True, translation=True)
                        for node in target_nodes]
    axis = _vector_sub(target_positions[2], target_positions[0])
    axis_length = _vector_length(axis)
    if axis_length < 1e-8:
        raise ValueError("IK root와 end 위치가 같아 bend plane을 계산할 수 없습니다.")
    axis_unit = _vector_scale(axis, 1.0 / axis_length)
    target_projection = _project_to_axis(target_positions[1], target_positions[0], axis_unit)
    desired_normal = _vector_sub(target_positions[1], target_projection)
    if _vector_length(desired_normal) < 1e-8:
        raise ValueError("현재 result chain이 일직선이라 pole vector 방향이 모호합니다.")

    solver_positions = [cmds.xform(node, query=True, worldSpace=True, translation=True)
                        for node in solver_nodes]
    if (_vector_length(_vector_sub(solver_positions[0], target_positions[0])) > tolerance or
            _vector_length(_vector_sub(solver_positions[2], target_positions[2])) > tolerance):
        raise RuntimeError("IK root/end 위치가 result와 일치하지 않아 PV만으로 매칭할 수 없습니다.")
    target_lengths = (_vector_length(_vector_sub(target_positions[1], target_positions[0])),
                      _vector_length(_vector_sub(target_positions[2], target_positions[1])))
    solver_lengths = (_vector_length(_vector_sub(solver_positions[1], solver_positions[0])),
                      _vector_length(_vector_sub(solver_positions[2], solver_positions[1])))
    if any(abs(a - b) > max(tolerance, 1e-4) for a, b in zip(target_lengths, solver_lengths)):
        raise RuntimeError("IK/Result bone length가 달라 pole vector 매칭으로 포즈를 보존할 수 없습니다.")

    distance = max(axis_length * float(distance_multiplier), 1.0)
    pv_position = cmds.xform(pv_placement, query=True, worldSpace=True, translation=True)
    pv_projection = _project_to_axis(pv_position, target_positions[0], axis_unit)
    current_normal = _vector_sub(pv_position, pv_projection)
    if _vector_length(current_normal) < 1e-8:
        current_normal = desired_normal
    final_error = float("inf")
    iterations = 0
    for iterations in range(1, max_iterations + 1):
        cmds.dgdirty(allPlugs=True)
        solver_knee = cmds.xform(solver_nodes[1], query=True, worldSpace=True, translation=True)
        solver_projection = _project_to_axis(solver_knee, target_positions[0], axis_unit)
        actual_normal = _vector_sub(solver_knee, solver_projection)
        desired_error = _vector_length(_vector_sub(solver_knee, target_positions[1]))
        final_error = desired_error
        if desired_error <= tolerance:
            break
        if _vector_length(actual_normal) < 1e-8:
            raise RuntimeError("IK solver가 일직선 상태라 PV 방향을 안정적으로 보정할 수 없습니다.")
        cross = _vector_cross(actual_normal, desired_normal)
        angle = math.atan2(_vector_dot(axis_unit, cross), _vector_dot(actual_normal, desired_normal))
        current_normal = _rotate_vector(current_normal, axis_unit, angle)
        current_length = _vector_length(current_normal)
        if current_length < 1e-8:
            current_normal = list(desired_normal)
            current_length = _vector_length(current_normal)
        current_normal = _vector_scale(current_normal, distance / current_length)
        new_pv = [target_projection[index] + current_normal[index] for index in range(3)]
        cmds.xform(pv_placement, worldSpace=True, translation=new_pv)
    cmds.dgdirty(allPlugs=True)
    solver_knee = cmds.xform(solver_nodes[1], query=True, worldSpace=True, translation=True)
    final_error = _vector_length(_vector_sub(solver_knee, target_positions[1]))
    if final_error > tolerance:
        raise RuntimeError("Pole Vector 보정 후에도 elbow/knee 차이가 큽니다: %.8f (허용 %.8f)" %
                           (final_error, tolerance))
    return {"pvPlacement": pv_placement, "iterations": iterations,
            "middleJointError": final_error, "tolerance": float(tolerance)}


def _match_and_switch(cmds, match_operation, result_joints, target_placements,
                      settings_control, target_mode, verify_joints=None,
                      ik_control=None, require_zero_attributes=(),
                      attribute="ikFk", tolerance=POSE_TOLERANCE):
    if not result_joints or not target_placements:
        raise ValueError("result joint와 target placement가 필요합니다.")
    unique_results = []
    for joint in result_joints:
        matches = cmds.ls(joint, long=True) or []
        if len(matches) != 1 or cmds.nodeType(matches[0]) != "joint":
            raise ValueError("result joint가 없거나 이름이 모호합니다: " + joint)
        unique_results.append(matches[0])
    for placement in target_placements:
        _assert_transform_editable(cmds, placement)
    for joint in verify_joints or unique_results:
        matches = cmds.ls(joint, long=True) or []
        if len(matches) != 1 or cmds.nodeType(matches[0]) != "joint":
            raise ValueError("전환 검증 joint가 없거나 이름이 모호합니다: " + joint)
    verify_joints = [cmds.ls(joint, long=True)[0] for joint in (verify_joints or unique_results)]
    settings_plug = _validate_mode_channel(cmds, settings_control, attribute)
    old_mode = cmds.getAttr(settings_plug)
    if not 0.0 <= float(target_mode) <= 1.0:
        raise ValueError("ikFk 전환 값은 0에서 1 사이여야 합니다.")
    if ik_control:
        if not cmds.objExists(ik_control) or cmds.nodeType(ik_control) != "transform":
            raise ValueError("IK 컨트롤이 없습니다: " + ik_control)
        for name in require_zero_attributes:
            plug = ik_control + "." + name
            if not cmds.attributeQuery(name, node=ik_control, exists=True):
                raise ValueError("포즈 매칭에 필요한 IK 속성이 없습니다: " + plug)
            value = cmds.getAttr(plug)
            if abs(float(value)) > 1e-6:
                raise RuntimeError("발 roll/bank 등 IK offset이 0이 아니어서 안전하게 매칭할 수 없습니다: %s=%.6f" %
                                   (plug, float(value)))

    expected = _capture_world_matrices(cmds, verify_joints)
    original_placements = _capture_world_poses(cmds, target_placements)
    completed = False
    try:
        with undo_chunk(cmds, "Match IK FK Pose"):
            match_operation()
            cmds.setAttr(settings_plug, float(target_mode))
            cmds.dgdirty(allPlugs=True)
            deltas = _verify_world_matrices(cmds, expected, tolerance=tolerance)
            completed = True
    except Exception:
        try:
            cmds.setAttr(settings_plug, float(old_mode))
            for node, (translation, rotation) in original_placements.items():
                if cmds.objExists(node):
                    cmds.xform(node, worldSpace=True, translation=translation, rotation=rotation)
            cmds.dgdirty(allPlugs=True)
        except Exception as rollback_error:
            raise RuntimeError("IK/FK 매칭이 실패했고 컨트롤/설정 복구도 실패했습니다: %s" %
                               rollback_error)
        raise
    return {"matched": list(target_placements), "settingsPlug": settings_plug,
            "mode": float(target_mode), "verified": completed,
            "poseDeltas": deltas, "tolerance": float(tolerance),
            "keyed": False, "keysDeleted": False}


def match_fk_to_ik(cmds, result_joints, placement_groups, settings_control,
                   verify_joints=None, attribute="ikFk", tolerance=POSE_TOLERANCE):
    """Match FK controls to the current result pose, switch to FK, verify output."""
    return _match_and_switch(
        cmds, lambda: match_fk_controls(cmds, result_joints, placement_groups),
        result_joints, placement_groups, settings_control, 0.0,
        verify_joints=verify_joints, attribute=attribute, tolerance=tolerance)


def match_ik_to_fk(cmds, hip_joint, knee_joint, ankle_joint, ik_placement,
                   pv_placement, settings_control, verify_joints=None,
                   ik_control=None, require_zero_attributes=(),
                   distance_multiplier=1.0, attribute="ikFk",
                   tolerance=POSE_TOLERANCE, solver_joints=None):
    """Match IK/PV controls to the current result pose, switch to IK, verify output."""
    placements = [ik_placement, pv_placement]
    result_joints = [hip_joint, knee_joint, ankle_joint]
    solver_joints = list(solver_joints or (hip_joint, knee_joint, ankle_joint))
    match_result = {}

    def perform_match():
        match_ik_controls(cmds, hip_joint, knee_joint, ankle_joint,
                          ik_placement, pv_placement,
                          distance_multiplier=distance_multiplier)
        match_result.update(refine_pole_vector(
            cmds, (hip_joint, knee_joint, ankle_joint), solver_joints,
            pv_placement, distance_multiplier=distance_multiplier,
            tolerance=tolerance))

    result = _match_and_switch(
        cmds, perform_match,
        result_joints, placements, settings_control, 1.0,
        verify_joints=verify_joints, ik_control=ik_control,
        require_zero_attributes=require_zero_attributes,
        attribute=attribute, tolerance=tolerance)
    result.update(match_result)
    return result


def preview_match(cmds, source, targets):
    if not cmds.objExists(source) or not targets:
        raise ValueError("source와 target 목록이 필요합니다.")
    return [{"source": source, "target": target,
             "worldMatrix": cmds.xform(source, query=True, worldSpace=True, matrix=True)}
            for target in targets]
