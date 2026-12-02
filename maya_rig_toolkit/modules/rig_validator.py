"""Non-destructive naming, hierarchy, joint and solver diagnostics."""
import json
import math

from maya_rig_toolkit.core.naming import validate_name
from maya_rig_toolkit.core.hierarchy import validate_control_hierarchy
from maya_rig_toolkit.core.joint_utils import skin_clusters_for_joint


def _node_uuid(cmds, node):
    matches = cmds.ls(node, uuid=True) or []
    return matches[0] if len(matches) == 1 else None


def _same_plug(cmds, first, second):
    if not first or not second or "." not in first or "." not in second:
        return False
    first_node, first_attr = first.split(".", 1)
    second_node, second_attr = second.split(".", 1)
    return first_attr == second_attr and _node_uuid(cmds, first_node) == _node_uuid(cmds, second_node)


def _validate_control_transform_inputs(cmds, report, dag_nodes):
    """Report animator controls whose transform channels have DG inputs.

    Some rigs intentionally constrain controls. This check is diagnostic only:
    it does not classify such connections as invalid or attempt to remove them.
    """
    for node in dag_nodes:
        leaf = node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]
        if not leaf.casefold().endswith(("_ctl", "_ctrl")):
            continue
        driven_channels = []
        for compound, axes in (("translate", "XYZ"), ("rotate", "XYZ")):
            for axis in axes:
                plug = "%s.%s%s" % (node, compound, axis)
                try:
                    sources = cmds.listConnections(
                        plug, source=True, destination=False, plugs=True
                    ) or []
                except Exception as exc:
                    report.append({
                        "severity": "WARNING", "node": plug,
                        "category": "control_input",
                        "message": "컨트롤 채널 입력 연결을 조회하지 못했습니다: %s" % exc,
                    })
                    continue
                if sources:
                    full_sources = []
                    for source in sources:
                        if "." not in source:
                            full_sources.append(source)
                            continue
                        source_node, source_attribute = source.rsplit(".", 1)
                        source_paths = cmds.ls(source_node, long=True) or []
                        source_node = source_paths[0] if len(source_paths) == 1 else source_node
                        full_sources.append(source_node + "." + source_attribute)
                    driven_channels.append((plug, full_sources))
        if driven_channels:
            details = "; ".join(
                "%s <- %s" % (plug.rsplit(".", 1)[-1], ", ".join(sources))
                for plug, sources in driven_channels
            )
            report.append({
                "severity": "WARNING", "node": node,
                "category": "control_input",
                "message": (
                    "컨트롤 이동/회전 채널에 입력 연결이 있습니다. 의도된 구동인지, "
                    "애니메이터가 해당 채널을 키 설정할 수 있는지 확인하세요. " + details
                ),
            })


def _validate_uniform_scale(cmds, report):
    """Validate the master-scale control and direct rig-group scale links.

    Older rigs may use M_global_CTL; the current compact scaffold uses
    M_root_CTL as its single uniform-scale host. This function is diagnostic
    only and never locks, connects, or changes scale channels.
    """
    transforms = cmds.ls(type="transform", long=True) or []
    def unqualified_leaf(node):
        return node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]
    global_controls = [node for node in transforms if unqualified_leaf(node) == "M_global_CTL"]
    root_controls = [node for node in transforms if unqualified_leaf(node) == "M_root_CTL"]
    if len(global_controls) > 1:
        report.append({"severity": "ERROR", "node": "M_global_CTL", "category": "global_scale",
                       "message": "M_global_CTL이 중복되어 master uniform scale 대상을 하나로 결정할 수 없습니다."})
        return
    if global_controls:
        control = global_controls[0]
    elif len(root_controls) == 1:
        control = root_controls[0]
    elif len(root_controls) > 1:
        report.append({"severity": "ERROR", "node": "M_root_CTL", "category": "global_scale",
                       "message": "M_root_CTL이 중복되어 master uniform scale 대상을 하나로 결정할 수 없습니다."})
        return
    else:
        return

    scale_x = control + ".scaleX"
    scale_values = {axis: float(cmds.getAttr(control + ".scale" + axis)) for axis in "XYZ"}
    for axis in "YZ":
        plug = control + ".scale" + axis
        sources = cmds.listConnections(plug, source=True, destination=False, plugs=True) or []
        linked = len(sources) == 1 and _same_plug(cmds, sources[0], scale_x)
        if linked:
            continue
        if sources:
            report.append({"severity": "ERROR", "node": plug, "category": "global_scale",
                           "message": "master scale 입력이 둘 이상의 control scaleX에 연결되어 중복 구동될 수 있습니다: %s" % ", ".join(sources)})
        elif abs(scale_values[axis] - scale_values["X"]) > 1e-4:
            report.append({"severity": "ERROR", "node": plug, "category": "global_scale",
                           "message": "master control scale이 비균일합니다: X=%g, %s=%g" %
                                      (scale_values["X"], axis, scale_values[axis])})
        else:
            report.append({"severity": "WARNING", "node": plug, "category": "global_scale",
                           "message": "master scale은 %s 채널이 scaleX를 따라야 합니다. 비균일 scale은 지원하지 않습니다." % axis})

    rig_roots = [node for node in transforms if unqualified_leaf(node) == "CHARACTER_RIG_GRP"]
    if len(rig_roots) != 1:
        return
    direct_children = cmds.listRelatives(rig_roots[0], children=True, fullPath=True,
                                         type="transform") or []
    for role in ("SKELETON_GRP", "ENVELOPE_GRP", "SYSTEMS_GRP", "GEOMETRY_GRP"):
        groups = [node for node in direct_children
                  if unqualified_leaf(node) == role]
        if len(groups) != 1:
            continue
        group = groups[0]
        for axis in "XYZ":
            plug = group + ".scale" + axis
            sources = cmds.listConnections(plug, source=True, destination=False, plugs=True) or []
            linked = len(sources) == 1 and _same_plug(cmds, sources[0], scale_x)
            if linked:
                continue
            severity = "ERROR" if sources else "WARNING"
            message = ("rig output group scale이 master scaleX와 중복 연결되어 있습니다: %s" % ", ".join(sources)
                       if sources else "rig output group scale이 master scaleX에 연결되지 않았습니다. global scale 전달을 확인하세요.")
            report.append({"severity": severity, "node": plug, "category": "global_scale",
                           "message": message})


def _validate_module_handle(cmds, report, module, handle, expected_solver,
                            chain, effector, pole_vector=False):
    if not handle or not cmds.objExists(handle):
        report.append({"severity": "ERROR", "node": handle or module,
                       "message": "%s 모듈의 IK Handle이 누락되었습니다." % module})
        return
    if cmds.nodeType(handle) != "ikHandle":
        report.append({"severity": "ERROR", "node": handle,
                       "message": "예상한 IK Handle이 ikHandle 노드가 아닙니다."})
        return
    actual_solver = cmds.ikHandle(handle, query=True, solver=True)
    if actual_solver != expected_solver:
        report.append({"severity": "ERROR", "node": handle,
                       "message": "solver 불일치: expected %s, found %s." %
                                  (expected_solver, actual_solver)})
    if chain:
        expected_start = _node_uuid(cmds, chain[0])
        actual_start = cmds.ikHandle(handle, query=True, startJoint=True)
        if not expected_start or _node_uuid(cmds, actual_start) != expected_start:
            report.append({"severity": "ERROR", "node": handle,
                           "message": "IK Handle 시작 joint가 module metadata의 IK chain과 다릅니다."})
    actual_effector = cmds.ikHandle(handle, query=True, endEffector=True)
    if not actual_effector or not cmds.objExists(actual_effector):
        report.append({"severity": "ERROR", "node": handle,
                       "message": "IK Handle Effector가 누락되었습니다."})
    else:
        if effector and _node_uuid(cmds, actual_effector) != _node_uuid(cmds, effector):
            report.append({"severity": "ERROR", "node": actual_effector,
                           "message": "IK Handle의 Effector가 module metadata와 다릅니다."})
        if chain:
            connected_joints = cmds.listConnections(actual_effector + ".translateX", source=True,
                                                    destination=False, type="joint") or []
            end_joint = (cmds.ls(connected_joints[0], long=True) or [None])[0] if connected_joints else None
            if not end_joint or _node_uuid(cmds, end_joint) != _node_uuid(cmds, chain[-1]):
                report.append({"severity": "ERROR", "node": actual_effector,
                               "message": "IK Handle 종료 joint가 module metadata의 IK chain과 다릅니다."})
    if pole_vector and not (cmds.listConnections(handle, source=True, destination=False,
                                                   type="poleVectorConstraint") or []):
        report.append({"severity": "ERROR", "node": handle,
                       "message": "RP IK Handle에 Pole Vector Constraint가 없습니다."})


def _module_outputs(cmds, metadata):
    value = cmds.getAttr(metadata + ".outputAttachmentsJson") or "{}"
    try:
        result = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return result if isinstance(result, dict) else {}


def _validate_space_switch(cmds, report, module, switch):
    driven = switch.get("driven")
    attribute = switch.get("attribute")
    constraint = switch.get("constraint")
    spaces = switch.get("spaces") or []
    if not driven or not cmds.objExists(driven):
        report.append({"severity": "ERROR", "node": module,
                       "message": "space switching driven group이 metadata에서 누락되었습니다."})
        return
    conditions = switch.get("conditions") or []
    enum_sources = set()
    for condition in conditions:
        if cmds.objExists(condition) and cmds.nodeType(condition) == "condition":
            source = cmds.connectionInfo(condition + ".firstTerm", sourceFromDestination=True)
            if source:
                enum_sources.add(source)
    if len(enum_sources) != 1:
        report.append({"severity": "ERROR", "node": driven,
                       "message": "space 전환 속성의 enum label이 연결 대상 수와 일치하지 않습니다."})
        return
    enum_source = next(iter(enum_sources))
    enum_host, separator, enum_attribute = enum_source.partition(".")
    if not separator or not cmds.objExists(enum_host) or not cmds.attributeQuery(enum_attribute, node=enum_host, exists=True):
        report.append({"severity": "ERROR", "node": enum_source,
                       "message": "space switching enum 속성을 읽을 수 없거나 대상이 유효하지 않습니다."})
        return
    enum = cmds.attributeQuery(enum_attribute, node=enum_host, listEnum=True) or []
    labels = enum[0].split(":") if enum else []
    if len(labels) != len(spaces) or len(spaces) < 2:
        report.append({"severity": "ERROR", "node": driven,
                       "message": "space enum 항목 수와 target 수가 일치하지 않습니다."})
    if not constraint or not cmds.objExists(constraint) or cmds.nodeType(constraint) != "parentConstraint":
        report.append({"severity": "ERROR", "node": constraint or driven,
                       "message": "space switching parentConstraint가 누락되었거나 형식이 잘못되었습니다."})
        return
    actual_targets = cmds.parentConstraint(constraint, query=True, targetList=True) or []
    if len(actual_targets) != len(spaces):
        report.append({"severity": "ERROR", "node": constraint,
                       "message": "space constraint target 수가 metadata와 다릅니다."})
    for index, target in enumerate(spaces):
        if not cmds.objExists(target):
            report.append({"severity": "ERROR", "node": target,
                           "message": "space target이 누락되었습니다."})
        elif index < len(actual_targets) and _node_uuid(cmds, target) != _node_uuid(cmds, actual_targets[index]):
            report.append({"severity": "ERROR", "node": constraint,
                           "message": "space constraint target 순서가 metadata와 다릅니다."})
    if len(conditions) != len(spaces):
        report.append({"severity": "ERROR", "node": driven,
                       "message": "space enum용 condition 노드 수가 target 수와 다릅니다."})
    for index, condition in enumerate(conditions):
        if not cmds.objExists(condition) or cmds.nodeType(condition) != "condition":
            report.append({"severity": "ERROR", "node": condition,
                           "message": "space enum condition 노드가 누락되었습니다."})
            continue
        if index >= len(spaces):
            continue
        expected_source = enum_source
        actual_source = cmds.connectionInfo(condition + ".firstTerm", sourceFromDestination=True)
        if not _same_plug(cmds, actual_source, expected_source):
            report.append({"severity": "ERROR", "node": condition,
                           "message": "space condition이 올바른 enum 입력에 연결되지 않았습니다."})
        if int(cmds.getAttr(condition + ".secondTerm")) != index:
            report.append({"severity": "ERROR", "node": condition,
                           "message": "space condition의 enum 인덱스 비교값이 잘못되었습니다."})
        target_weight = "%s.target[%d].targetWeight" % (constraint, index)
        weight_source = cmds.connectionInfo(target_weight, sourceFromDestination=True)
        expected_weight_source = condition + ".outColorR"
        if not _same_plug(cmds, weight_source, expected_weight_source):
            report.append({"severity": "ERROR", "node": condition,
                           "message": "space condition이 해당 constraint target weight를 구동하지 않습니다."})

def _numeric_values(value):
    if isinstance(value, (tuple, list)):
        result = []
        for item in value:
            result.extend(_numeric_values(item))
        return result
    try:
        return [float(value)]
    except (TypeError, ValueError):
        return []


def _resolve_axis_exceptions(cmds, exceptions):
    resolved = {}
    issues = []
    for node, reason in (exceptions or {}).items():
        matches = cmds.ls(node, long=True) or []
        if len(matches) != 1 or cmds.nodeType(matches[0]) != "joint":
            issues.append({"severity": "WARNING", "node": node,
                           "message": "Joint axis 예외 대상을 하나의 joint로 확인할 수 없습니다."})
            continue
        resolved[matches[0]] = str(reason).strip() or "문서화된 해부학적 분기"
    return resolved, issues


def validate_scene(cmds, joint_axis_exceptions=None):
    """Return non-destructive scene diagnostics.

    ``joint_axis_exceptions`` maps a resolvable full DAG path or unique joint
    name to a human-readable reason for non-Y child translation. Exceptions
    suppress only the X/Z bone-axis warning; they never alter joint data.
    """
    report=[]
    nodes=cmds.ls(dag=True, long=True) or []
    # Preserve namespaces in duplicate checks: nsA:joint and nsB:joint are
    # distinct Maya identifiers even though their unqualified leaf is equal.
    leaves = [n.rsplit("|", 1)[-1] for n in nodes]
    counts = {}
    for leaf in leaves: counts[leaf] = counts.get(leaf, 0) + 1
    unqualified_counts = {}
    for leaf in leaves:
        unqualified = leaf.rsplit(":", 1)[-1]
        unqualified_counts[unqualified] = unqualified_counts.get(unqualified, 0) + 1
    for node, leaf in zip(nodes, leaves):
        if counts[leaf] > 1:
            report.append({"severity":"WARNING", "node":node, "message":"짧은 이름이 중복됩니다. 명령은 전체 DAG 경로를 사용하세요."})
        unqualified = leaf.rsplit(":", 1)[-1]
        if unqualified_counts[unqualified] > 1 and counts[leaf] == 1:
            report.append({"severity": "WARNING", "node": node,
                           "message": "namespace를 제외한 이름이 중복됩니다. namespace 포함 DAG 경로를 사용하세요."})
    relevant = [n for n, leaf in zip(nodes, leaves) if leaf.endswith(("_CTL", "_ENV", "_JNT", "_GRP", "_placement", "_offset", "_ctl", "_env", "_jnt"))]
    for node in relevant:
        for issue in validate_name(node):
            report.append({"severity":"WARNING", "node":issue.node, "message":issue.message})
    for issue in validate_control_hierarchy(cmds, nodes):
        report.append({"severity":issue.severity,"node":issue.node,"message":issue.message})
    _validate_control_transform_inputs(cmds, report, nodes)
    axis_exceptions, exception_issues = _resolve_axis_exceptions(cmds, joint_axis_exceptions)
    report.extend(exception_issues)
    for joint in cmds.ls(type="joint", long=True) or []:
        t=cmds.getAttr(joint+".translate")[0]
        joint_parent = cmds.listRelatives(joint, parent=True, fullPath=True) or []
        parent_is_joint = bool(joint_parent and cmds.nodeType(joint_parent[0]) == "joint")
        if parent_is_joint and (abs(t[0]) > 1e-4 or abs(t[2]) > 1e-4):
            exception_reason = axis_exceptions.get(joint)
            if exception_reason:
                report.append({"severity": "INFO", "node": joint,
                               "message": "문서화된 비-Y 축 예외: %s" % exception_reason})
            else:
                report.append({"severity":"WARNING","node":joint,
                               "message":"자식 joint translateX/Z가 0이 아닙니다. 특수 분기일 수 있어 자동 수정하지 않았습니다."})
        ro=cmds.getAttr(joint+".rotateOrder")
        jo=cmds.getAttr(joint+".jointOrient")[0]
        if ro not in range(6) or len(jo)!=3:
            report.append({"severity":"ERROR","node":joint,"message":"회전 순서 또는 Joint Orient를 읽을 수 없습니다."})
        if not all(math.isfinite(value) for value in _numeric_values(jo)):
            report.append({"severity": "ERROR", "node": joint,
                           "message": "Joint Orient에 NaN 또는 무한 값이 있습니다."})
        local_matrix = cmds.getAttr(joint + ".matrix")
        world_matrix = cmds.xform(joint, query=True, worldSpace=True, matrix=True)
        if (len(_numeric_values(local_matrix)) != 16 or len(_numeric_values(world_matrix)) != 16 or
                not all(math.isfinite(value) for value in
                        _numeric_values(local_matrix) + _numeric_values(world_matrix))):
            report.append({"severity": "ERROR", "node": joint,
                           "message": "Local/World Matrix가 유효한 4×4 유한 행렬이 아닙니다."})
        children = cmds.listRelatives(joint, children=True, type="joint", fullPath=True) or []
        for child in children:
            child_translate = cmds.getAttr(child + ".translate")[0]
            bone_length = math.sqrt(sum(float(value) ** 2 for value in child_translate))
            if not math.isfinite(bone_length) or bone_length < 1e-8:
                report.append({"severity": "WARNING", "node": child,
                               "message": "Joint chain의 child translate bone length가 0이거나 유효하지 않습니다."})
        if not cmds.attributeQuery("preferredAngle", node=joint, exists=True):
            report.append({"severity":"INFO","node":joint,"message":"preferredAngle 속성이 없습니다. RP IK 굽힘 방향은 별도 점검이 필요합니다."})
        else:
            preferred = cmds.getAttr(joint + ".preferredAngle")
            if not all(math.isfinite(value) for value in _numeric_values(preferred)):
                report.append({"severity": "ERROR", "node": joint,
                               "message": "Preferred Angle에 NaN 또는 무한 값이 있습니다."})
        if not (cmds.listRelatives(joint, children=True, type="joint", fullPath=True) or []):
            report.append({"severity":"INFO","node":joint,"message":"말단 조인트입니다. Bone length 진단 대상에서 제외했습니다."})
    for handle in cmds.ls(type="ikHandle", long=True) or []:
        solver = cmds.ikHandle(handle, query=True, solver=True)
        start = cmds.ikHandle(handle, query=True, startJoint=True)
        end = cmds.ikHandle(handle, query=True, endEffector=True)
        if not start or not end:
            report.append({"severity":"ERROR","node":handle,"message":"IK Handle의 start/end 연결을 확인할 수 없습니다."})
        report.append({"severity":"INFO","node":handle,"message":"solver=%s, start=%s, effector=%s"%(solver,start,end)})
        if solver == "ikRPsolver":
            pole_nodes = cmds.listConnections(handle, source=True, destination=False,
                                              type="poleVectorConstraint") or []
            if not pole_nodes:
                report.append({"severity": "WARNING", "node": handle,
                               "message": "RP IK handle에 Pole Vector Constraint가 없습니다."})
        if solver == "ikSplineSolver" and end:
            end_joint = cmds.listRelatives(end, parent=True, type="joint", fullPath=True) or []
            end_names = [node.rsplit("|", 1)[-1].casefold() for node in end_joint]
            if any("upchest" in name for name in end_names):
                report.append({"severity":"ERROR", "node":handle,
                               "message":"Spline IK는 chest에서 끝나야 합니다. upChest를 solver chain에 포함하지 마세요."})

    constraint_types = ("pointConstraint", "orientConstraint", "parentConstraint",
                        "scaleConstraint", "aimConstraint", "poleVectorConstraint")
    driven_constraints = {}
    for constraint_type in constraint_types:
        for constraint in cmds.ls(type=constraint_type, long=True) or []:
            driven = cmds.listConnections(constraint, source=False, destination=True,
                                          type="transform") or []
            for target in set(driven):
                driven_constraints.setdefault((constraint_type, target), []).append(constraint)
    for (constraint_type, target), constraints in driven_constraints.items():
        if len(constraints) > 1:
            report.append({"severity": "WARNING", "node": target,
                           "message": "동일 목적지에 %s가 여러 개 연결되어 있습니다: %s" %
                                      (constraint_type, ", ".join(constraints))})

    _validate_uniform_scale(cmds, report)

    for meta in cmds.ls(type="network", long=True) or []:
        if not cmds.attributeQuery("moduleName", node=meta, exists=True):
            continue
        module_name = cmds.getAttr(meta + ".moduleName") or ""
        owned = cmds.listConnections(meta + ".ownedNodes", source=True,
                                     destination=False, plugs=False) or []
        outputs = _module_outputs(cmds, meta)
        for switch in (outputs.get("spaceSwitches") or {}).values():
            if isinstance(switch, dict):
                _validate_space_switch(cmds, report, module_name, switch)
        if module_name == "L_arm":
            chain = outputs.get("ikChain", ["L_shoulder_IK_JNT", "L_elbow_IK_JNT",
                                             "L_wrist_IK_JNT"])
            _validate_module_handle(cmds, report, module_name,
                                    outputs.get("ikHandle", "L_arm_IKH"), "ikRPsolver",
                                    chain, outputs.get("effector", "L_arm_EFF"), pole_vector=True)
        elif module_name == "L_leg":
            chain = outputs.get("ikChain", ["L_hip_IK_JNT", "L_knee_IK_JNT",
                                             "L_ankle_IK_JNT", "L_ball_IK_JNT",
                                             "L_toe_IK_JNT"])
            handles = outputs.get("ikHandles", {"ankle": "L_leg_IKH",
                                                  "ball": "L_ball_IKH", "toe": "L_toe_IKH"})
            effectors = outputs.get("effectors", ["L_leg_EFF", "L_ball_EFF", "L_toe_EFF"])
            effector_by_key = dict(zip(("ankle", "ball", "toe"), effectors))
            endpoints = {"ankle": (0, 2, "ikRPsolver"),
                         "ball": (2, 3, "ikSCsolver"),
                         "toe": (3, 4, "ikSCsolver")}
            for key, (start_index, end_index, solver) in endpoints.items():
                handle = handles.get(key)
                _validate_module_handle(cmds, report, module_name, handle, solver,
                                        [chain[start_index], chain[end_index]],
                                        effector_by_key.get(key), pole_vector=(key == "ankle"))
        if not owned:
            report.append({"severity": "WARNING", "node": meta,
                           "message": "module metadata에 owned node 연결이 없습니다."})
    for joint in cmds.ls(type="joint", long=True) or []:
        leaf = joint.rsplit("|", 1)[-1]
        if leaf.casefold().endswith("_env"):
            influences = skin_clusters_for_joint(cmds, joint)
            if not influences:
                report.append({"severity":"WARNING", "node":joint,
                               "message":"_ENV joint가 skinCluster influence로 연결되어 있지 않습니다."})
    try:
        cycles = cmds.cycleCheck(all=True, list=True) or []
        if isinstance(cycles, str):
            cycles = [cycles]
        for cycle in cycles:
            report.append({"severity":"ERROR", "node":"dependencyGraph",
                           "message":"DG evaluation cycle 감지: %s" % cycle})
    except (RuntimeError, TypeError) as exc:
        report.append({"severity":"INFO", "node":"dependencyGraph",
                       "message":"Cycle 검사를 수행하지 못했습니다: %s" % exc})
    skins=cmds.ls(type="skinCluster") or []
    report.append({"severity":"INFO","node":"scene","message":"읽기 전용 검사: %d DAG 노드, %d joints, %d skinClusters"%(len(nodes),len(cmds.ls(type='joint') or []),len(skins))})
    report.append({"severity": "INFO", "node": "scene",
                   "message": "Space pop 연속성과 IK/FK 포즈 매칭 정확도는 정적 검사만으로 판정할 수 없습니다."})
    return report

def analyze_existing_rig(cmds):
    """Summarize recognizable legacy rig pieces without assuming ownership."""
    roots = cmds.ls(assemblies=True, long=True) or []
    short_roots = [n.rsplit("|", 1)[-1] for n in roots]
    all_dag = cmds.ls(dag=True, long=True) or []
    short_names = [n.rsplit("|", 1)[-1] for n in all_dag]
    all_nodes = cmds.ls(long=True) or []
    root_types = {"geometry": [], "skeleton": [], "controls": [], "other": []}
    for root in roots:
        descendants = cmds.listRelatives(root, allDescendents=True, fullPath=True) or []
        types = {cmds.nodeType(node) for node in descendants}
        leaf = root.rsplit("|", 1)[-1].lower()
        control_markers = ("_ctl", "control", "placement", "offset", "pivot")
        has_control_name = any(marker in leaf for marker in control_markers)
        has_mesh = "mesh" in types
        joint_count = sum(cmds.nodeType(node) == "joint" for node in descendants)
        skeleton_name = any(marker in leaf for marker in ("skeleton", "environment", "_env"))
        if has_control_name:
            root_types["controls"].append(root)
        elif has_mesh:
            root_types["geometry"].append(root)
        elif joint_count and (skeleton_name or joint_count >= 8):
            root_types["skeleton"].append(root)
        else:
            root_types["other"].append(root)
    def resolve_paths(nodes):
        resolved = []
        for node in nodes or []:
            matches = cmds.ls(node, long=True) or []
            resolved.extend(matches or [node])
        return list(dict.fromkeys(resolved))

    skin_clusters = cmds.ls(type="skinCluster") or []
    joints = cmds.ls(type="joint", long=True) or []
    rig_root_candidates = [
        node for node in (cmds.ls(type="transform", long=True) or [])
        if node.rsplit("|", 1)[-1].rsplit(":", 1)[-1] == "CHARACTER_RIG_GRP"
    ]
    guide_message = (
        "현재 씬에서 joint를 찾지 못했습니다. joint 기반 컨트롤/IK·FK/DRV-ENV 기능을 쓰려면 기존 skeleton을 만들거나 가져온 뒤 필요한 joint를 선택하세요. 툴킷은 skeleton을 자동 생성하지 않습니다."
        if not joints else
        "joint %d개를 찾았습니다. joint 기반 기능은 각 모듈에서 요구하는 joint를 선택하고 입력 검사를 통과해야 실행할 수 있습니다." % len(joints)
    )
    guide_status = "missing" if not joints else "selection_required"
    skin_details = {}
    for skin in skin_clusters:
        skin_details[skin] = {
            "geometry": resolve_paths(cmds.skinCluster(skin, query=True, geometry=True) or []),
            "influences": resolve_paths(cmds.skinCluster(skin, query=True, influence=True) or []),
        }

    ik_handles = cmds.ls(type="ikHandle", long=True) or []
    ik_details = {}
    for handle in ik_handles:
        query_errors = []

        def incoming(attribute):
            try:
                return resolve_paths(cmds.listConnections(
                    "%s.%s" % (handle, attribute), source=True, destination=False
                ) or [])
            except Exception as exc:
                query_errors.append("%s: %s" % (attribute, exc))
                return []

        start_joints = incoming("startJoint")
        solvers = incoming("ikSolver")
        effectors = incoming("endEffector")
        end_joints = []
        for effector in effectors:
            for axis in "XYZ":
                try:
                    end_joints.extend(resolve_paths(cmds.listConnections(
                        effector + ".translate" + axis, source=True,
                        destination=False, type="joint"
                    ) or []))
                except Exception as exc:
                    query_errors.append("endEffector translate%s source: %s" % (axis, exc))
        end_joints = list(dict.fromkeys(end_joints))
        try:
            joint_chain = resolve_paths(cmds.ikHandle(
                handle, query=True, jointList=True
            ) or [])
        except Exception as exc:
            joint_chain = []
            query_errors.append("jointList: %s" % exc)
        end_joint_method = "effector_translate_connection" if end_joints else "unresolved"
        if not end_joints:
            end_joints = joint_chain[-1:] if joint_chain else []
            if end_joints:
                end_joint_method = "solver_joint_chain_fallback"
        if not end_joints:
            for effector in effectors:
                try:
                    end_joints.extend(resolve_paths(
                        cmds.listRelatives(effector, parent=True, fullPath=True) or []
                    ))
                except Exception as exc:
                    query_errors.append("endEffector parent: %s" % exc)
            if end_joints:
                end_joint_method = "effector_parent_fallback"
        ik_details[handle] = {
            "startJoints": start_joints,
            "endEffectors": effectors,
            "endJoints": list(dict.fromkeys(end_joints)),
            "solverJointChain": joint_chain,
            "endJointResolution": end_joint_method,
            "solvers": solvers,
            "poleVectorConstraints": resolve_paths(cmds.listConnections(
                handle, source=True, destination=False, type="poleVectorConstraint"
            ) or []),
            "queryErrors": query_errors,
        }

    return {
        "roots": short_roots,
        "root_paths_by_content": root_types,
        "env_joint_count": sum(n.lower().endswith("_env") for n in short_names),
        "joint_count": len(joints),
        "rig_root_candidates": rig_root_candidates,
        "joint_input_status": {
            "status": guide_status,
            "rigRootFound": len(rig_root_candidates) == 1,
            "rigRootCandidates": rig_root_candidates,
            "message": guide_message,
        },
        "skin_clusters": skin_clusters,
        "skin_cluster_details": skin_details,
        "ik_handles": ik_handles,
        "ik_handle_details": ik_details,
        "constraints": {kind: cmds.ls(type=kind, long=True) or [] for kind in (
            "pointConstraint", "orientConstraint", "parentConstraint",
            "poleVectorConstraint", "aimConstraint", "scaleConstraint",
        )},
        "legacy_controls": [n for n in short_names if n.endswith("_ctl") or n.endswith("_placement")],
        "module_nodes": [n for n in all_nodes if "IK_FK_switch" in n or "micro_" in n or "IKSpine" in n],
        "read_only": True,
    }
