"""Dialog for creating controller hierarchies for selected Maya joints."""

from pathlib import Path
import math
import runpy

from maya import cmds


# Dialog defaults. The user can change these before creating controllers.
CONTROL_SHAPE = "lollypop"

# Rotation and size defaults exposed in the dialog.
APPLY_X_90 = True
ROTATE_AXIS = "X"
ROTATE_ANGLE =270
CONTROL_SIZE = 0.5

# When enabled, each placement group is parented beneath the joint's current
# parent, preserving the joint hierarchy while keeping the control offset.
FOLLOW_JOINT_HIERARCHY = True

WINDOW_NAME = "mcaCreateJointControlsWindow"

# Curve Studio geometry is included so presets do not depend on installed paths.
SHAPE_NAMES = (
    "Circle", "Square", "Triangle", "Box", "Arrow", "Bidirectional Arrow", "Cross", "Locator",
    "Pole Vector", "Roll", "Roll Reverse", "Spiral CW", "Spiral CCW",
    "Foot", "Global", "FK Control", "IK Control",
    "Slider", "Stretch", "Lollipop Finger", "Aim Target", "Joint",
    "Diamond Cube", "Pyramid", "Sphere", "Cylinder",
)
PLANES = ("XY", "XZ", "YZ")


PRESET_FILES = {
    "movement": "MoveControl.py",
}
SHAPE_ALIASES = {
    "lolly_pop": "lollypop",
    "lollipop": "lollypop",
    "lollipop finger": "lollypop",
    "lollypop finger": "lollypop",
    "movecontrol": "movement",
}


def _plane_point(x, y, plane):
    if plane == "XY":
        return (x, y, 0.0)
    if plane == "XZ":
        return (x, 0.0, y)
    if plane == "YZ":
        return (0.0, x, y)
    raise ValueError("Plane must be XY, XZ, or YZ")


def _scaled(points, size, plane):
    return [_plane_point(x * size, y * size, plane) for x, y in points]


def _ring(radius, size, plane, start=0.0, end=2.0 * math.pi, count=48, center=(0, 0)):
    points = [(center[0] + radius * math.cos(start + (end - start) * i / count),
               center[1] + radius * math.sin(start + (end - start) * i / count))
              for i in range(count + 1)]
    return _scaled(points, size, plane)


def _arrow_head(tip, direction, size, plane, length=0.12, half_width=0.075):
    dx, dy = direction
    magnitude = math.hypot(dx, dy)
    dx, dy = dx / magnitude, dy / magnitude
    base = (tip[0] - dx * length, tip[1] - dy * length)
    normal = (-dy * half_width, dx * half_width)
    return _scaled([tip, (base[0] + normal[0], base[1] + normal[1]),
                    (base[0] - normal[0], base[1] - normal[1]), tip], size, plane)


def _square(size, plane, half=0.5):
    return _scaled([(-half, -half), (half, -half), (half, half),
                    (-half, half), (-half, -half)], size, plane)


def segments(shape, size=2.0, plane="XY"):
    """Return local-space polylines for a named controller outline."""
    try:
        size = float(size)
    except (TypeError, ValueError):
        raise ValueError("Size must be a positive number")
    if not math.isfinite(size) or size <= 0:
        raise ValueError("Size must be a positive number")
    if plane not in PLANES:
        raise ValueError("Plane must be XY, XZ, or YZ")

    if shape == "Circle":
        return [_ring(.5, size, plane, count=64)]
    if shape == "Square":
        return [_square(size, plane)]
    if shape == "Triangle":
        return [_scaled([(0, .5), (.5, -.4), (-.5, -.4), (0, .5)], size, plane)]
    if shape == "Arrow":
        return [_scaled([(-.5, -.12), (.18, -.12), (.18, -.32),
                         (.5, 0), (.18, .32), (.18, .12), (-.5, .12),
                         (-.5, -.12)], size, plane)]
    if shape == "Bidirectional Arrow":
        return [_scaled([(-.5, 0), (-.28, .22), (-.28, .11),
                         (.28, .11), (.28, .22), (.5, 0),
                         (.28, -.22), (.28, -.11), (-.28, -.11),
                         (-.28, -.22), (-.5, 0)], size, plane)]
    if shape == "Box":
        cube = [
            [(-.5, -.5, -.5), (.5, -.5, -.5), (.5, .5, -.5), (-.5, .5, -.5), (-.5, -.5, -.5)],
            [(-.5, -.5, .5), (.5, -.5, .5), (.5, .5, .5), (-.5, .5, .5), (-.5, -.5, .5)],
            [(-.5, -.5, -.5), (-.5, -.5, .5)], [(.5, -.5, -.5), (.5, -.5, .5)],
            [(.5, .5, -.5), (.5, .5, .5)], [(-.5, .5, -.5), (-.5, .5, .5)],
        ]
        return [[tuple(axis * size for axis in point) for point in line] for line in cube]
    if shape == "Diamond Cube":
        corners = []
        angle_y, angle_x = math.radians(45), math.radians(28)
        for x in (-.36, .36):
            for y in (-.36, .36):
                for z in (-.36, .36):
                    # Rotate the cube in 3D so its projected outline reads as a diamond.
                    rx = x * math.cos(angle_y) + z * math.sin(angle_y)
                    rz = -x * math.sin(angle_y) + z * math.cos(angle_y)
                    ry = y * math.cos(angle_x) - rz * math.sin(angle_x)
                    rz2 = y * math.sin(angle_x) + rz * math.cos(angle_x)
                    corners.append((rx * size, ry * size, rz2 * size))
        edges = []
        for index, point in enumerate(corners):
            for other in range(index + 1, len(corners)):
                if (index ^ other) in (1, 2, 4):
                    edges.append([point, corners[other]])
        return edges
    if shape == "Pyramid":
        base = [(-.36, -.30, -.36), (.36, -.30, -.36),
                (.36, -.30, .36), (-.36, -.30, .36)]
        apex = (0.0, .48, 0.0)
        points = [tuple(axis * size for axis in point) for point in base]
        tip = tuple(axis * size for axis in apex)
        return [points + [points[0]]] + [[point, tip] for point in points]
    if shape == "Sphere":
        count, radius = 48, .43 * size
        circles = []
        for plane_axes in ((0, 1), (0, 2), (1, 2)):
            line = []
            for index in range(count + 1):
                angle = 2 * math.pi * index / count
                point = [0.0, 0.0, 0.0]
                point[plane_axes[0]] = radius * math.cos(angle)
                point[plane_axes[1]] = radius * math.sin(angle)
                line.append(tuple(point))
            circles.append(line)
        return circles
    if shape == "Cylinder":
        radius, half_height, count = .36 * size, .42 * size, 48
        rings = []
        for y in (-half_height, half_height):
            rings.append([(radius * math.cos(2 * math.pi * i / count), y,
                           radius * math.sin(2 * math.pi * i / count))
                          for i in range(count + 1)])
        sides = [[(radius * math.cos(angle), -half_height, radius * math.sin(angle)),
                  (radius * math.cos(angle), half_height, radius * math.sin(angle))]
                 for angle in (0, math.pi / 2, math.pi, 3 * math.pi / 2)]
        return rings + sides
    if shape == "Cross":
        return [[(-.5 * size, 0, 0), (.5 * size, 0, 0)],
                [(0, -.5 * size, 0), (0, .5 * size, 0)],
                [(0, 0, -.5 * size), (0, 0, .5 * size)]]
    if shape == "Locator":
        return [_scaled([(-.5, 0), (-.13, 0)], size, plane),
                _scaled([(.13, 0), (.5, 0)], size, plane),
                _scaled([(0, -.5), (0, -.13)], size, plane),
                _scaled([(0, .13), (0, .5)], size, plane),
                _ring(.13, size, plane, count=24)]
    if shape == "Pole Vector":
        outline = _scaled([(-.4, .12), (0, .5), (.4, .12), (0, -.5), (-.4, .12)], size, plane)
        stem = _scaled([(0, -.22), (0, .16)], size, plane)
        center = _ring(.055, size, plane, count=16)
        return [outline, stem, center]
    if shape == "Roll":
        arc = _ring(.39, size, plane, start=math.radians(35),
                    end=math.radians(325), count=44)
        tip_angle = math.radians(325)
        tip = (.39 * math.cos(tip_angle), .39 * math.sin(tip_angle))
        tangent = (-math.sin(tip_angle), math.cos(tip_angle))
        return [arc, _arrow_head(tip, tangent, size, plane, .14, .09)]
    if shape == "Roll Reverse":
        arc = _ring(.39, size, plane, start=math.radians(325),
                    end=math.radians(35), count=44)
        tip_angle = math.radians(35)
        tip = (.39 * math.cos(tip_angle), .39 * math.sin(tip_angle))
        tangent = (math.sin(tip_angle), -math.cos(tip_angle))
        return [arc, _arrow_head(tip, tangent, size, plane, .14, .09)]
    if shape in ("Spiral CW", "Spiral CCW"):
        direction = -1.0 if shape == "Spiral CW" else 1.0
        turns = 2.5
        steps = 100
        start_angle = math.radians(-90)
        points = []
        for index in range(steps + 1):
            fraction = index / steps
            angle = start_angle + direction * turns * 2.0 * math.pi * fraction
            radius = .035 + .40 * fraction
            points.append((radius * math.cos(angle), radius * math.sin(angle)))
        tip_angle = start_angle + direction * turns * 2.0 * math.pi
        tangent = (direction * -math.sin(tip_angle), direction * math.cos(tip_angle))
        return [_scaled(points, size, plane),
                _arrow_head(points[-1], tangent, size, plane, .12, .075)]
    if shape == "Foot":
        outline = [(-.16, -.5), (.16, -.5), (.18, -.23), (.25, -.02),
                   (.32, .18), (.34, .32), (.27, .44), (.19, .39),
                   (.12, .5), (.04, .43), (-.04, .5), (-.12, .42),
                   (-.2, .45), (-.29, .33), (-.27, .15), (-.2, -.08),
                   (-.16, -.5)]
        return [_scaled(outline, size, plane)]
    if shape == "Global":
        lines = [_ring(.31, size, plane, count=48)]
        lines.extend([
            _scaled([(0, .30), (0, .5)], size, plane),
            _scaled([(0, -.30), (0, -.5)], size, plane),
            _scaled([(.30, 0), (.5, 0)], size, plane),
            _scaled([(-.30, 0), (-.5, 0)], size, plane),
            _arrow_head((0, .5), (0, 1), size, plane, .12, .08),
            _arrow_head((0, -.5), (0, -1), size, plane, .12, .08),
            _arrow_head((.5, 0), (1, 0), size, plane, .12, .08),
            _arrow_head((-.5, 0), (-1, 0), size, plane, .12, .08),
        ])
        return lines
    if shape == "FK Control":
        xy = _ring(.43, size, "XY", count=48)
        xz = [(x, 0.0, z) for x, _, z in _ring(.43, size, "XZ", count=48)]
        yz = [(0.0, y, z) for _, y, z in _ring(.43, size, "YZ", count=48)]
        return [xy, xz, yz]
    if shape == "IK Control":
        return [_square(size, plane),
                _scaled([(-.25, -.25), (.25, -.25), (.25, .25), (-.25, .25), (-.25, -.25)], size, plane),
                _ring(.10, size, plane, count=20)]
    if shape == "Slider":
        track = _scaled([(-.5, -.12), (.5, -.12), (.5, .12), (-.5, .12), (-.5, -.12)], size, plane)
        knob = _scaled([(-.10, -.25), (.10, -.25), (.10, .25), (-.10, .25), (-.10, -.25)], size, plane)
        ticks = [_scaled([(-.32, -.12), (-.32, .12)], size, plane),
                 _scaled([(.32, -.12), (.32, .12)], size, plane)]
        return [track, knob] + ticks
    if shape == "Stretch":
        shaft = _scaled([(0, -.34), (0, .34)], size, plane)
        bottom = _arrow_head((0, -.5), (0, -1), size, plane, .17, .12)
        top = _arrow_head((0, .5), (0, 1), size, plane, .17, .12)
        bars = [_scaled([(-.2, -.32), (.2, -.32)], size, plane),
                _scaled([(-.2, .32), (.2, .32)], size, plane)]
        return [shaft, bottom, top] + bars
    if shape == "Lollipop Finger":
        # Keep the stem's base exactly at local/world origin for finger pivots.
        stem = _scaled([(0, 0), (0, .46)], size, plane)
        head = _ring(.25, size, plane, center=(0, .70), count=40)
        return [stem, head]
    if shape == "Aim Target":
        outer = _ring(.39, size, plane, count=48)
        inner = _ring(.13, size, plane, count=32)
        crosshairs = [
            _scaled([(0, .47), (0, .19)], size, plane),
            _scaled([(0, -.19), (0, -.47)], size, plane),
            _scaled([(.19, 0), (.47, 0)], size, plane),
            _scaled([(-.19, 0), (-.47, 0)], size, plane),
        ]
        return [outer, inner] + crosshairs
    if shape == "Joint":
        bone = _scaled([(-.31, 0), (.31, 0)], size, plane)
        center = _ring(.15, size, plane, count=32)
        left = _ring(.075, size, plane, center=(-.39, 0), count=24)
        right = _ring(.075, size, plane, center=(.39, 0), count=24)
        axis_ticks = [_scaled([(-.39, -.17), (-.39, -.10)], size, plane),
                      _scaled([(.39, -.17), (.39, -.10)], size, plane)]
        return [bone, center, left, right] + axis_ticks
    raise ValueError("Unknown controller shape: {}".format(shape))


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


def _create_studio_curve(shape, name):
    """Create Curve Studio's outlines under one transform."""
    outlines = segments(shape, 2.0, "XY")
    root = cmds.curve(name=name, degree=1, point=outlines[0])
    part = None
    try:
        for outline in outlines[1:]:
            part = cmds.curve(name=name + "_shape", degree=1, point=outline)
            shapes = cmds.listRelatives(
                part, shapes=True, noIntermediate=True, fullPath=True, type="nurbsCurve"
            ) or []
            if not shapes:
                raise RuntimeError("Maya did not create a curve shape for {}.".format(shape))
            cmds.parent(shapes, root, shape=True, relative=True)
            cmds.delete(part)
            part = None
        return root
    except Exception:
        if part and cmds.objExists(part):
            cmds.delete(part)
        if cmds.objExists(root):
            cmds.delete(root)
        raise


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

    if shape == "lollypop":
        shape = "lollipop finger"
    studio_shape = next((item for item in SHAPE_NAMES if item.lower() == shape), None)
    if studio_shape:
        return _create_studio_curve(studio_shape, name)

    if shape not in PRESET_FILES:
        raise ValueError(
            "Unsupported CONTROL_SHAPE {!r}. Choose one of: {}".format(
                shape, ", ".join(("circle", "lollypop") + tuple(PRESET_FILES))
            )
        )

    before = set(cmds.ls(type="transform", long=True) or [])
    namespace = runpy.run_path(str(_preset_path(PRESET_FILES[shape])))

    # MoveControl.py stores the combined transform as the first list item.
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
    studio_shapes = {item.lower() for item in SHAPE_NAMES}
    if shape not in studio_shapes and shape != "lollypop" and shape not in PRESET_FILES:
        raise ValueError(
            "Unsupported control shape {!r}. Choose a shape from the menu.".format(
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
                    "transform", name=base_name + "_ctl"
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
    shape_labels = {name.lower(): name for name in SHAPE_NAMES}
    shape_labels["lollypop"] = "Lollipop Finger"
    shape_labels["movement"] = "Movement"
    for label in SHAPE_NAMES + ("Movement",):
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
