# 설명: 기존 컨트롤러로 조인트를 구동합니다. Maya 2024/2027에서 루트 조인트 선택 후 전체 실행합니다.
# arm_jnt -> arm_ctrl 규칙으로 선택과 하위 조인트를 처리합니다. 컨트롤러를 먼저 생성하세요.
# 실제 루트는 이동·회전, 나머지는 회전만 제약합니다. 기본값은 현재 포즈 차이를 유지합니다.
# 미리보기: import 후 constrain_controllers_to_joints(dry_run=True). 전체 실행은 즉시 적용합니다.
# include_descendants=False는 선택만 처리합니다. 잠금·기존 입력 연결은 건너뜁니다.
# 반환값 created/pairs/skipped로 결과 확인. Undo 활성화가 필요하며 Ctrl+Z로 일괄 취소합니다.
# 오류 전 생성한 제약은 자동 취소하지 않습니다.

"""MCA/Maya Python: select root joints and run this file.

Root joints use parentConstraint; all other joints use orientConstraint.
Default naming matches add_controller_with_y_axis.py: arm_jnt -> arm_ctrl.
Namespaces are preserved. No joint names are hardcoded.
"""

import maya.cmds as cmds


def _is_root_joint(joint):
    """A skeleton root has no joint ancestor, even through transform groups."""
    parents = cmds.listRelatives(joint, parent=True, fullPath=True) or []
    while parents:
        parent = parents[0]
        if cmds.nodeType(parent) == "joint":
            return False
        parents = cmds.listRelatives(parent, parent=True, fullPath=True) or []
    return True


def constrain_controllers_to_joints(
        joints=None, include_descendants=True, controller_suffix="_ctrl",
        joint_suffix=None, maintain_offset=True, dry_run=False):
    """Return created constraints, proposed pairs, and skipped-node reasons.

    joints=None uses selected joints (never silently processes the whole scene).
    joint_suffix=None removes the final underscore token, matching the creator.
    Set joint_suffix='_bind' for exact suffix matching, or '' to append the
    controller suffix to the full joint name. Namespaces must match.
    Existing input connections or locked channels are skipped, not overwritten.
    maintain_offset=True preserves the current pose, including Finger offsets.
    Root means no joint ancestor, not merely the first selected joint.
    report['pairs'] contains (controller, joint, constraint_type) tuples.
    """
    report = {"created": [], "pairs": [], "skipped": []}

    def skip(node, reason):
        report["skipped"].append((node, reason))
        cmds.warning("Skipped {}: {}".format(node, reason))

    roots = cmds.ls(selection=True, long=True, type="joint") if joints is None else cmds.ls(
        joints, long=True, type="joint")
    if not roots:
        cmds.warning("Select root joints or pass joints explicitly.")
        return report

    targets = set(roots)
    if include_descendants:
        for root in roots:
            targets.update(cmds.listRelatives(
                root, allDescendents=True, fullPath=True, type="joint") or [])

    # Validate all pairs before changing the scene.
    for joint in sorted(targets, key=lambda path: (path.count("|"), path)):
        is_root = _is_root_joint(joint)
        constraint_type = "parentConstraint" if is_root else "orientConstraint"
        short = joint.rsplit("|", 1)[-1]
        namespace, separator, leaf = short.rpartition(":")
        prefix = namespace + separator
        if joint_suffix is None:
            base = leaf.rsplit("_", 1)[0]
        elif joint_suffix:
            if not leaf.endswith(joint_suffix):
                skip(joint, "joint suffix does not match " + joint_suffix)
                continue
            base = leaf[:-len(joint_suffix)]
        else:
            base = leaf
        name = prefix + base + controller_suffix
        controllers = cmds.ls(":" + name, long=True, type="transform") or []
        if len(controllers) != 1:
            skip(joint, "expected one {}, found {}".format(name, len(controllers)))
            continue
        ctrl = controllers[0]
        if ctrl.startswith(joint + "|"):
            skip(joint, "controller is below the driven joint (cycle)")
            continue
        if any(cmds.lockNode(joint, query=True, lock=True) or []):
            skip(joint, "joint is locked")
            continue
        blocked = []
        for attr in (("translate", "rotate") if is_root else ("rotate",)):
            for channel in [attr] + [attr + axis for axis in "XYZ"]:
                plug = joint + "." + channel
                if (cmds.getAttr(plug, lock=True) or
                        cmds.listConnections(plug, source=True, destination=False)):
                    blocked.append(channel)
        if blocked:
            skip(joint, "locked or connected channels: " + ", ".join(blocked))
            continue
        report["pairs"].append((ctrl, joint, constraint_type))

    for ctrl, joint, constraint_type in report["pairs"]:
        print("[{}] {} -> {}".format(constraint_type, ctrl, joint))
    if dry_run or not report["pairs"]:
        print("[Controller constraints] {} pairs, {} skipped{}".format(
            len(report["pairs"]), len(report["skipped"]),
            " (preview only)" if dry_run else ""))
        return report
    if not cmds.undoInfo(query=True, state=True):
        raise RuntimeError("Enable Maya Undo before creating constraints.")

    cmds.undoInfo(openChunk=True, chunkName="ControllersDriveJoints")
    try:
        for ctrl, joint, constraint_type in report["pairs"]:
            create_constraint = (cmds.parentConstraint if constraint_type == "parentConstraint"
                                 else cmds.orientConstraint)
            report["created"].extend(create_constraint(
                ctrl, joint, maintainOffset=maintain_offset, weight=1.0))
    finally:
        # Even if Maya raises an error, completed operations remain undoable.
        cmds.undoInfo(closeChunk=True)
    print("[Controller constraints] Created {}, skipped {}. Undo: Ctrl+Z".format(
        len(report["created"]), len(report["skipped"])))
    return report


if __name__ == "__main__":
    constrain_controllers_to_joints()
