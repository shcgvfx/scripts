"""Left leg FK/IK/result builder with three reverse-foot IK branches."""
from maya_rig_toolkit.core.joint_chain import base_joint_name, duplicate_joint_chain, is_envelope_joint, validate_chain
from maya_rig_toolkit.core.joint_utils import skin_clusters_for_joint
from maya_rig_toolkit.core.logging_utils import logger
from maya_rig_toolkit.core.metadata import create_module_record
from maya_rig_toolkit.core.transactions import undo_chunk
from maya_rig_toolkit.modules.control_builder import build_control
from maya_rig_toolkit.modules.ik_fk_match import pole_vector_position
from maya_rig_toolkit.modules.reverse_foot import (
    create_reverse_foot_pivots, validate_bank_signs, validate_pivot_positions,
)
from maya_rig_toolkit.modules.space_switch import create_space_switch, validate_space_targets


def _leaf(node):
    return node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]


def _require_transform(cmds, node, label):
    if not cmds.objExists(node) or cmds.nodeType(node) not in ("transform", "joint"):
        raise ValueError("%s 그룹이 없습니다: %s" % (label, node))


def _cleanup(cmds, nodes):
    for node in reversed(nodes):
        if cmds.objExists(node):
            try:
                cmds.delete(node)
            except Exception as exc:
                logger.exception("Toolkit-owned cleanup failed for %s: %s", node, exc)


LEG_SPACE_KEYS = ("world", "root", "pelvis")


def preflight_leg(cmds, hip, knee, ankle, ball, toe, pivot_positions=None,
                  bank_signs=None, space_targets=None):
    chain = validate_chain(cmds, (hip, knee, ankle, ball, toe), expected_count=5)
    if any(is_envelope_joint(node) for node in chain):
        raise RuntimeError("ENV chain은 직접 사용하지 않습니다. 비스킨 guide/computation chain을 지정하세요.")
    for node in chain:
        skins = skin_clusters_for_joint(cmds, node)
        if skins:
            raise RuntimeError("스킨 영향 joint는 guide로 사용할 수 없습니다: %s (%s)" % (node, ", ".join(skins)))
    if any(not base_joint_name(node).startswith("L_") for node in chain):
        raise ValueError("현재 자동 생성은 L_ leg 입력만 허용합니다.")
    if pivot_positions is None:
        raise ValueError("heel/outBank/inBank 등 foot pivot world position을 명시하세요.")
    validate_bank_signs(bank_signs)
    spaces = validate_space_targets(cmds, space_targets, LEG_SPACE_KEYS)
    return {"inputs": list(chain), "solvers": ["ikRPsolver", "ikSCsolver", "ikSCsolver"],
            "pivotPositions": validate_pivot_positions(pivot_positions),
            "bankSigns": dict(bank_signs), "spaceTargets": spaces,
            "sceneChanged": False}


def _add_numeric_attr(cmds, node, name, default=0.0, minimum=None, maximum=None):
    kwargs = {"longName": name, "attributeType": "double", "defaultValue": default, "keyable": True}
    if minimum is not None: kwargs["minValue"] = minimum
    if maximum is not None: kwargs["maxValue"] = maximum
    cmds.addAttr(node, **kwargs)


def _pivot_axis(pivot_axes, key):
    axis = pivot_axes[key].upper()
    if axis not in ("X", "Y", "Z"):
        raise ValueError("pivot_axes[%s]는 X/Y/Z 중 하나여야 합니다." % key)
    return axis


def _add_plug_sum(cmds, name, sources, created):
    node = cmds.createNode("plusMinusAverage", name=name)
    created.append(node)
    for index, source in enumerate(sources):
        cmds.connectAttr(source, "%s.input1D[%d]" % (node, index), force=False)
    return node


def build_leg(cmds, guides, controls_parent="CONTROLS_GRP", skeleton_parent="SKELETON_GRP",
              systems_parent="SYSTEMS_GRP", module="L_leg", control_size=1.0,
              pivot_positions=None, bank_signs=None,
              pivot_axes=None, pv_distance_multiplier=1.5, roll_break_angle=45.0,
              space_targets=None):
    """Build isolated FK, IK, DRV chains and a three-branch reverse foot.

    Guides are hip, knee, ankle, ball, toe in direct hierarchy order. Inputs must
    be unskinned; foot pivot positions and measured inside/outside bank signs are
    explicit inputs. No ENV/skinCluster, geometry, or guide hierarchy is modified.
    """
    if len(guides) != 5:
        raise ValueError("다리 입력은 hip/knee/ankle/ball/toe 5개 joint여야 합니다.")
    preflight = preflight_leg(cmds, *guides, pivot_positions=pivot_positions,
                              bank_signs=bank_signs, space_targets=space_targets)
    for node, label in ((controls_parent, "CONTROLS"), (skeleton_parent, "SKELETON"),
                        (systems_parent, "SYSTEMS")):
        _require_transform(cmds, node, label)
    if control_size <= 0 or pv_distance_multiplier <= 0 or roll_break_angle <= 0:
        raise ValueError("control size, PV 거리, roll break 각도는 0보다 커야 합니다.")
    bank_signs = validate_bank_signs(bank_signs)
    pivot_positions = validate_pivot_positions(pivot_positions)
    if pivot_axes is None:
        pivot_axes = {"roll": "X", "bank": "Z", "twist": "Y"}
    if set(pivot_axes) != {"roll", "bank", "twist"}:
        raise ValueError("pivot_axes는 roll/bank/twist 축을 모두 가져야 합니다.")
    roll_axis, bank_axis, twist_axis = (_pivot_axis(pivot_axes, key) for key in ("roll", "bank", "twist"))

    names = [module + "_FK_CONTROLS_GRP", module + "_IK_CONTROLS_GRP", module + "_SETTINGS_GRP",
             module + "_FK_CHAIN_GRP", module + "_IK_CHAIN_GRP", module + "_DRV_CHAIN_GRP",
             "L_REVERSE_FOOT_GRP", module + "_IKH", module + "_EFF", "L_ball_IKH", "L_ball_EFF",
             "L_toe_IKH", "L_toe_EFF", "L_leg_poleVectorConstraint", "L_leg_IK_parentConstraint",
             "L_leg_ikFk_reverse", "L_leg_ballRoll_plusMinusAverage",
             "L_leg_heelRoll_plusMinusAverage", "L_leg_toeRoll_plusMinusAverage",
             "L_leg_footRoll_toeSubtract", "L_leg_footRoll_ballClamp",
             "L_leg_footRoll_toeClamp", "L_leg_footRoll_heelClamp",
             "L_leg_inBank_multiplyDivide", "L_leg_outBank_multiplyDivide", module + "_MODULE_META"]
    names.extend("L_" + key + "Pivot_GRP" for key in ("heel", "outBank", "inBank", "toe", "ball", "ankle"))
    names.extend(base_joint_name(joint) + suffix for suffix in ("_FK_JNT", "_IK_JNT", "_DRV_JNT") for joint in guides)
    names.extend(base + suffix for base in ("L_hip_FK", "L_knee_FK", "L_ankle_FK", "L_ball_FK", "L_toe_FK",
                                             "L_leg_IK", "L_knee_PV", "L_legSettings")
                 for suffix in ("_CTL", "_PLACEMENT_GRP", "_OFFSET_GRP"))
    if space_targets:
        names.extend(("L_leg_IK_SPACE_GRP", "L_knee_PV_SPACE_GRP",
                      "L_legIKSpace_parentConstraint", "L_kneePVSpace_parentConstraint"))
        names.extend("%s_space%d_condition" % (prefix, index)
                     for prefix in ("L_legIKSpace", "L_kneePVSpace") for index in range(3))
        names.extend(("L_leg_FKControlsStart_parentConstraint",
                      "L_leg_FKChainStart_parentConstraint",
                      "L_leg_IKChainStart_parentConstraint",
                      "L_leg_DRVStart_parentConstraint",
                      "L_leg_SettingsStart_parentConstraint"))
    names.extend(base_joint_name(joint) + suffix + "_orientConstraint" for joint in guides for suffix in ("_FK", "_DRV"))
    conflicts = [name for name in names if cmds.objExists(name)]
    if conflicts:
        raise RuntimeError("기존 노드를 덮어쓰지 않습니다. 이름 충돌: " + ", ".join(conflicts))

    old_selection = cmds.ls(selection=True, long=True) or []
    created = []
    try:
        with undo_chunk(cmds, "Build L Leg Module"):
            fk_group = cmds.group(empty=True, name=module + "_FK_CONTROLS_GRP", parent=controls_parent); created.append(fk_group)
            ik_group = cmds.group(empty=True, name=module + "_IK_CONTROLS_GRP", parent=controls_parent); created.append(ik_group)
            settings_group = cmds.group(empty=True, name=module + "_SETTINGS_GRP", parent=controls_parent); created.append(settings_group)
            fk = duplicate_joint_chain(cmds, guides, "_FK_JNT", skeleton_parent, module + "_FK_CHAIN_GRP"); created.extend(fk["created"])
            ik = duplicate_joint_chain(cmds, guides, "_IK_JNT", skeleton_parent, module + "_IK_CHAIN_GRP"); created.extend(ik["created"])
            drv = duplicate_joint_chain(cmds, guides, "_DRV_JNT", skeleton_parent, module + "_DRV_CHAIN_GRP"); created.extend(drv["created"])

            if space_targets:
                pelvis_target = space_targets["pelvis"]
                for target, suffix in ((fk_group, "FKControlsStart"),
                                       (fk["container"], "FKChainStart"),
                                       (ik["container"], "IKChainStart"),
                                       (drv["container"], "DRVStart"),
                                       (settings_group, "SettingsStart")):
                    constraint = cmds.parentConstraint(
                        pelvis_target, target, maintainOffset=True,
                        name="L_leg_%s_parentConstraint" % suffix)[0]
                    created.append(constraint)

            fk_controls = []
            for index, (joint, name) in enumerate(zip(fk["joints"],
                    ("L_hip_FK", "L_knee_FK", "L_ankle_FK", "L_ball_FK", "L_toe_FK"))):
                control = build_control(cmds, joint, size=control_size, color_index=6, base_name=name)
                created.extend(control["created"])
                cmds.parent(control["placement"], fk_group if index == 0 else fk_controls[-1], absolute=True)
                fk_controls.append(control["control"])
                constraint = cmds.orientConstraint(control["control"], joint, maintainOffset=True,
                                                   name=name + "_orientConstraint")[0]
                created.append(constraint)

            ik_control = build_control(cmds, ik["joints"][2], size=control_size * 1.5,
                                       shape="cube", color_index=6, base_name="L_leg_IK",
                                       with_space=bool(space_targets))
            created.extend(ik_control["created"])
            cmds.parent(ik_control["space"] if space_targets else ik_control["placement"],
                        ik_group, absolute=True)
            pv_control = build_control(cmds, ik["joints"][1], size=control_size,
                                       color_index=6, base_name="L_knee_PV",
                                       with_space=bool(space_targets))
            created.extend(pv_control["created"])
            cmds.parent(pv_control["space"] if space_targets else pv_control["placement"],
                        ik_group, absolute=True)
            leg_space_nodes = {}
            if space_targets:
                space_nodes = [space_targets[key] for key in LEG_SPACE_KEYS]
                for control_data, space_name in ((ik_control, "L_legIKSpace"),
                                                 (pv_control, "L_kneePVSpace")):
                    switch_data = create_space_switch(
                        cmds, control_data["space"], space_nodes,
                        attribute="space", name=space_name, default_index=0,
                        labels=("World", "Root", "Pelvis"),
                        attribute_host=control_data["control"])
                    created.extend(switch_data["createdNodes"])
                    leg_space_nodes[space_name] = switch_data
            positions = [cmds.xform(joint, query=True, worldSpace=True, translation=True) for joint in ik["joints"]]
            pv = pole_vector_position(positions[0], positions[1], positions[2], pv_distance_multiplier)
            cmds.xform(pv_control["placement"], worldSpace=True, translation=pv)

            settings = build_control(cmds, guides[-1], size=control_size * 0.75,
                                     color_index=17, base_name="L_legSettings")
            created.extend(settings["created"])
            cmds.parent(settings["placement"], settings_group, absolute=True)
            _add_numeric_attr(cmds, settings["control"], "ikFk", 0.0, 0.0, 1.0)

            for attr in ("footRoll", "heelRoll", "ballRoll", "toeRoll", "toeTwist", "footBank"):
                _add_numeric_attr(cmds, ik_control["control"], attr, 0.0)
            pivot_matrix = cmds.xform(ik["joints"][2], query=True, worldSpace=True, matrix=True)
            reverse_foot = create_reverse_foot_pivots(
                cmds, "L", systems_parent, pivot_positions, pivot_matrix, module_prefix="L")
            created.extend(reverse_foot["created"])
            root_constraint = cmds.parentConstraint(ik_control["control"], reverse_foot["root"],
                                                    maintainOffset=True, name="L_leg_IK_parentConstraint")[0]
            created.append(root_constraint)

            handle_names = (("L_leg_IKH", "L_leg_EFF", ik["joints"][0], ik["joints"][2], "ikRPsolver", "ankle"),
                            ("L_ball_IKH", "L_ball_EFF", ik["joints"][2], ik["joints"][3], "ikSCsolver", "ball"),
                            ("L_toe_IKH", "L_toe_EFF", ik["joints"][3], ik["joints"][4], "ikSCsolver", "toe"))
            handles = {}
            for handle_name, effector_name, start_joint, end_joint, solver, pivot in handle_names:
                handle, effector = cmds.ikHandle(startJoint=start_joint, endEffector=end_joint,
                                                 solver=solver, name=handle_name)
                created.append(handle)
                if effector != effector_name:
                    effector = cmds.rename(effector, effector_name)
                created.append(effector)
                handle = cmds.parent(handle, reverse_foot["pivots"][pivot], absolute=True)[0]
                handles[pivot] = handle
            pv_constraint = cmds.poleVectorConstraint(pv_control["control"], handles["ankle"],
                                                      name="L_leg_poleVectorConstraint")[0]
            created.append(pv_constraint)

            ball_clamp = cmds.createNode("clamp", name="L_leg_footRoll_ballClamp"); created.append(ball_clamp)
            cmds.setAttr(ball_clamp + ".minR", 0.0)
            cmds.setAttr(ball_clamp + ".maxR", float(roll_break_angle))
            cmds.connectAttr(ik_control["control"] + ".footRoll", ball_clamp + ".inputR", force=False)
            heel_clamp = cmds.createNode("clamp", name="L_leg_footRoll_heelClamp"); created.append(heel_clamp)
            cmds.setAttr(heel_clamp + ".minR", -10000.0)
            cmds.setAttr(heel_clamp + ".maxR", 0.0)
            cmds.connectAttr(ik_control["control"] + ".footRoll", heel_clamp + ".inputR", force=False)
            toe_subtract = cmds.createNode("plusMinusAverage", name="L_leg_footRoll_toeSubtract"); created.append(toe_subtract)
            cmds.connectAttr(ik_control["control"] + ".footRoll", toe_subtract + ".input1D[0]", force=False)
            cmds.setAttr(toe_subtract + ".input1D[1]", -float(roll_break_angle))
            toe_clamp = cmds.createNode("clamp", name="L_leg_footRoll_toeClamp"); created.append(toe_clamp)
            cmds.setAttr(toe_clamp + ".minR", 0.0)
            cmds.setAttr(toe_clamp + ".maxR", 10000.0)
            cmds.connectAttr(toe_subtract + ".output1D", toe_clamp + ".inputR", force=False)
            ball_add = _add_plug_sum(cmds, "L_leg_ballRoll_plusMinusAverage",
                                     (ball_clamp + ".outputR", ik_control["control"] + ".ballRoll"), created)
            heel_add = _add_plug_sum(cmds, "L_leg_heelRoll_plusMinusAverage",
                                     (heel_clamp + ".outputR", ik_control["control"] + ".heelRoll"), created)
            toe_add = _add_plug_sum(cmds, "L_leg_toeRoll_plusMinusAverage",
                                    (toe_clamp + ".outputR", ik_control["control"] + ".toeRoll"), created)
            cmds.connectAttr(ball_add + ".output1D", reverse_foot["pivots"]["ball"] + ".rotate" + roll_axis, force=False)
            cmds.connectAttr(heel_add + ".output1D", reverse_foot["pivots"]["heel"] + ".rotate" + roll_axis, force=False)
            cmds.connectAttr(toe_add + ".output1D", reverse_foot["pivots"]["toe"] + ".rotate" + roll_axis, force=False)
            cmds.connectAttr(ik_control["control"] + ".toeTwist", reverse_foot["pivots"]["toe"] + ".rotate" + twist_axis, force=False)
            for key, pivot_key, sign, node_name in (
                    ("inside", "inBank", bank_signs["inside"], "L_leg_inBank_multiplyDivide"),
                    ("outside", "outBank", bank_signs["outside"], "L_leg_outBank_multiplyDivide")):
                multiply = cmds.createNode("multiplyDivide", name=node_name); created.append(multiply)
                cmds.setAttr(multiply + ".input2X", float(sign))
                cmds.connectAttr(ik_control["control"] + ".footBank", multiply + ".input1X", force=False)
                cmds.connectAttr(multiply + ".outputX", reverse_foot["pivots"][pivot_key] + ".rotate" + bank_axis, force=False)

            reverse = cmds.createNode("reverse", name="L_leg_ikFk_reverse"); created.append(reverse)
            cmds.connectAttr(settings["control"] + ".ikFk", reverse + ".inputX", force=False)
            for guide, fk_joint, ik_joint, drv_joint in zip(guides, fk["joints"], ik["joints"], drv["joints"]):
                base = base_joint_name(guide)
                constraint = cmds.orientConstraint(fk_joint, ik_joint, drv_joint, maintainOffset=False,
                                                   name=base + "_DRV_orientConstraint")[0]
                created.append(constraint)
                aliases = cmds.orientConstraint(constraint, query=True, weightAliasList=True) or []
                if len(aliases) != 2:
                    raise RuntimeError("IK/FK blend target weight를 읽을 수 없습니다: " + constraint)
                cmds.connectAttr(settings["control"] + ".ikFk", constraint + "." + aliases[1], force=False)
                cmds.connectAttr(reverse + ".outputX", constraint + "." + aliases[0], force=False)
            cmds.connectAttr(reverse + ".outputX", fk_group + ".visibility", force=False)
            cmds.connectAttr(settings["control"] + ".ikFk", ik_group + ".visibility", force=False)

            metadata = create_module_record(
                cmds, module, "1.0.0", created,
                source_guides=list(guides),
                input_attachments={"guideChain": list(guides), "pivotPositions": pivot_positions,
                                   "bankSigns": bank_signs, "pivotAxes": pivot_axes,
                                   "controlsParent": controls_parent, "skeletonParent": skeleton_parent,
                                   "systemsParent": systems_parent, "controlSize": control_size,
                                   "pvDistanceMultiplier": pv_distance_multiplier,
                                   "rollBreakAngle": roll_break_angle,
                                   "spaceTargets": space_targets},
                output_attachments={"driverChain": drv["joints"], "ikChain": ik["joints"],
                                    "ikHandles": handles,
                                    "effectors": ["L_leg_EFF", "L_ball_EFF", "L_toe_EFF"],
                                    "poleVectorConstraint": pv_constraint,
                                    "reverseFootRoot": reverse_foot["root"], "ikControl": ik_control["control"],
                                    "ikSpaceGroup": ik_control["space"],
                                    "pvSpaceGroup": pv_control["space"],
                                    "spaceSwitches": leg_space_nodes,
                                    "pvControl": pv_control["control"], "settingsControl": settings["control"]},
            )
        return {"module": module, "fkJoints": fk["joints"], "ikJoints": ik["joints"],
                "driverJoints": drv["joints"], "fkControls": fk_controls,
                "ikControl": ik_control["control"], "pvControl": pv_control["control"],
                "settingsControl": settings["control"], "ikHandles": handles,
                "effectors": ["L_leg_EFF", "L_ball_EFF", "L_toe_EFF"],
                "reverseFoot": reverse_foot, "metadata": metadata, "createdNodes": created,
                "bankSigns": bank_signs, "pivotAxes": dict(pivot_axes),
                "rollBreakAngle": float(roll_break_angle),
                "sceneChanged": True, "envModified": False}
    except Exception:
        _cleanup(cmds, created)
        raise
    finally:
        valid_selection = [node for node in old_selection if cmds.objExists(node)]
        if valid_selection:
            cmds.select(valid_selection, replace=True)
        else:
            cmds.select(clear=True)
