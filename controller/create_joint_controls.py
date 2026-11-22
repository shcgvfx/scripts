"""Dialog for creating controller hierarchies for selected Maya joints."""

from pathlib import Path
import runpy

from maya import cmds


# Dialog defaults. The user can change these before creating controllers.
CONTROL_SHAPE = "lollypop"

# Rotation and size defaults exposed in the dialog.
APPLY_X_90 = True
ROTATE_AXIS = "X"
ROTATE_ANGLE = 90.0
CONTROL_SIZE = 1.0

# When enabled, each placement group is parented beneath the joint's current
# parent, preserving the joint hierarchy while keeping the control offset.
FOLLOW_JOINT_HIERARCHY = True

WINDOW_NAME = "mcaCreateJointControlsWindow"

PRESET_FILES = {
    "lollypop": "LollyPop.py",
    "movement": "MoveControl.py",
}
SHAPE_ALIASES = {
    "lolly_pop": "lollypop",
    "lollipop": "lollypop",
    "movecontrol": "movement",
}


def _preset_path(filename):
    """Find a Curve Recreator preset in Maya's user scripts folders."""
    user_app_dir = Path(cmds.internalVar(userAppDir=True))
    candidates = [
        user_app_dir / "scripts" / "curveRecreator" / "Curves" / filename,
        user_app_dir / "2024" / "scripts" / "curveRecreator" / "Curves" / filename,
        user_app_dir / "2027" / "scripts" / "curveRecreator" / "Curves" / filename,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    searched = "\n".join(str(path) for path in candidates)
    raise FileNotFoundError(
        "Curve Recreator preset {!r} was not found. Searched:\n{}".format(
            filename, searched
        )
    )


def _create_curve(shape, name):
    """Create one transform with the requested curve shape."""
    shape = SHAPE_ALIASES.get(shape.lower().strip(), shape.lower().strip())
    if shape == "circle":
        return cmds.circle(
            name=name,
            normal=(0, 1, 0),
            radius=1.0,
            constructionHistory=False,
        )[0]

    if shape not in PRESET_FILES:
        raise ValueError(
            "Unsupported CONTROL_SHAPE {!r}. Choose one of: {}".format(
                shape, ", ".join(("circle",) + tuple(PRESET_FILES))
            )
        )

    before = set(cmds.ls(type="transform", long=True) or [])
    namespace = runpy.run_path(str(_preset_path(PRESET_FILES[shape])))

    # LollyPop.py returns its transform as `controller`; MoveControl.py stores
    # the final combined transform as the first item in its `list` variable.
    result = namespace.get("controller")
    preset_list = namespace.get("list")
    if not result and isinstance(preset_list, list) and preset_list:
        result = preset_list[0]

    if not result or not cmds.objExists(result):
        selected = cmds.ls(selection=True, type="transform", long=True) or []
        created = [
            node for node in (cmds.ls(type="transform", long=True) or [])
            if node not in before
        ]
        result = next((node for node in selected if node in created), None)
        if result is None and len(created) == 1:
            result = created[0]

    if not result or not cmds.objExists(result):
        raise RuntimeError(
            "Preset {!r} did not leave a controller transform.".format(shape)
        )
    return cmds.rename(result, name)


def create_joint_controls(
    control_shape=CONTROL_SHAPE,
    apply_x_90=APPLY_X_90,
    follow_joint_hierarchy=FOLLOW_JOINT_HIERARCHY,
    rotate_axis=ROTATE_AXIS,
    rotate_angle=ROTATE_ANGLE,
    control_size=CONTROL_SIZE,
):
    """Create separate control hierarchies for selected joints.

    With hierarchy following enabled, mirror the joint chain from its highest
    joint ancestor. Unselected ancestors get follow groups; selected joints get
    placement > offset > control groups. With it disabled, each selected joint
    gets an independent hierarchy rooted at world.
    """
    joints = cmds.ls(selection=True, type="joint", long=True) or []
    if not joints:
        cmds.warning("Select one or more joints before running this script.")
        return []

    shape = control_shape.lower().strip()
    shape = SHAPE_ALIASES.get(shape, shape)
    if shape != "circle" and shape not in PRESET_FILES:
        raise ValueError(
            "Unsupported control shape {!r}. Choose: circle, lollypop, movement.".format(
                control_shape
            )
        )
    if shape in PRESET_FILES:
        _preset_path(PRESET_FILES[shape])
    axis = rotate_axis.upper().strip()
    if axis not in ("X", "Y", "Z"):
        raise ValueError("Rotation axis must be X, Y, or Z.")
    angle = float(rotate_angle)
    size = float(control_size)
    if size <= 0:
        raise ValueError("Control size must be greater than zero.")

    def joint_chain(joint):
        chain = [joint]
        current = joint
        while True:
            parents = cmds.listRelatives(current, parent=True, fullPath=True) or []
            if not parents or cmds.nodeType(parents[0]) != "joint":
                break
            current = parents[0]
            chain.append(current)
        chain.reverse()
        return chain

    def add_control(joint, parent_group=None):
        joint_name = joint.rsplit("|", 1)[-1]
        base_name = joint_name.replace("_jnt", "")
        ctrl_name = base_name + "_ctl"
        placement_name = base_name + "_placement"
        offset_name = base_name + "_offset"

        ctrl = _create_curve(shape, ctrl_name)
        if apply_x_90 and angle != 0:
            rotation = {
                "X": (angle, 0, 0),
                "Y": (0, angle, 0),
                "Z": (0, 0, angle),
            }[axis]
            cmds.rotate(*rotation, ctrl, relative=True, objectSpace=True)
            cmds.makeIdentity(
                ctrl,
                apply=True,
                translate=False,
                rotate=True,
                scale=False,
                normal=False,
            )
        if size != 1.0:
            cmds.scale(size, size, size, ctrl, relative=True, objectSpace=True)
            cmds.makeIdentity(
                ctrl,
                apply=True,
                translate=False,
                rotate=False,
                scale=True,
                normal=False,
            )

        placement = cmds.createNode("transform", name=placement_name)
        if parent_group:
            placement = cmds.parent(placement, parent_group)[0]
        ctrl = cmds.parent(ctrl, placement)[0]
        cmds.matchTransform(placement, joint)

        offset = cmds.createNode("transform", name=offset_name)
        cmds.matchTransform(offset, ctrl)
        offset = cmds.parent(offset, placement)[0]
        ctrl = cmds.parent(ctrl, offset)[0]

        # Reset the offset's local channels while retaining the hierarchy.
        cmds.setAttr(offset + ".translate", 0, 0, 0, type="double3")
        cmds.setAttr(offset + ".rotate", 0, 0, 0, type="double3")
        cmds.setAttr(offset + ".scale", 1, 1, 1, type="double3")
        return placement, ctrl

    created_hierarchies = []
    if follow_joint_hierarchy:
        selected = set(joints)
        required_chain = []
        included = set()
        for joint in joints:
            for ancestor in joint_chain(joint):
                if ancestor not in included:
                    included.add(ancestor)
                    required_chain.append(ancestor)

        group_by_joint = {}
        for joint in required_chain:
            parents = cmds.listRelatives(joint, parent=True, fullPath=True) or []
            joint_parent = parents[0] if parents else None
            parent_group = group_by_joint.get(joint_parent)
            if (
                parent_group is None
                and joint_parent
                and cmds.nodeType(joint_parent) != "joint"
            ):
                parent_group = joint_parent

            if joint in selected:
                placement, ctrl = add_control(joint, parent_group)
                group_by_joint[joint] = ctrl
                created_hierarchies.append(placement)
            else:
                joint_name = joint.rsplit("|", 1)[-1]
                base_name = joint_name.replace("_jnt", "")
                group = cmds.createNode(
                    "transform", name=base_name + "_ctlFollow"
                )
                if parent_group:
                    group = cmds.parent(group, parent_group)[0]
                cmds.matchTransform(group, joint)
                group_by_joint[joint] = group
    else:
        for joint in joints:
            placement, _ctrl = add_control(joint)
            created_hierarchies.append(placement)

    cmds.select(created_hierarchies, replace=True)
    return created_hierarchies


def show_dialog():
    """Show the Maya 2024/2027 dialog for controller creation options."""
    if cmds.window(WINDOW_NAME, exists=True):
        cmds.deleteUI(WINDOW_NAME)

    window = cmds.window(
        WINDOW_NAME,
        title="Create Joint Controls",
        sizeable=False,
        widthHeight=(440, 365),
    )
    layout = cmds.columnLayout(adjustableColumn=True, rowSpacing=10)
    cmds.text(
        label="Select joints, then choose controller options.",
        align="left",
    )
    shape_menu = cmds.optionMenu(label="Controller shape", width=360)
    shape_labels = {
        "circle": "Circle",
        "lollypop": "LollyPop",
        "movement": "Movement",
    }
    for label in shape_labels.values():
        cmds.menuItem(label=label)
    default_shape = SHAPE_ALIASES.get(
        CONTROL_SHAPE.lower().strip(), CONTROL_SHAPE.lower().strip()
    )
    cmds.optionMenu(
        shape_menu,
        edit=True,
        value=shape_labels.get(default_shape, "Circle"),
    )

    rotate_check = cmds.checkBox(
        label="Rotate curve before freezing",
        value=APPLY_X_90,
    )
    cmds.text(label="Rotation", align="left")
    cmds.rowLayout(numberOfColumns=4, columnWidth4=(55, 75, 80, 140))
    cmds.text(label="Axis", align="left")
    axis_menu = cmds.optionMenu(width=70)
    for axis in ("X", "Y", "Z"):
        cmds.menuItem(label=axis)
    cmds.optionMenu(axis_menu, edit=True, value=ROTATE_AXIS.upper())
    cmds.text(label="Angle (degrees)", align="left")
    angle_field = cmds.floatField(value=ROTATE_ANGLE, precision=2, width=125)
    cmds.setParent(layout)

    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2, columnWidth2=(175, 130))
    cmds.text(label="Control size multiplier", align="left")
    size_field = cmds.floatField(value=CONTROL_SIZE, precision=3, width=120)
    cmds.setParent(layout)
    hierarchy_check = cmds.checkBox(
        label="Mirror joint hierarchy from topmost parent",
        value=FOLLOW_JOINT_HIERARCHY,
    )
    cmds.text(
        label=(
            "On: build a separate control chain from the highest joint ancestor. "
            "Off: make each selected joint's controls independent at world root."
        ),
        align="left",
        wordWrap=True,
        width=410,
    )
    cmds.separator(height=8, style="in")

    def create_from_dialog(*_):
        shape = cmds.optionMenu(shape_menu, query=True, value=True).lower()
        rotate = cmds.checkBox(rotate_check, query=True, value=True)
        follow = cmds.checkBox(hierarchy_check, query=True, value=True)
        axis = cmds.optionMenu(axis_menu, query=True, value=True)
        angle = cmds.floatField(angle_field, query=True, value=True)
        size = cmds.floatField(size_field, query=True, value=True)
        try:
            created = create_joint_controls(shape, rotate, follow, axis, angle, size)
        except Exception as exc:
            cmds.confirmDialog(
                title="Controller creation failed",
                message=str(exc),
                button=["OK"],
                defaultButton="OK",
                icon="critical",
            )
            return
        if created:
            cmds.deleteUI(WINDOW_NAME)

    cmds.rowLayout(numberOfColumns=2, adjustableColumn=1, columnWidth2=(220, 100))
    cmds.button(label="Create Controls", height=32, command=create_from_dialog)
    cmds.button(
        label="Close",
        height=32,
        command=lambda *_: cmds.deleteUI(WINDOW_NAME),
    )
    cmds.setParent(layout)
    cmds.showWindow(window)
    return window


if __name__ == "__main__":
    show_dialog()
