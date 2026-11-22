# -*- coding: utf-8 -*-
"""Maya 2024/2027: run this file in the Python Script Editor to open the dialog.

Select cluster HANDLE transforms, then load them into the dialog.
Creates a static joint chain at world rotate pivots; +X aims at the child,
secondary Y uses world +Y, and the terminal joint inherits its parent axes.
No constraints or skin binding are created. One Ctrl+Z undoes creation.
"""
import math
import re

import maya.cmds as cmds


WINDOW = "mcaClusterToSkeletonDialog"


def _natural_key(path):
    name = path.rsplit("|", 1)[-1].rsplit(":", 1)[-1]
    return tuple((1, int(part)) if part.isdigit() else (0, part.lower())
                 for part in re.split(r"(\d+)", name))


def _handles(selection):
    result = []
    for node in selection:
        if "." in node:
            raise ValueError('Select cluster handles instead of components: ' + node)
        if cmds.nodeType(node) == "clusterHandle":
            node = cmds.listRelatives(node, parent=True, fullPath=True)[0]
        shapes = cmds.listRelatives(node, shapes=True, fullPath=True,
                                    type="clusterHandle") or []
        if not shapes:
            raise ValueError('Not a cluster handle: ' + node)
        if len(cmds.ls(node, long=True, allPaths=True) or []) != 1:
            raise ValueError('Instanced handles are not supported: ' + node)
        if node not in result:
            result.append(node)
    if len(result) < 2:
        raise ValueError('Select at least two cluster handles.')
    return result


def create_skeleton(handles, prefix="cluster", radius=1.0, suffix="JNT"):
    """Create joints in the supplied handle order and return their full paths."""
    handles = _handles(handles)
    prefix = prefix.strip()
    suffix = suffix.strip()
    if suffix and not re.fullmatch(r"[A-Za-z0-9_]+", suffix):
        raise ValueError("Suffix must contain only letters, digits, and underscores, or be empty.")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", prefix):
        raise ValueError('Prefix must start with a letter or underscore and contain only letters, digits, and underscores.')
    if not math.isfinite(radius) or radius <= 0:
        raise ValueError('Joint radius must be greater than zero.')
    if not cmds.undoInfo(query=True, state=True):
        raise ValueError('Enable Maya Undo before running.')
    points = [cmds.xform(h, query=True, worldSpace=True, rotatePivot=True)
              for h in handles]
    for a, b in zip(points, points[1:]):
        if sum((x - y) ** 2 for x, y in zip(a, b)) < 1e-12:
            raise ValueError('Adjacent cluster pivots overlap; cannot determine joint direction.')
    if any(not math.isfinite(v) for p in points for v in p):
        raise ValueError('Invalid cluster position.')
    previous_selection = cmds.ls(selection=True, long=True) or []
    created = []
    cmds.undoInfo(openChunk=True, chunkName="ClusterToSkeleton")
    try:
        cmds.select(clear=True)
        for index, point in enumerate(points, 1):
            name = "{}_{:02d}".format(prefix, index)
            if suffix:
                name += "_" + suffix
            joint = cmds.joint(name=name,
                               position=point, absolute=True, radius=radius)
            created.append((cmds.ls(joint, long=True) or [joint])[0])
        cmds.joint(created[0], edit=True, orientJoint="xyz",
                   secondaryAxisOrient="yup", children=True, zeroScaleOrient=True)
        cmds.joint(created[-1], edit=True, orientJoint="none", zeroScaleOrient=True)
        # Verify the positions after orientation before reporting success.
        for joint, point in zip(created, points):
            actual = cmds.xform(joint, query=True, worldSpace=True, translation=True)
            if any(abs(a - b) > 1e-5 * max(1.0, abs(b))
                   for a, b in zip(actual, point)):
                raise RuntimeError('Joint position verification failed: ' + joint)
        cmds.select(created[0], replace=True)
    except Exception:
        # Delete only nodes created here; never undo a preceding user operation.
        if created and cmds.objExists(created[0]):
            cmds.delete(created[0])
        if previous_selection:
            cmds.select(previous_selection, replace=True)
        else:
            cmds.select(clear=True)
        raise
    finally:
        cmds.undoInfo(closeChunk=True)
    return created


def show_dialog():
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)
    window = cmds.window(WINDOW, title="Cluster to Skeleton v1.1", widthHeight=(640, 560))
    cmds.columnLayout(adjustableColumn=True, rowSpacing=8)
    cmds.text(label='Select 2+ cluster handles > Load Selection > Check Direction > Create', align="left")
    mode = cmds.radioButtonGrp(numberOfRadioButtons=2, label='Order By',
                               labelArray2=('Natural Name Order', 'Selection Order'), select=1)
    direction = cmds.radioButtonGrp(numberOfRadioButtons=2, label='Parent > Child',
                                    labelArray2=('Forward 1 > 2 > 3', 'Reverse 3 > 2 > 1'), select=1)
    cmds.text(label='Selection order: Enable tracking, then reselect handles in the desired order.', align="left")
    cmds.button(label='Enable Selection Order Tracking', command=lambda *_: cmds.selectPref(trackSelectionOrder=True))
    listing = cmds.textScrollList(height=150, allowMultiSelection=False)
    prefix = cmds.textFieldGrp(label='Joint Prefix', text="cluster")
    suffix = cmds.textFieldGrp(label="Joint Suffix", text="JNT")
    cmds.text(label="Name: prefix_01_suffix / Empty suffix: prefix_01", align="left")
    radius = cmds.floatFieldGrp(numberOfFields=1, label='Joint Radius', value1=1.0)
    status = cmds.text(label='+X: Next joint / Secondary Y: World +Y / Position: Handle world pivot', align="left")
    state = {"handles": []}

    def ordered():
        handles = list(state["handles"])
        if cmds.radioButtonGrp(mode, query=True, select=True) == 1:
            handles.sort(key=_natural_key)
        if cmds.radioButtonGrp(direction, query=True, select=True) == 2:
            handles.reverse()
        return handles

    def refresh(*_):
        cmds.textScrollList(listing, edit=True, removeAll=True)
        for index, handle in enumerate(ordered(), 1):
            cmds.textScrollList(listing, edit=True,
                                append="{:02d}  {}".format(index, handle))

    def load(*_):
        try:
            if (cmds.radioButtonGrp(mode, query=True, select=True) == 2
                    and not cmds.selectPref(query=True, trackSelectionOrder=True)):
                raise ValueError('Enable selection order tracking, then reselect the handles.')
            state["handles"] = _handles(cmds.ls(orderedSelection=True, long=True) or [])
            refresh()
            cmds.text(status, edit=True, label='List order runs from parent to child, top to bottom.')
        except Exception as exc:
            cmds.text(status, edit=True, label=str(exc))
            cmds.warning(str(exc))

    def create(*_):
        try:
            joints = create_skeleton(ordered(),
                cmds.textFieldGrp(prefix, query=True, text=True),
                cmds.floatFieldGrp(radius, query=True, value1=True),
                suffix=cmds.textFieldGrp(suffix, query=True, text=True))
            cmds.text(status, edit=True, label='Created {} joints. Press Ctrl+Z to undo.'.format(len(joints)))
        except Exception as exc:
            cmds.text(status, edit=True, label=str(exc))
            cmds.warning(str(exc))

    cmds.radioButtonGrp(mode, edit=True, changeCommand=refresh)
    cmds.radioButtonGrp(direction, edit=True, changeCommand=refresh)
    cmds.button(label='Load Selected Cluster Handles', command=load)
    cmds.button(label='Create Skeleton in List Order', height=36, command=create)
    cmds.showWindow(window)
    return window


if __name__ == "__main__":
    show_dialog()
