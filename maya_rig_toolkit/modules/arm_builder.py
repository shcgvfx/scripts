"""Left arm FK/IK/result module builder for explicit, unskinned guide chains."""
from maya_rig_toolkit.core.joint_chain import base_joint_name, duplicate_joint_chain, is_envelope_joint, validate_chain
from maya_rig_toolkit.core.logging_utils import logger
from maya_rig_toolkit.core.metadata import create_module_record
from maya_rig_toolkit.core.transactions import undo_chunk
from maya_rig_toolkit.modules.control_builder import build_control
from maya_rig_toolkit.modules.ik_fk_match import pole_vector_position
from maya_rig_toolkit.core.joint_utils import skin_clusters_for_joint
from maya_rig_toolkit.modules.space_switch import create_space_switch, validate_space_targets


def _leaf(node):
    return node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]


def _require_transform(cmds, node, label):
    if not cmds.objExists(node) or cmds.nodeType(node) not in ("transform", "joint"):
        raise ValueError("%s 그룹을 지정해야 합니다: %s" % (label, node))


ARM_SPACE_KEYS = ("world", "root", "upChest")


def preflight_arm(cmds, shoulder, elbow, wrist, start_attachment=None,
                  space_targets=None):
    chain = validate_chain(cmds, (shoulder, elbow, wrist), expected_count=3)
    if any(is_envelope_joint(node) for node in chain):
        raise RuntimeError("ENV chain은 직접 사용하지 않습니다. 비스킨 guide/computation chain을 지정하세요.")
    for node in chain:
        skins = skin_clusters_for_joint(cmds, node)
        if skins:
            raise RuntimeError("스킨 영향 조인트는 guide로 사용할 수 없습니다: %s (%s)" % (node, ", ".join(skins)))
    sides = {base_joint_name(node)[:2] for node in chain}
    if sides != {"L_"}:
        raise ValueError("현재 자동 생성은 L_ arm 입력만 허용합니다. R_는 명시적 mirror phase에서 지원합니다.")
    if start_attachment is not None:
        if not cmds.objExists(start_attachment) or cmds.nodeType(start_attachment) != "joint":
            raise ValueError("Arm start attachment은 존재하는 result joint여야 합니다: " + start_attachment)
        if is_envelope_joint(start_attachment) or skin_clusters_for_joint(cmds, start_attachment):
            raise RuntimeError("skin-bound ENV joint는 arm start attachment로 직접 사용할 수 없습니다.")
    spaces = validate_space_targets(cmds, space_targets, ARM_SPACE_KEYS)
    return {"inputs": list(chain), "startAttachment": start_attachment,
            "solver": "ikRPsolver", "status": "preflight_passed",
            "spaceTargets": spaces,
            "sceneChanged": False}


def _clean_owned(cmds, nodes):
    for node in reversed(nodes):
        if cmds.objExists(node):
            try:
                cmds.delete(node)
            except Exception as exc:
                logger.exception("Toolkit-owned cleanup failed for %s: %s", node, exc)


def build_arm(cmds, guides, controls_parent="CONTROLS_GRP",
              skeleton_parent="SKELETON_GRP", systems_parent="SYSTEMS_GRP",
              module="L_arm", control_size=1.0, pv_distance_multiplier=1.5,
              start_attachment=None, space_targets=None):
    """Build isolated FK, IK and result chains. Existing guides and ENV are read-only.

    Inputs are ordered shoulder, elbow, wrist guide joints. No skin influences,
    existing controls, animation keys, or source joint hierarchies are modified.
    The resulting DRV chain is returned for a separately validated ENV attachment.
    """
    preflight = preflight_arm(cmds, *guides, start_attachment=start_attachment,
                              space_targets=space_targets)
    _require_transform(cmds, controls_parent, "CONTROLS")
    _require_transform(cmds, skeleton_parent, "SKELETON")
    _require_transform(cmds, systems_parent, "SYSTEMS")
    if control_size <= 0 or pv_distance_multiplier <= 0:
        raise ValueError("control_size와 pole vector 거리는 0보다 커야 합니다.")

    names = [
        module + "_FK_CONTROLS_GRP", module + "_IK_CONTROLS_GRP", module + "_SETTINGS_GRP",
        module + "_FK_CHAIN_GRP", module + "_IK_CHAIN_GRP", module + "_DRV_CHAIN_GRP",
        module + "_IKH", module + "_EFF", module + "_poleVectorConstraint",
        module + "_IK_parentConstraint", module + "_ikFk_reverse", module + "_MODULE_META",
        module + "_FKStart_parentConstraint", module + "_IKStart_parentConstraint",
        module + "_FKChainStart_parentConstraint", module + "_IKChainStart_parentConstraint",
        module + "_DRVStart_parentConstraint", module + "_SettingsStart_parentConstraint",
    ]
    for suffix in ("_FK_JNT", "_IK_JNT", "_DRV_JNT"):
        names.extend(base_joint_name(joint) + suffix for joint in guides)
    for base in ("L_shoulder_FK", "L_elbow_FK", "L_wrist_FK", "L_arm_IK", "L_elbow_PV", "L_armSettings"):
        names.extend((base + "_CTL", base + "_PLACEMENT_GRP", base + "_OFFSET_GRP"))
    if space_targets:
        names.extend(("L_arm_IK_SPACE_GRP", "L_elbow_PV_SPACE_GRP",
                      "L_armIKSpace_parentConstraint", "L_elbowPVSpace_parentConstraint"))
        names.extend("%s_space%d_condition" % (prefix, index)
                     for prefix in ("L_armIKSpace", "L_elbowPVSpace") for index in range(3))
    names.extend(base_joint_name(joint) + "_FK_orientConstraint" for joint in guides)
    names.extend(base_joint_name(joint) + "_DRV_orientConstraint" for joint in guides)
    conflicts = [name for name in names if cmds.objExists(name)]
    if conflicts:
        raise RuntimeError("기존 노드를 덮어쓰지 않습니다. 이름 충돌: " + ", ".join(conflicts))

    created = []
    try:
        with undo_chunk(cmds, "Build L Arm Module"):
            fk_group = cmds.group(empty=True, name=module + "_FK_CONTROLS_GRP", parent=controls_parent); created.append(fk_group)
            ik_group = cmds.group(empty=True, name=module + "_IK_CONTROLS_GRP", parent=controls_parent); created.append(ik_group)
            settings_group = cmds.group(empty=True, name=module + "_SETTINGS_GRP", parent=controls_parent); created.append(settings_group)

            fk = duplicate_joint_chain(cmds, guides, "_FK_JNT", skeleton_parent, module + "_FK_CHAIN_GRP")
            created.extend(fk["created"])
            ik = duplicate_joint_chain(cmds, guides, "_IK_JNT", skeleton_parent, module + "_IK_CHAIN_GRP")
            created.extend(ik["created"])
            drv = duplicate_joint_chain(cmds, guides, "_DRV_JNT", skeleton_parent, module + "_DRV_CHAIN_GRP")
            created.extend(drv["created"])

            if start_attachment:
                attach_targets = [(fk_group, "FKStart"),
                                       (fk["container"], "FKChainStart"),
                                       (ik["container"], "IKChainStart"),
                                       (drv["container"], "DRVStart"),
                                       (settings_group, "SettingsStart")]
                if not space_targets:
                    attach_targets.append((ik_group, "IKStart"))
                for target, suffix in attach_targets:
                    constraint_name = module + "_" + suffix + "_parentConstraint"
                    constraint = cmds.parentConstraint(start_attachment, target,
                                                       maintainOffset=True,
                                                       name=constraint_name)[0]
                    created.append(constraint)

            fk_controls = []
            fk_placements = []
            for index, (joint, base) in enumerate(zip(fk["joints"], ("L_shoulder_FK", "L_elbow_FK", "L_wrist_FK"))):
                result = build_control(cmds, joint, size=control_size, color_index=6, base_name=base)
                created.extend(result["created"])
                cmds.parent(result["placement"], fk_group if index == 0 else fk_controls[-1], absolute=True)
                fk_controls.append(result["control"])
                fk_placements.append(result["placement"])
                constraint = cmds.orientConstraint(result["control"], joint, maintainOffset=True,
                                                   name=base + "_orientConstraint")[0]
                created.append(constraint)

            ik_control = build_control(cmds, ik["joints"][-1], size=control_size * 1.5,
                                       shape="cube", color_index=6, base_name="L_arm_IK",
                                       with_space=bool(space_targets))
            created.extend(ik_control["created"])
            cmds.parent(ik_control["space"] if space_targets else ik_control["placement"],
                        ik_group, absolute=True)
            pv_control = build_control(cmds, ik["joints"][1], size=control_size,
                                       color_index=6, base_name="L_elbow_PV",
                                       with_space=bool(space_targets))
            created.extend(pv_control["created"])
            cmds.parent(pv_control["space"] if space_targets else pv_control["placement"],
                        ik_group, absolute=True)
            arm_space_nodes = {}
            if space_targets:
                space_nodes = [space_targets[key] for key in ARM_SPACE_KEYS]
                for control_data, space_name in ((ik_control, "L_armIKSpace"),
                                                 (pv_control, "L_elbowPVSpace")):
                    switch_data = create_space_switch(
                        cmds, control_data["space"], space_nodes,
                        attribute="space", name=space_name, default_index=0,
                        labels=("World", "Root", "UpChest"),
                        attribute_host=control_data["control"])
                    created.extend(switch_data["createdNodes"])
                    arm_space_nodes[space_name] = switch_data
            hip = cmds.xform(ik["joints"][0], query=True, worldSpace=True, translation=True)
            knee = cmds.xform(ik["joints"][1], query=True, worldSpace=True, translation=True)
            ankle = cmds.xform(ik["joints"][2], query=True, worldSpace=True, translation=True)
            pv_position = pole_vector_position(hip, knee, ankle, pv_distance_multiplier)
            cmds.xform(pv_control["placement"], worldSpace=True, translation=pv_position)

            settings = build_control(cmds, guides[-1], size=control_size * 0.75,
                                     color_index=17, base_name="L_armSettings")
            created.extend(settings["created"])
            cmds.parent(settings["placement"], settings_group, absolute=True)
            cmds.addAttr(settings["control"], longName="ikFk", attributeType="double",
                         minValue=0.0, maxValue=1.0, defaultValue=0.0, keyable=True)

            handle, effector = cmds.ikHandle(startJoint=ik["joints"][0], endEffector=ik["joints"][-1],
                                             solver="ikRPsolver", name=module + "_IKH")
            created.append(handle)
            if effector != module + "_EFF":
                effector = cmds.rename(effector, module + "_EFF")
            created.append(effector)
            cmds.parent(handle, systems_parent, absolute=True)
            ik_constraint = cmds.parentConstraint(ik_control["control"], handle, maintainOffset=True,
                                                  name=module + "_IK_parentConstraint")[0]
            created.append(ik_constraint)
            pv_constraint = cmds.poleVectorConstraint(pv_control["control"], handle,
                                                      name=module + "_poleVectorConstraint")[0]
            created.append(pv_constraint)

            reverse = cmds.createNode("reverse", name=module + "_ikFk_reverse")
            created.append(reverse)
            cmds.connectAttr(settings["control"] + ".ikFk", reverse + ".inputX", force=False)
            for guide, fk_joint, ik_joint, drv_joint in zip(guides, fk["joints"], ik["joints"], drv["joints"]):
                base = base_joint_name(guide)
                constraint = cmds.orientConstraint(fk_joint, ik_joint, drv_joint, maintainOffset=False,
                                                   name=base + "_DRV_orientConstraint")[0]
                created.append(constraint)
                aliases = cmds.orientConstraint(constraint, query=True, weightAliasList=True) or []
                if len(aliases) != 2:
                    raise RuntimeError("IK/FK blend constraint weight alias를 확인할 수 없습니다: " + constraint)
                cmds.connectAttr(settings["control"] + ".ikFk", constraint + "." + aliases[1], force=False)
                cmds.connectAttr(reverse + ".outputX", constraint + "." + aliases[0], force=False)

            # FK visibility is the inverse of the animator's IK weight.
            cmds.connectAttr(reverse + ".outputX", fk_group + ".visibility", force=False)
            cmds.connectAttr(settings["control"] + ".ikFk", ik_group + ".visibility", force=False)
            metadata = create_module_record(
                cmds, module, "1.0.0", created,
                source_guides=list(guides),
                input_attachments={"guideChain": list(guides), "controlsParent": controls_parent,
                                   "skeletonParent": skeleton_parent, "systemsParent": systems_parent,
                                   "startAttachment": start_attachment,
                                   "spaceTargets": space_targets,
                                   "controlSize": control_size,
                                   "pvDistanceMultiplier": pv_distance_multiplier},
                output_attachments={"driverChain": drv["joints"], "ikChain": ik["joints"],
                                    "ikHandle": handle, "effector": effector,
                                    "poleVectorConstraint": pv_constraint,
                                    "poleVectorControl": pv_control["control"],
                                    "ikSpaceGroup": ik_control["space"],
                                    "pvSpaceGroup": pv_control["space"],
                                    "spaceSwitches": arm_space_nodes,
                                    "settingsControl": settings["control"]},
            )
        return {"module": module, "fkJoints": fk["joints"], "ikJoints": ik["joints"],
                "driverJoints": drv["joints"], "fkControls": fk_controls,
                "ikControl": ik_control["control"], "poleVectorControl": pv_control["control"],
                "settingsControl": settings["control"], "ikHandle": handle,
                "effector": effector, "metadata": metadata, "createdNodes": created,
                "sceneChanged": True, "envModified": False}
    except Exception:
        _clean_owned(cmds, created)
        raise
