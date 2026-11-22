# -*- coding: utf-8 -*-
"""Maya 2024/2027: bend multiple +X-aimed joint chains with both endpoints fixed.

Execute to open. Select each finger's base joint (or all its joints), then Load.
Default angle/axis apply to every chain unless its override checkbox is enabled.
Self-contained: supports MCA Editor execution without __file__.
Y/Z bend the chain; X twists its intermediate joints without bending positions.
Segment length ratios are retained using a uniform length correction per chain.
Load captures a baseline: Apply is absolute to it, Reset restores it. Undo: one step.
"""
import math

import maya.cmds as cmds
import maya.api.OpenMaya as om

WINDOW = "mcaJointChainBendDialog"
EPS = 1e-6
AXES = ('z', 'y', 'x')


def _position(node):
    return tuple(cmds.xform(node, query=True, worldSpace=True, translation=True))


def _path(uid):
    nodes = cmds.ls(uid, long=True) or []
    if len(nodes) != 1:
        raise ValueError("Joint is missing or ambiguous. Reload the chains.")
    return nodes[0]


def _values(node):
    return {attr: tuple(cmds.getAttr(node + "." + attr)[0]) for attr in ("translate", "rotate")}


def _check(node):
    if len(cmds.ls(node, long=True, allPaths=True) or []) != 1:
        raise ValueError("Instanced joints are not supported: " + node)
    for attr in ("translate", "rotate"):
        for axis in "XYZ":
            if not cmds.getAttr(node + "." + attr + axis, settable=True):
                raise ValueError("Channel is locked or connected: {}.{}{}".format(node, attr, axis))
    # World rotation decomposition is stable for rigid (unscaled) hierarchies.
    current = node
    while current:
        for attr, expected in (("scale", (1, 1, 1)), ("shear", (0, 0, 0)),
                               ("rotatePivot", (0, 0, 0)), ("scalePivot", (0, 0, 0)),
                               ("rotatePivotTranslate", (0, 0, 0)), ("scalePivotTranslate", (0, 0, 0))):
            if any(abs(a-b) > EPS for a, b in zip(cmds.getAttr(current + "." + attr)[0], expected)):
                raise ValueError("Requires unscaled joints/ancestors with default pivots: " + current)
        offset = cmds.getAttr(current + ".offsetParentMatrix")
        if any(abs(v - (1 if i % 5 == 0 else 0)) > EPS for i, v in enumerate(offset)):
            raise ValueError("Non-default offsetParentMatrix: " + current)
        if not cmds.getAttr(current + ".inheritsTransform"):
            raise ValueError("inheritsTransform is disabled: " + current)
        parents = cmds.listRelatives(current, parent=True, fullPath=True) or []
        current = parents[0] if parents else None


def capture_chains(nodes):
    """Capture disjoint linear chains. A selected base expands to its terminal joint."""
    if not nodes:
        raise ValueError("Select finger base joints or their complete chains.")
    selected = set()
    for node in nodes:
        matches = cmds.ls(node, long=True) or []
        if len(matches) != 1 or cmds.nodeType(matches[0]) != "joint":
            raise ValueError("Select joints only: " + node)
        selected.add(matches[0])
    roots = sorted(n for n in selected if not any(n.startswith(p + "|") for p in selected if p != n))
    jobs = []
    for root in roots:
        chain, node = [], root
        while True:
            _check(node)
            chain.append(node)
            children = cmds.listRelatives(node, children=True, fullPath=True) or []
            joints = [c for c in children if cmds.nodeType(c) == "joint"]
            if len(joints) > 1:
                raise ValueError("Select each finger base, not the branching hand root: " + node)
            if len(children) != len(joints):
                raise ValueError("Chain has non-joint child attachments: " + node)
            if not joints:
                break
            node = joints[0]
        if len(chain) < 3:
            raise ValueError("A chain needs a start, intermediate joint and end: " + root)
        points = [_position(n) for n in chain]
        if math.dist(points[0], points[-1]) < EPS:
            raise ValueError("Start and end positions overlap: " + root)
        matrices = [cmds.xform(n, query=True, worldSpace=True, matrix=True) for n in chain]
        for i in range(len(chain) - 1):
            delta = om.MVector(points[i+1]) - om.MVector(points[i])
            if delta.length() < EPS or om.MVector(matrices[i][:3]).normal() * delta.normal() < 0.999:
                raise ValueError("Every joint must aim local +X toward its child: " + chain[i])
        jobs.append({"ids": [cmds.ls(n, uuid=True)[0] for n in chain], "points": points,
                     "matrices": matrices, "local": [_values(n) for n in chain],
                     "end_rotation": cmds.xform(chain[-1], query=True, worldSpace=True, rotation=True),
                     "label": root.rsplit("|", 1)[-1]})
    return jobs


def bent_points(points, angles, axis_vector):
    """Solve a fixed chord using cumulative segment angles and uniform length correction."""
    if len(angles) != len(points) - 2:
        raise ValueError("Provide one bend angle for each intermediate joint.")
    angles = [float(a) for a in angles]
    if any(not math.isfinite(a) or abs(a) > 60 for a in angles) or sum(abs(a) for a in angles) > 150:
        raise ValueError("Use finite angles within +/-60 degrees and a total absolute bend <=150 degrees.")
    start, end = om.MVector(points[0]), om.MVector(points[-1])
    chord = end - start
    forward = chord.normal()
    axis = om.MVector(axis_vector)
    axis = axis - forward * (axis * forward)
    if axis.length() < EPS:
        raise ValueError("Bend axis is parallel to the endpoint direction. Use the other bend axis.")
    axis.normalize()
    lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
    heading = 0.0
    segments = []
    for i, length in enumerate(lengths):
        if i:
            heading += angles[i-1]
        segments.append(forward.rotateBy(om.MQuaternion(math.radians(heading), axis)) * length)
    resultant = om.MVector()
    for segment in segments:
        resultant += segment
    if resultant.length() < EPS:
        raise ValueError("The bend folds the chain onto itself.")
    align = resultant.normal().rotateTo(forward)
    scale = chord.length() / resultant.length()
    result = [tuple(start)]
    current = start
    for segment in segments:
        current = current + segment.rotateBy(align) * scale
        result.append(tuple(current))
    result[-1] = tuple(end)
    return result, tuple(axis), scale


def _world_orientation(node, forward, normal):
    x = om.MVector(forward).normal()
    z = om.MVector(normal).normal()
    z = (z - x * (z*x)).normal()
    y = (z ^ x).normal()
    matrix = om.MMatrix([x.x, x.y, x.z, 0, y.x, y.y, y.z, 0,
                         z.x, z.y, z.z, 0, 0, 0, 0, 1])
    rotation = om.MTransformationMatrix(matrix).rotation()
    cmds.xform(node, worldSpace=True, rotation=[math.degrees(v) for v in rotation])


def apply_bend(jobs, settings=None, reset=False):
    """settings: one {'axis': 'x'/'y'/'z', 'angles': [...]} per captured chain."""
    if not jobs:
        raise ValueError("Load chains first.")
    if not cmds.undoInfo(query=True, state=True):
        raise ValueError("Enable Maya Undo first.")
    settings = settings or [{"axis": "z", "angles": [3.0] * (len(j["ids"]) - 2)} for j in jobs]
    if len(settings) != len(jobs):
        raise ValueError("Each loaded chain needs settings.")
    plans = []
    for job, setting in zip(jobs, settings):
        chain = [_path(uid) for uid in job["ids"]]
        for i, node in enumerate(chain):
            _check(node)
            children = cmds.listRelatives(node, children=True, fullPath=True) or []
            if children != ([chain[i+1]] if i+1 < len(chain) else []):
                raise ValueError("Chain hierarchy changed. Reload: " + node)
        if not reset and any(math.dist(_position(chain[i]), job["points"][i]) > EPS for i in (0, -1)):
            raise ValueError("An endpoint moved since Load. Reload the chains.")
        axis, angles = setting["axis"].lower(), [float(v) for v in setting["angles"]]
        if axis not in ("x", "y", "z") or len(angles) != len(chain)-2 or any(not math.isfinite(a) for a in angles):
            raise ValueError("Invalid axis or intermediate joint angles.")
        if reset or axis == "x":
            points, normal, scale = job["points"], None, 1.0
        else:
            row = 4 if axis == "y" else 8
            points, normal, scale = bent_points(job["points"], angles, job["matrices"][0][row:row+3])
        plans.append((job, chain, axis, angles, points, normal, scale))
    touched = False
    failure = None
    cmds.undoInfo(openChunk=True, chunkName="FixedEndpointJointBend")
    try:
        for job, chain, axis, angles, points, normal, scale in plans:
            # Restore captured local channels first so repeated Apply never accumulates.
            for node, values in zip(chain, job["local"]):
                for attr, value in values.items():
                    cmds.setAttr(node + "." + attr, *value)
                    touched = True
            if not reset:
                if axis == "x":
                    for i, angle in enumerate(angles, 1):
                        cmds.setAttr(chain[i] + ".rotateX", job["local"][i]["rotate"][0] + angle)
                else:
                    # Keep the chosen local rotation axis as the planar bend normal.
                    for i, node in enumerate(chain[:-1]):
                        forward = om.MVector(points[i+1]) - om.MVector(points[i])
                        z = normal if axis == "z" else tuple(om.MVector(forward).normal() ^ om.MVector(normal))
                        _world_orientation(node, forward, z)
                cmds.xform(chain[-1], worldSpace=True, rotation=job["end_rotation"])
                for node, point in zip(chain, points):
                    cmds.xform(node, worldSpace=True, translation=point)
            for i in (0, -1):
                if math.dist(_position(chain[i]), job["points"][i]) > EPS:
                    raise RuntimeError("Endpoint verification failed: " + chain[i])
            if not reset and axis != "x":
                for i, node in enumerate(chain[:-1]):
                    direction = (om.MVector(points[i+1]) - om.MVector(points[i])).normal()
                    matrix = cmds.xform(node, query=True, worldSpace=True, matrix=True)
                    if om.MVector(matrix[:3]).normal() * direction < 1 - EPS:
                        raise RuntimeError("+X aim verification failed: " + node)
    except Exception as exc:
        failure = exc
    finally:
        cmds.undoInfo(closeChunk=True)
        if failure and touched:
            cmds.undo()
    if failure:
        raise failure
    return [{"chain": p[0]["label"], "length_scale": p[-1]} for p in plans]


def resolve_bend_settings(jobs, default_angle, default_axis, overrides=None):
    """Defaults always apply unless a chain explicitly enables its override."""
    angle, axis = float(default_angle), default_axis.lower()
    if not math.isfinite(angle) or axis not in ("x", "y", "z"):
        raise ValueError("Invalid default angle or axis.")
    if overrides is None:
        overrides = [{} for _ in jobs]
    if len(overrides) != len(jobs):
        raise ValueError("Each loaded chain needs one override entry.")
    result = []
    for job, override in zip(jobs, overrides):
        setting = {"axis": axis, "angles": [angle] * (len(job["ids"]) - 2)}
        if override.get("enabled", False):
            setting = {"axis": override["axis"], "angles": list(override["angles"])}
        result.append(setting)
    return result


def show_dialog():
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)
    if cmds.window("mcaJointChainBendAllDialog", exists=True):
        cmds.deleteUI("mcaJointChainBendAllDialog")
    window = cmds.window(WINDOW, title="전체 마디 굽힘 v2 | 기본값 + 개별 체크", widthHeight=(800, 760))
    cmds.columnLayout(adjustableColumn=True, rowSpacing=8)
    cmds.text(label="① 여러 체인 선택 → 불러오기 → ② 전체 각도 입력 → 전체 적용", align="left")
    cmds.text(label="시작·끝 위치 고정. Y/Z: 굽힘 / X: 비틀기. 이름과 무관하게 하위 마디 자동 수집.", align="left")
    cmds.button(label="① 선택 체인 불러오기 (시작 joint 또는 전체 joint 선택)", height=35, command=lambda *_: load())
    angle = cmds.floatFieldGrp(numberOfFields=1, label="② 기본 각도 (도)", value1=3, precision=3)
    axis = cmds.optionMenuGrp(label="기본 기준 축")
    for label in ("Z — 굽힘", "Y — 굽힘", "X — 비틀기"):
        cmds.menuItem(label=label)
    cmds.text(label="기본 각도·축은 항상 적용됩니다. 체크한 체인만 아래 개별값으로 덮어씁니다.", align="left")
    cmds.text(label="입력 각도는 마디 사이의 굽힘 각도입니다. 반복 적용해도 각도가 누적되지 않습니다.", align="left")
    cmds.button(label="③ 전체 적용 (기본값 + 체크한 개별값)", height=40, command=lambda *_: apply())
    status = cmds.text(label="선택 후 불러오세요. 불러온 시점의 시작·끝 위치를 유지합니다.", align="left")
    cmds.scrollLayout(childResizable=True, height=390)
    body = cmds.columnLayout(adjustableColumn=True, rowSpacing=6)
    cmds.setParent("..")
    cmds.setParent("..")
    cmds.button(label="불러온 자세로 복원", command=lambda *_: apply(reset=True))
    cmds.text(label="기존 계산과 동일하게 양 끝 고정을 위해 뼈 길이를 균일 보정합니다. Ctrl+Z 한 번으로 복원.", align="left")
    state = {"jobs": [], "controls": []}

    def error(exc):
        cmds.text(status, edit=True, label=str(exc))
        cmds.warning(str(exc))

    def copy_angles():
        value = cmds.floatFieldGrp(angle, query=True, value1=True)
        for _, _, fields in state["controls"]:
            for field in fields:
                cmds.floatFieldGrp(field, edit=True, value1=value)

    def copy_axes():
        index = cmds.optionMenuGrp(axis, query=True, select=True)
        for _, control, _ in state["controls"]:
            cmds.optionMenuGrp(control, edit=True, select=index)

    def load():
        try:
            jobs = capture_chains(cmds.ls(selection=True, long=True, type="joint") or [])
            for child in cmds.columnLayout(body, query=True, childArray=True) or []:
                cmds.deleteUI(child)
            state["jobs"], state["controls"] = jobs, []
            for job in jobs:
                frame = cmds.frameLayout(parent=body, label=job["label"] + " — 마디별 수정",
                                         collapsable=True, collapse=False, marginWidth=6)
                column = cmds.columnLayout(parent=frame, adjustableColumn=True, rowSpacing=4)
                enabled = cmds.checkBox(parent=column, label="이 체인 개별 각도·축 사용", value=False)
                editor = cmds.columnLayout(parent=column, adjustableColumn=True, enable=False)
                cmds.checkBox(enabled, edit=True, changeCommand=lambda value, c=editor: cmds.columnLayout(c, edit=True, enable=value))
                local_axis = cmds.optionMenuGrp(parent=editor, label="이 체인의 기준 축")
                for label in ("Z — 굽힘", "Y — 굽힘", "X — 비틀기"):
                    cmds.menuItem(label=label)
                fields = [cmds.floatFieldGrp(parent=editor, numberOfFields=1, precision=3,
                                             label=_path(uid).rsplit("|", 1)[-1]) for uid in job["ids"][1:-1]]
                state["controls"].append((enabled, local_axis, fields))
            copy_angles()
            copy_axes()
            cmds.text(status, edit=True, label="{}개 체인 / {}개 중간 마디 로드 완료. 전체 적용을 누르세요.".format(
                len(jobs), sum(len(fields) for _, _, fields in state["controls"])))
        except Exception as exc:
            error(exc)

    def apply(reset=False):
        try:
            if not state["jobs"]:
                load()
            if not state["jobs"]:
                return
            overrides = [{"enabled": cmds.checkBox(enabled, query=True, value=True),
                         "axis": AXES[cmds.optionMenuGrp(control, query=True, select=True) - 1],
                             "angles": [cmds.floatFieldGrp(f, query=True, value1=True) for f in fields]}
                         for enabled, control, fields in state["controls"]]
            settings = resolve_bend_settings(state["jobs"], cmds.floatFieldGrp(angle, query=True, value1=True),
                                                   AXES[cmds.optionMenuGrp(axis, query=True, select=True) - 1], overrides)
            report = apply_bend(state["jobs"], settings, reset=reset)
            text = "불러온 자세로 복원 완료." if reset else "{}개 체인 적용 완료. 최대 뼈 길이 보정 {:+.3f}% / Ctrl+Z로 복원.".format(
                len(report), max(r["length_scale"] - 1 for r in report) * 100)
            cmds.text(status, edit=True, label=text)
        except Exception as exc:
            error(exc)

    cmds.showWindow(window)
    if cmds.ls(selection=True, type="joint"):
        load()
    return window


if __name__ == "__main__":
    show_dialog()
