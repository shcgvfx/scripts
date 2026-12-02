"""Maya 2027 spline spine builder with explicit advanced twist configuration."""
from maya_rig_toolkit.core.joint_chain import base_joint_name, duplicate_joint_chain, is_envelope_joint, validate_chain
from maya_rig_toolkit.core.joint_utils import skin_clusters_for_joint
from maya_rig_toolkit.core.logging_utils import logger
from maya_rig_toolkit.core.metadata import create_module_record
from maya_rig_toolkit.core.transactions import undo_chunk
from maya_rig_toolkit.modules.control_builder import build_control

# Read from Maya 2027 ikHandle.dForwardAxis / dWorldUpAxis / dWorldUpType enums.
MAYA_2027_SPLINE_FORWARD_POSITIVE_Y = 2
MAYA_2027_SPLINE_UP_CLOSEST_X = 8
MAYA_2027_SPLINE_OBJECT_ROTATION_START_END = 4


def _leaf(node):
    return node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]


def _require_transform(cmds, node, label):
    if not cmds.objExists(node) or cmds.nodeType(node) not in ("transform", "joint"):
        raise ValueError("%s 그룹이 없습니다: %s" % (label, node))


def preflight_spine(cmds, joints):
    chain = validate_chain(cmds, joints, expected_count=5)
    if any(is_envelope_joint(joint) for joint in chain):
        raise RuntimeError("ENV chain을 직접 Spline IK에 사용하지 마세요. 별도 guide와 SPL chain이 필요합니다.")
    for joint in chain:
        skins = skin_clusters_for_joint(cmds, joint)
        if skins:
            raise RuntimeError("스킨 영향 joint는 guide로 사용할 수 없습니다: %s (%s)" % (joint, ", ".join(skins)))
    tokens = [base_joint_name(joint).lower() for joint in chain]
    if "upchest" in tokens[-1]:
        raise ValueError("Spline IK 끝 joint는 chest여야 합니다. upChest는 독립 FK입니다.")
    if any(not base_joint_name(joint).startswith("M_") for joint in chain):
        raise ValueError("Spine 입력은 M_ center joint chain이어야 합니다.")
    return {"inputs": list(chain), "solver": "ikSplineSolver", "endJoint": chain[-1],
            "status": "preflight_passed", "sceneChanged": False,
            "advancedTwistEnums": {"forwardPositiveY": MAYA_2027_SPLINE_FORWARD_POSITIVE_Y,
                                   "upClosestX": MAYA_2027_SPLINE_UP_CLOSEST_X,
                                   "objectRotationStartEnd": MAYA_2027_SPLINE_OBJECT_ROTATION_START_END}}


def _cleanup(cmds, nodes):
    for node in reversed(nodes):
        if cmds.objExists(node):
            try:
                cmds.delete(node)
            except Exception as exc:
                logger.exception("Toolkit-owned cleanup failed for %s: %s", node, exc)


def _enum_labels(cmds, node, attr):
    labels = cmds.attributeQuery(attr, node=node, listEnum=True) or []
    if not labels:
        raise RuntimeError("Maya 2027 %s.%s enum 정보를 읽을 수 없습니다." % (node, attr))
    return labels[0].split(":")


def build_spine(cmds, joints, module="M_spine", controls_parent="CONTROLS_GRP",
                skeleton_parent="SKELETON_GRP", systems_parent="SYSTEMS_GRP",
                control_size=1.0, controls=None):
    """Build SPL chain, spline IK, curve drivers, controls and advanced twist.

    The input is an ordered, unskinned pelvis/spine01/spine02/spine03/chest guide
    chain. Existing source joints and ENV influences are read-only. By default
    the builder creates M_pelvis_CTL, M_spineMid_CTL, and M_chest_CTL; callers may
    provide any subset of existing controls with keys pelvis, mid, and chest.
    """
    preflight = preflight_spine(cmds, joints)
    for node, label in ((controls_parent, "CONTROLS"), (skeleton_parent, "SKELETON"),
                        (systems_parent, "SYSTEMS")):
        _require_transform(cmds, node, label)
    if control_size <= 0:
        raise ValueError("컨트롤 크기는 0보다 커야 합니다.")
    if controls is not None and not set(controls).issubset({"pelvis", "mid", "chest"}):
        raise ValueError("controls keys must be selected from pelvis, mid, chest.")

    ctl_names = {"pelvis": "M_pelvis_CTL", "mid": "M_spineMid_CTL", "chest": "M_chest_CTL"}
    source_for_control = {"pelvis": joints[0], "mid": joints[2], "chest": joints[-1]}
    provided_controls = dict(controls or {})
    owned_control_keys = set(ctl_names) - set(provided_controls)
    for key, node in provided_controls.items():
        if not cmds.objExists(node) or cmds.nodeType(node) != "transform":
            raise ValueError("%s must refer to an existing control transform: %s" % (key, node))

    names = [module + "_SPL_CHAIN_GRP", module + "_IKH", module + "_EFF", module + "_CRV",
             module + "_SYSTEM_GRP", module + "_MODULE_META",
             "M_spineBase_CVD_JNT", "M_spineMid_CVD_JNT", "M_spineChest_CVD_JNT",
             "M_spineStartUp_LOC", "M_spineEndUp_LOC",
             "M_spineBase_CVD_CLUSTER_GRP", "M_spineMid_CVD_CLUSTER_GRP", "M_spineChest_CVD_CLUSTER_GRP",
             "M_spineBase_CVD_cluster", "M_spineMid_CVD_cluster", "M_spineChest_CVD_cluster",
             "M_pelvis_SPL_parentConstraint",
             "M_spineBase_CVD_parentConstraint", "M_spineMid_CVD_parentConstraint",
             "M_spineChest_CVD_parentConstraint",
             "M_spineBase_CVD_cluster_parentConstraint", "M_spineMid_CVD_cluster_parentConstraint",
             "M_spineChest_CVD_cluster_parentConstraint"]
    names.extend(base_joint_name(joint) + "_SPL_JNT" for joint in joints)
    if owned_control_keys:
        names.append("M_spine_CONTROLS_GRP")
        for key in ctl_names:
            if key not in owned_control_keys:
                continue
            base = ctl_names[key][:-4]
            names.extend((ctl_names[key], base + "_PLACEMENT_GRP", base + "_OFFSET_GRP"))
    conflicts = [name for name in names if cmds.objExists(name)]
    if conflicts:
        raise RuntimeError("기존 노드를 덮어쓰지 않습니다. 이름 충돌: " + ", ".join(conflicts))

    old_selection = cmds.ls(selection=True, long=True) or []
    created = []
    try:
        with undo_chunk(cmds, "Build M Spine Module"):
            system_group = cmds.group(empty=True, name=module + "_SYSTEM_GRP", parent=systems_parent); created.append(system_group)
            spl = duplicate_joint_chain(cmds, joints, "_SPL_JNT", skeleton_parent, module + "_SPL_CHAIN_GRP")
            created.extend(spl["created"])

            control_nodes = dict(provided_controls)
            if owned_control_keys:
                control_group = cmds.group(empty=True, name="M_spine_CONTROLS_GRP", parent=controls_parent); created.append(control_group)
                for key in owned_control_keys:
                    base = ctl_names[key]
                    size = control_size * (1.25 if key == "chest" else 1.0)
                    result = build_control(cmds, source_for_control[key], size=size, color_index=17,
                                           base_name=base[:-4])
                    created.extend(result["created"])
                    cmds.parent(result["placement"], control_group, absolute=True)
                    control_nodes[key] = result["control"]

            driver_names = ("M_spineBase_CVD_JNT", "M_spineMid_CVD_JNT", "M_spineChest_CVD_JNT")
            driver_guides = (joints[0], joints[2], joints[-1])
            driver_joints = []
            for name, guide in zip(driver_names, driver_guides):
                driver = cmds.createNode("joint", name=name)
                created.append(driver)
                position = cmds.xform(guide, query=True, worldSpace=True, translation=True)
                cmds.xform(driver, worldSpace=True, translation=position)
                cmds.parent(driver, skeleton_parent, absolute=True)
                driver_joints.append(driver)

            for driver, control, suffix in zip(driver_joints,
                                                (control_nodes["pelvis"], control_nodes["mid"], control_nodes["chest"]),
                                                ("Base", "Mid", "Chest")):
                constraint = cmds.parentConstraint(control, driver, maintainOffset=True,
                                                   name="M_spine%s_CVD_parentConstraint" % suffix)[0]
                created.append(constraint)

            cmds.select(clear=True)
            handle, effector, curve = cmds.ikHandle(
                startJoint=spl["joints"][0], endEffector=spl["joints"][-1],
                solver="ikSplineSolver", createCurve=True, numSpans=len(spl["joints"]) - 1,
                name=module + "_IKH")
            created.extend((handle, effector, curve))
            if effector != module + "_EFF":
                new_effector = cmds.rename(effector, module + "_EFF")
                created[created.index(effector)] = new_effector
                effector = new_effector
            if curve != module + "_CRV":
                new_curve = cmds.rename(curve, module + "_CRV")
                created[created.index(curve)] = new_curve
                curve = new_curve
            cmds.parent(handle, system_group, absolute=True)
            cmds.parent(curve, system_group, absolute=True)

            if not all(cmds.attributeQuery(attr, node=handle, exists=True)
                       for attr in ("dForwardAxis", "dWorldUpAxis", "dWorldUpType", "dTwistControlEnable",
                                    "dWorldUpVector", "dWorldUpVectorEnd", "dWorldUpMatrix", "dWorldUpMatrixEnd")):
                raise RuntimeError("현재 Maya ikHandle 노드에 advanced twist 속성이 모두 없습니다.")
            forward_labels = _enum_labels(cmds, handle, "dForwardAxis")
            up_labels = _enum_labels(cmds, handle, "dWorldUpAxis")
            type_labels = _enum_labels(cmds, handle, "dWorldUpType")
            if (forward_labels[MAYA_2027_SPLINE_FORWARD_POSITIVE_Y] != "Positive Y" or
                    up_labels[MAYA_2027_SPLINE_UP_CLOSEST_X] != "Closest X" or
                    type_labels[MAYA_2027_SPLINE_OBJECT_ROTATION_START_END] != "Object Rotation Up (Start/End)"):
                raise RuntimeError("Maya advanced twist enum 구성이 확인된 Maya 2027 값과 다릅니다.")
            cmds.setAttr(handle + ".dTwistControlEnable", 1)
            cmds.setAttr(handle + ".dForwardAxis", MAYA_2027_SPLINE_FORWARD_POSITIVE_Y)
            cmds.setAttr(handle + ".dWorldUpAxis", MAYA_2027_SPLINE_UP_CLOSEST_X)
            cmds.setAttr(handle + ".dWorldUpType", MAYA_2027_SPLINE_OBJECT_ROTATION_START_END)
            cmds.setAttr(handle + ".dWorldUpVector", 1.0, 0.0, 0.0, type="double3")
            cmds.setAttr(handle + ".dWorldUpVectorEnd", 1.0, 0.0, 0.0, type="double3")

            start_up = cmds.spaceLocator(name="M_spineStartUp_LOC")[0]; created.append(start_up)
            end_up = cmds.spaceLocator(name="M_spineEndUp_LOC")[0]; created.append(end_up)
            for loc, control_key, constraint_name in (
                    (start_up, "pelvis", "M_spineStartUp_parentConstraint"),
                    (end_up, "chest", "M_spineEndUp_parentConstraint")):
                matrix = cmds.xform(control_nodes[control_key], query=True, worldSpace=True, matrix=True)
                cmds.xform(loc, worldSpace=True, matrix=matrix)
                cmds.parent(loc, system_group, absolute=True)
                constraint = cmds.parentConstraint(control_nodes[control_key], loc,
                                                   maintainOffset=True, name=constraint_name)[0]
                created.append(constraint)
            cmds.connectAttr(start_up + ".worldMatrix[0]", handle + ".dWorldUpMatrix", force=False)
            cmds.connectAttr(end_up + ".worldMatrix[0]", handle + ".dWorldUpMatrixEnd", force=False)

            root_constraint = cmds.parentConstraint(control_nodes["pelvis"], spl["joints"][0],
                                                    maintainOffset=True, name="M_pelvis_SPL_parentConstraint")[0]
            created.append(root_constraint)

            curve_shape = (cmds.listRelatives(curve, shapes=True, fullPath=True, type="nurbsCurve") or [None])[0]
            if not curve_shape:
                raise RuntimeError("자동 생성된 Spline IK curve shape를 찾지 못했습니다.")
            cv_count = cmds.getAttr(curve_shape + ".controlPoints", size=True)
            if cv_count < 6:
                raise RuntimeError("Spline IK curve에 필요한 CV가 부족합니다: %d" % cv_count)
            ranges = ((0, max(1, cv_count // 3 - 1)),
                      (cv_count // 3, max(cv_count // 3, (2 * cv_count) // 3 - 1)),
                      ((2 * cv_count) // 3, cv_count - 1))
            for (driver, suffix, cv_range) in zip(driver_joints, ("Base", "Mid", "Chest"), ranges):
                start_index, end_index = cv_range
                cluster, cluster_handle = cmds.cluster(
                    "%s.cv[%d:%d]" % (curve, start_index, end_index),
                    name="M_spine%s_CVD_cluster" % suffix,
                    bindState=True)
                created.extend((cluster, cluster_handle))
                old_handle = cluster_handle
                cluster_handle = cmds.rename(old_handle, "M_spine%s_CVD_CLUSTER_GRP" % suffix)
                created[created.index(old_handle)] = cluster_handle
                current_cluster = (cmds.listConnections(cluster_handle, type="cluster") or [None])[0]
                if not current_cluster:
                    raise RuntimeError("Cluster deformer 노드를 찾을 수 없습니다: " + cluster_handle)
                if current_cluster != cluster:
                    renamed_cluster = cmds.rename(current_cluster, "M_spine%s_CVD_cluster" % suffix)
                    created[created.index(cluster)] = renamed_cluster
                    cluster = renamed_cluster
                cluster_constraint = cmds.parentConstraint(
                    driver, cluster_handle, maintainOffset=True,
                    name="M_spine%s_CVD_cluster_parentConstraint" % suffix)[0]
                created.append(cluster_constraint)

            # Shape nodes own curve/cluster geometry plugs used by the solver.
            # Register them so rebuild validation distinguishes internal DG
            # edges from undeclared user connections.
            for dag_node in list(created):
                if not cmds.objExists(dag_node) or not cmds.objectType(dag_node, isAType="dagNode"):
                    continue
                for shape in cmds.listRelatives(dag_node, shapes=True, fullPath=True) or []:
                    if shape not in created:
                        created.append(shape)

            metadata = create_module_record(
                cmds, module, "1.0.0", created,
                source_guides=list(joints),
                input_attachments={"guides": list(joints), "controls": control_nodes,
                                   "controlsParent": controls_parent, "skeletonParent": skeleton_parent,
                                   "systemsParent": systems_parent, "controlSize": control_size},
                output_attachments={"splineJoints": spl["joints"], "ikHandle": handle,
                                    "curve": curve, "curveDriverJoints": driver_joints,
                                    "upObjects": [start_up, end_up]},
            )
        return {"module": module, "splineJoints": spl["joints"], "ikHandle": handle,
                "effector": effector, "curve": curve, "curveDriverJoints": driver_joints,
                "controls": control_nodes, "upObjects": [start_up, end_up],
                "metadata": metadata, "createdNodes": created,
                "advancedTwist": {"forwardAxis": "Positive Y", "upAxis": "Closest X",
                                  "upType": "Object Rotation Up (Start/End)"},
                "sceneChanged": True, "endJoint": spl["joints"][-1]}
    except Exception:
        _cleanup(cmds, created)
        raise
    finally:
        valid_selection = [node for node in old_selection if cmds.objExists(node)]
        if valid_selection:
            cmds.select(valid_selection, replace=True)
        else:
            cmds.select(clear=True)
