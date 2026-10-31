# -*- coding: utf-8 -*-
"""Maya 2024 hand skeleton. Execute this file to open the dialog.

Center cluster: 20 new joints. Existing Hand Root joint: 19 new joints.
Ratio order: tip-to-base : base-to-center; segments run base-to-tip.
Root-to-base and base-to-tip form a bend (default 5 degrees, 0 = straight).
Finger segments remain collinear. No binding/constraints. One Undo removes a build.
"""
import math
import re

import maya.cmds as cmds
import maya.api.OpenMaya as om

WINDOW = "mcaHandClusterDialog"
FINGERS = ("thumb", "index", "middle", "ring", "pinky")


def cluster_handle(node):
    matches = cmds.ls(node, long=True) or []
    if len(matches) != 1 or "." in node:
        raise ValueError("Select one unambiguous cluster handle: " + node)
    node = matches[0]
    if cmds.nodeType(node) == "clusterHandle":
        node = cmds.listRelatives(node, parent=True, fullPath=True)[0]
    if not cmds.listRelatives(node, shapes=True, type="clusterHandle"):
        raise ValueError("Not a cluster handle: " + node)
    if len(cmds.ls(node, long=True, allPaths=True) or []) != 1:
        raise ValueError("Instanced cluster handles are not supported.")
    return node


def _positive(values, count):
    values = tuple(float(v) for v in values)
    if len(values) != count or any(not math.isfinite(v) or v <= 0 for v in values):
        raise ValueError("Ratios must contain {} finite positive values.".format(count))
    # Normalize first to avoid overflow when adding large user values.
    scale = max(values)
    return tuple(v / scale for v in values)


def finger_points(center, tip, split=(5, 5), segments=(1, 1, 1), angle=5.0, bend_direction=(0, 1, 0)):
    """Return base through tip. split = (tip/base length, base/center length)."""
    split = _positive(split, 2)
    segments = _positive(segments, len(segments))
    if len(segments) not in (2, 3):
        raise ValueError("A finger requires two or three segments.")
    if any(not math.isfinite(v) for p in (center, tip) for v in p):
        raise ValueError("Cluster pivot coordinates must be finite.")
    if math.dist(center, tip) < 1e-6:
        raise ValueError("Center and fingertip pivots overlap.")
    angle = float(angle)
    if not math.isfinite(angle) or abs(angle) > 170:
        raise ValueError("Base bend angle must be between -170 and 170 degrees (0 = straight).")
    origin, end = om.MVector(center), om.MVector(tip)
    chord = end - origin
    direction = chord.normal()
    up = om.MVector(bend_direction)
    if any(not math.isfinite(v) for v in up) or up.length() < 1e-12:
        raise ValueError("Invalid bend direction.")
    normal = up - direction * (up * direction)
    if normal.length() < 1e-8 * up.length():
        # Deterministic fallback when the reference is parallel to this finger.
        up = min((om.MVector(1, 0, 0), om.MVector(0, 1, 0), om.MVector(0, 0, 1)),
                 key=lambda v: abs(v * direction))
        normal = up - direction * (up * direction)
    normal.normalize()
    # Solve the two-segment triangle with fixed root and tip, preserving b:a.
    b, a = split  # b = base-to-tip, a = root-to-base
    theta = math.radians(angle)
    denominator = math.sqrt(a*a + b*b + 2*a*b*math.cos(theta))
    base_length = chord.length() * a / denominator
    alpha = math.atan2(b * math.sin(theta), a + b * math.cos(theta))
    base = origin + (direction * math.cos(alpha) + normal * math.sin(alpha)) * base_length
    fractions = [0.0]
    total = sum(segments)
    accumulated = 0.0
    for weight in segments:
        accumulated += weight
        fractions.append(accumulated / total)
    points = [tuple(base + (end - base) * t) for t in fractions]
    if any(math.dist(a, b) < 1e-6 for a, b in zip([center] + points, points)):
        raise ValueError("Ratios produce overlapping joints; use less extreme values.")
    return points


def _palm_normal(center, tips):
    vectors = [(om.MVector(p) - om.MVector(center)).normal() for p in tips]
    # Prefer index/pinky; use the widest pair if those directions are collinear.
    normal = vectors[1] ^ vectors[4]
    if normal.length() < 1e-6:
        normal = max((a ^ b for i, a in enumerate(vectors) for b in vectors[i + 1:]),
                     key=lambda v: v.length())
    return tuple(normal.normal()) if normal.length() > 1e-6 else (0, 1, 0)


def root_joint(node):
    matches = cmds.ls(node, long=True) or []
    if len(matches) != 1 or cmds.nodeType(matches[0]) != "joint":
        raise ValueError("Select one existing Hand Root joint.")
    if len(cmds.ls(matches[0], long=True, allPaths=True) or []) != 1:
        raise ValueError("Instanced root joints are not supported.")
    return matches[0]


def _orient_existing_branch(chain, points):
    for i, joint in enumerate(chain):
        cmds.setAttr(joint + ".rotate", 0, 0, 0)
        if i == len(chain) - 1:
            cmds.setAttr(joint + ".jointOrient", 0, 0, 0)
        else:
            parent = cmds.listRelatives(joint, parent=True, fullPath=True)[0]
            matrix = om.MMatrix(cmds.xform(parent, query=True, worldSpace=True, matrix=True))
            if cmds.getAttr(joint + ".segmentScaleCompensate"):
                scale = cmds.getAttr(joint + ".inverseScale")[0]
                if any(abs(v) < 1e-12 for v in scale):
                    raise ValueError("Root hierarchy has zero scale.")
                matrix = om.MMatrix([1 / scale[0], 0, 0, 0, 0, 1 / scale[1], 0, 0,
                                      0, 0, 1 / scale[2], 0, 0, 0, 0, 1]) * matrix
            inverse = matrix.inverse()
            x = ((om.MVector(points[i + 1]) - om.MVector(points[i])) * inverse).normal()
            up = om.MVector(0, 1, 0) * inverse
            if (x ^ up).length() < 1e-8:
                up = om.MVector(0, 0, 1) * inverse
            z = (x ^ up).normal()
            y = (z ^ x).normal()
            axes = om.MMatrix([x.x, x.y, x.z, 0, y.x, y.y, y.z, 0,
                               z.x, z.y, z.z, 0, 0, 0, 0, 1])
            angles = om.MTransformationMatrix(axes).rotation()
            cmds.setAttr(joint + ".jointOrient", *(math.degrees(v) for v in angles))
        for child, point in zip(chain[i:], points[i:]):
            cmds.xform(child, worldSpace=True, translation=point)


def create_hand_skeleton(center, tips, splits=None, segments=None, prefix="hand", radius=1.0,
                         root_mode="cluster", angles=None, bend_reference="auto"):
    """Return only new joints: cluster root = 20; existing joint root = 19."""
    if root_mode not in ("cluster", "joint"):
        raise ValueError("Root mode must be cluster or joint.")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", prefix):
        raise ValueError("Prefix: use letters, digits and underscores; do not start with a digit.")
    if not math.isfinite(radius) or radius <= 0:
        raise ValueError("Joint radius must be finite and positive.")
    if not cmds.undoInfo(query=True, state=True):
        raise ValueError("Enable Maya Undo before creating the skeleton.")
    existing_root = root_joint(center) if root_mode == "joint" else None
    handles = [cluster_handle(tips[f]) for f in FINGERS]
    if existing_root:
        center_point = cmds.xform(existing_root, query=True, worldSpace=True, translation=True)
    else:
        center_handle = cluster_handle(center)
        if center_handle in handles:
            raise ValueError("Center and fingertips must use different cluster handles.")
        center_point = cmds.xform(center_handle, query=True, worldSpace=True, rotatePivot=True)
    if len(set(handles)) != 5:
        raise ValueError("Assign five different fingertip handles.")
    pivots = [center_point] + [cmds.xform(h, query=True, worldSpace=True, rotatePivot=True) for h in handles]
    references = {"auto": _palm_normal(pivots[0], pivots[1:]),
                  "x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}
    if bend_reference not in references:
        raise ValueError("Bend reference must be auto, x, y or z.")
    angles = angles or {}
    splits, segments = splits or {}, segments or {}
    plans = []
    for finger, tip in zip(FINGERS, pivots[1:]):
        count = 2 if finger == "thumb" else 3
        weights = segments.get(finger, (1,) * count)
        if len(weights) != count:
            raise ValueError("Wrong segment count for " + finger)
        plans.append(finger_points(pivots[0], tip, splits.get(finger, (5, 5)), weights,
                                   angle=angles.get(finger, 5.0), bend_direction=references[bend_reference]))
    names = [] if existing_root else [prefix + "_root_JNT"]
    names += ["{}_{}_{:02d}_JNT".format(prefix, f, i)
              for f, points in zip(FINGERS, plans) for i in range(1, len(points) + 1)]
    if any(cmds.objExists(name) for name in names):
        raise ValueError("Joint names already exist. Choose a different prefix.")
    previous = cmds.ls(selection=True, long=True) or []
    root = existing_root
    cleanup_roots = []
    created = []
    expected = [] if existing_root else [pivots[0]]
    cmds.undoInfo(openChunk=True, chunkName="HandClusterSkeleton")
    try:
        cmds.select(clear=True)
        if not existing_root:
            root = cmds.joint(name=names[0], position=pivots[0], radius=radius)
            root = cmds.ls(root, long=True)[0]
            cleanup_roots.append(root)
            created.append(root)
        for finger, points in zip(FINGERS, plans):
            cmds.select(root, replace=True)
            chain = []
            for i, point in enumerate(points, 1):
                joint = cmds.joint(name="{}_{}_{:02d}_JNT".format(prefix, finger, i),
                                   position=point, absolute=True, radius=radius)
                chain.append(cmds.ls(joint, long=True)[0])
                if i == 1 and existing_root:
                    cleanup_roots.append(chain[0])
            # Keep the branching hand root neutral; orient each finger separately.
            if existing_root:
                _orient_existing_branch(chain, points)
            else:
                cmds.joint(chain[0], edit=True, orientJoint="xyz", secondaryAxisOrient="yup",
                           children=True, zeroScaleOrient=True)
                cmds.joint(chain[-1], edit=True, orientJoint="none", zeroScaleOrient=True)
            created.extend(chain)
            expected.extend(points)
        for joint, point in zip(created, expected):
            actual = cmds.xform(joint, query=True, worldSpace=True, translation=True)
            if math.dist(actual, point) > 1e-5 * max(1, math.dist((0, 0, 0), point)):
                raise RuntimeError("Joint position verification failed: " + joint)
        cmds.select(root, replace=True)
    except Exception:
        for node in cleanup_roots:
            if cmds.objExists(node):
                cmds.delete(node)
        cmds.select(previous, replace=True) if previous else cmds.select(clear=True)
        raise
    finally:
        cmds.undoInfo(closeChunk=True)
    return created


def sync_root_source(*_):
    use_joint = cmds.radioButtonGrp(WINDOW + "RootMode", query=True, select=True) == 2
    cmds.textFieldButtonGrp(WINDOW + "CenterCluster", edit=True, enable=not use_joint)
    cmds.textFieldButtonGrp(WINDOW + "ExistingRoot", edit=True, enable=use_joint)
    cmds.text(WINDOW + "Status", edit=True, label="Existing joint is the parent: 19 new finger joints." if use_joint
              else "Center cluster creates a new root: 20 new joints.")


def show_dialog():
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)
    if cmds.windowPref(WINDOW, exists=True):
        cmds.windowPref(WINDOW, remove=True)
    window = cmds.window(WINDOW, title="Hand Cluster Skeleton v1.4 | BASE BEND ANGLES", widthHeight=(780, 820))
    cmds.columnLayout(adjustableColumn=True, rowSpacing=8)
    fields, split_fields, segment_fields = {}, {}, {}
    angle_fields = {}
    cmds.frameLayout(label="HAND ROOT SOURCE - Choose ONE", collapsable=False, marginWidth=10, marginHeight=8)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=8)
    root_mode = cmds.radioButtonGrp(WINDOW + "RootMode", numberOfRadioButtons=2,
                                    label="Root source", columnWidth3=(100, 260, 300),
                                    labelArray2=("Center Root Cluster", "Existing Hand Root JNT"),
                                    select=1, changeCommand=sync_root_source)

    def load_root(key, *_):
        try:
            selected = cmds.ls(selection=True, long=True) or []
            if len(selected) != 1:
                raise ValueError("Select exactly one root cluster or joint.")
            node = root_joint(selected[0]) if key == "root_joint" else cluster_handle(selected[0])
            cmds.textFieldButtonGrp(fields[key], edit=True, text=node)
        except Exception as exc:
            cmds.warning(str(exc))
            cmds.text(status, edit=True, label=str(exc))

    fields["center"] = cmds.textFieldButtonGrp(WINDOW + "CenterCluster", label="Center Root Cluster",
        buttonLabel="Load Selected Cluster", buttonCommand=lambda *_: load_root("center"))
    fields["root_joint"] = cmds.textFieldButtonGrp(WINDOW + "ExistingRoot", label="Hand Root JNT",
        buttonLabel="Load Selected JNT", enable=False, buttonCommand=lambda *_: load_root("root_joint"))
    status = cmds.text(WINDOW + "Status", label="Center cluster creates a new root: 20 new joints.", align="left")
    cmds.setParent("..")
    cmds.setParent("..")
    cmds.scrollLayout(childResizable=True, height=590)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=8)
    cmds.text(label="Base Bend: angle between Root > Base and Base > Tip. 0 = straight; default 5 degrees.", align="left")
    cmds.text(label="Root and tip stay fixed. Finger joints stay on the Base > Tip line. Negative angle reverses the bend.", align="left")
    bend_reference = cmds.optionMenuGrp(label="Base offset reference")
    for label in ("Auto Palm Normal", "World X", "World Y", "World Z"):
        cmds.menuItem(label=label)

    def enable_order(*_):
        cmds.selectPref(trackSelectionOrder=True)
        cmds.text(status, edit=True,
                  label="Tracking enabled. Clear selection, then select Index > Middle > Ring > Pinky.")

    def load_four(*_):
        try:
            if not cmds.selectPref(query=True, trackSelectionOrder=True):
                raise ValueError("Enable tracking first, then reselect Index > Middle > Ring > Pinky.")
            selected = cmds.ls(orderedSelection=True, long=True) or []
            if len(selected) != 4:
                raise ValueError("Select exactly four handles: Index > Middle > Ring > Pinky.")
            handles = [cluster_handle(node) for node in selected]
            if len(set(handles)) != 4:
                raise ValueError("Select four different cluster handles.")
            for finger, handle in zip(FINGERS[1:], handles):
                cmds.textFieldButtonGrp(fields[finger], edit=True, text=handle)
            cmds.text(status, edit=True, label="Loaded Index > Middle > Ring > Pinky in selection order.")
        except Exception as exc:
            cmds.warning(str(exc))
            cmds.text(status, edit=True, label=str(exc))

    cmds.text(label="Batch load: select Index > Middle > Ring > Pinky in that order.", align="left")
    cmds.button(label="1. Enable Selection Order Tracking (then reselect 4 handles)", command=enable_order)
    cmds.button(label="2. Load Index > Middle > Ring > Pinky (4 Selected)", height=36, command=load_four)
    cmds.separator(height=10, style="in")

    def load(key, *_):
        try:
            selected = cmds.ls(selection=True, long=True) or []
            if len(selected) != 1:
                raise ValueError("Select exactly one cluster handle.")
            node = cluster_handle(selected[0])
            cmds.textFieldButtonGrp(fields[key], edit=True, text=node)
        except Exception as exc:
            cmds.warning(str(exc))
            cmds.text(status, edit=True, label=str(exc))

    for finger in FINGERS:
        cmds.frameLayout(label=finger.capitalize() + (" | 3 joints" if finger == "thumb" else " | 4 joints"),
                         collapsable=False, marginWidth=8, marginHeight=5)
        cmds.columnLayout(adjustableColumn=True, rowSpacing=4)
        fields[finger] = cmds.textFieldButtonGrp(label="Tip cluster", buttonLabel="Load Selected",
                                                 buttonCommand=lambda *_, f=finger: load(f))
        split_fields[finger] = cmds.floatFieldGrp(numberOfFields=2, label="Tip-Base : Base-Center",
                                                  value1=5, value2=5, precision=3)
        angle_fields[finger] = cmds.floatFieldGrp(WINDOW + finger.capitalize() + "BendAngle",
            numberOfFields=1, label="Base Bend Angle (degrees)", value1=5.0, precision=3)
        count = 2 if finger == "thumb" else 3
        kwargs = dict(numberOfFields=count, label="Segments (Base > Tip)", value1=1, value2=1, precision=3)
        if count == 3:
            kwargs["value3"] = 1
        segment_fields[finger] = cmds.floatFieldGrp(**kwargs)
        cmds.setParent("..")
        cmds.setParent("..")
    prefix = cmds.textFieldGrp(label="Joint prefix", text="hand")
    radius = cmds.floatFieldGrp(numberOfFields=1, label="Joint radius", value1=1, precision=3)
    cmds.text(label="Split 7:3 = Base-Tip length : Root-Base length. Segments 2:1:1 divide Base-Tip 50/25/25%.", align="left")

    def create(*_):
        try:
            result = create_hand_skeleton(
                cmds.textFieldButtonGrp(fields["root_joint" if cmds.radioButtonGrp(root_mode, query=True, select=True) == 2
                                               else "center"], query=True, text=True),
                {f: cmds.textFieldButtonGrp(fields[f], query=True, text=True) for f in FINGERS},
                {f: cmds.floatFieldGrp(split_fields[f], query=True, value=True)[:2] for f in FINGERS},
                {f: cmds.floatFieldGrp(segment_fields[f], query=True, value=True)[:2 if f == "thumb" else 3]
                 for f in FINGERS},
                prefix=cmds.textFieldGrp(prefix, query=True, text=True).strip(),
                radius=cmds.floatFieldGrp(radius, query=True, value1=True),
                root_mode="joint" if cmds.radioButtonGrp(root_mode, query=True, select=True) == 2 else "cluster",
                angles={f: cmds.floatFieldGrp(angle_fields[f], query=True, value1=True) for f in FINGERS},
                bend_reference=("auto", "x", "y", "z")[cmds.optionMenuGrp(bend_reference, query=True, select=True) - 1])
            cmds.text(status, edit=True, label="Created {} joints. Ctrl+Z to undo.".format(len(result)))
        except Exception as exc:
            cmds.text(status, edit=True, label=str(exc))
            cmds.warning(str(exc))

    cmds.button(label="Create Hand Skeleton", height=38, command=create)
    cmds.showWindow(window)
    return window


if __name__ == "__main__":
    show_dialog()
