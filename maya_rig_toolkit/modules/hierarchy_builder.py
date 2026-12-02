"""Create a new rig scaffold and the standard master control hierarchy."""
from maya_rig_toolkit.core.transactions import undo_chunk

GROUPS = ("CONTROLS_GRP", "SKELETON_GRP", "ENVELOPE_GRP", "SYSTEMS_GRP",
          "GEOMETRY_GRP", "SETUP_GRP")
MASTER_CONTROLS = ("M_root", "M_motion", "M_cog")
CONTROL_RADII = {"M_root": 12.0, "M_motion": 8.0, "M_cog": 6.0}


def _required_names(root):
    names = [root] + list(GROUPS)
    for base in MASTER_CONTROLS:
        names.extend((base + "_PLACEMENT_GRP", base + "_OFFSET_GRP", base + "_CTL"))
    names.extend("M_motion_%s_parentConstraint" % group.removesuffix("_GRP").lower()
                 for group in ("SKELETON_GRP", "ENVELOPE_GRP", "SYSTEMS_GRP", "GEOMETRY_GRP"))
    return names


def preview_hierarchy(cmds, root="CHARACTER_RIG_GRP"):
    conflicts = [name for name in _required_names(root) if cmds.objExists(name)]
    return {"root": root, "groups": list(GROUPS),
            "masterControls": [base + "_CTL" for base in MASTER_CONTROLS],
            "conflicts": conflicts, "canBuild": not conflicts, "dryRun": True,
            "sceneChanged": False}


def _make_control(cmds, base, parent, radius, color_index, created):
    placement = cmds.group(empty=True, name=base + "_PLACEMENT_GRP")
    created.append(placement)
    if parent:
        cmds.parent(placement, parent, absolute=True)
    offset = cmds.group(empty=True, name=base + "_OFFSET_GRP")
    created.append(offset)
    cmds.parent(offset, placement, relative=True)
    control = cmds.circle(name=base + "_CTL", normal=(0, 1, 0), radius=radius,
                          constructionHistory=False)[0]
    created.append(control)
    cmds.parent(control, offset, relative=True)
    for shape in cmds.listRelatives(control, shapes=True, fullPath=True) or []:
        cmds.setAttr(shape + ".overrideEnabled", 1)
        cmds.setAttr(shape + ".overrideColor", color_index)
    return control


def build_hierarchy(cmds, root="CHARACTER_RIG_GRP"):
    """Create a standalone standard scaffold; never adopt or alter existing nodes.

    Root combines character placement and uniform scale. Motion and COG remain
    separate animator controls; pelvis is intentionally left to the user.
    """
    preview = preview_hierarchy(cmds, root)
    if not preview["canBuild"]:
        raise RuntimeError("기존 노드 이름과 충돌해 rig scaffold를 만들 수 없습니다: " +
                           ", ".join(preview["conflicts"]))
    created = []
    try:
        with undo_chunk(cmds, "Build Rig Scaffold and Master Controls"):
            rig_root = cmds.group(empty=True, name=root)
            created.append(rig_root)
            groups = {}
            for name in GROUPS:
                groups[name] = cmds.group(empty=True, name=name, parent=rig_root)
                created.append(groups[name])

            previous = None
            controls = {}
            for base in MASTER_CONTROLS:
                color = 17 if base.startswith("M_") else 14
                controls[base] = _make_control(cmds, base, previous or groups["CONTROLS_GRP"],
                                               CONTROL_RADII[base], color, created)
                previous = controls[base]

            root_control = controls["M_root"]
            for axis in "YZ":
                plug = root_control + ".scale" + axis
                cmds.setAttr(plug, lock=False, keyable=False, channelBox=False)
                cmds.connectAttr(root_control + ".scaleX", plug, force=False)
            for base in ("M_motion", "M_cog"):
                cmds.setAttr(controls[base] + ".scale", lock=True, keyable=False, channelBox=False)
            cmds.setAttr(root_control + ".scaleX", keyable=True, channelBox=True)
            cmds.transformLimits(root_control, scaleX=(0.001, 1000.0), enableScaleX=(True, True))

            motion_control = controls["M_motion"]
            content_groups = ("SKELETON_GRP", "ENVELOPE_GRP", "SYSTEMS_GRP", "GEOMETRY_GRP")
            constraints = []
            for group in content_groups:
                suffix = group.removesuffix("_GRP").lower()
                constraint = cmds.parentConstraint(
                    motion_control, groups[group], maintainOffset=False,
                    name="M_motion_%s_parentConstraint" % suffix)[0]
                created.append(constraint)
                constraints.append(constraint)
                for axis in "XYZ":
                    cmds.connectAttr(root_control + ".scaleX", groups[group] + ".scale" + axis,
                                     force=False)

        return {"root": rig_root, "groups": groups,
                "masterControls": controls, "constraints": constraints,
                "created": created, "sceneChanged": True, "verified": True}
    except Exception:
        for node in reversed(created):
            if cmds.objExists(node):
                try:
                    cmds.delete(node)
                except Exception:
                    # Preserve the initial exception while reporting cleanup failure.
                    import traceback
                    traceback.print_exc()
        raise
