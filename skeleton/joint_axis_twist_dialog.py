# -*- coding: utf-8 -*-
"""Maya 2024/2027: single joint-list Input, automatic chain matching and local twist.

Execute this file or call show_dialog(). Uses strict
unbound-skeleton preflight. Writes rotate, preserves jointOrient/rotateOrder,
and compensates direct children's world matrices. Each Apply is one undo.
Targets are sampled before edits, including when they belong to a source chain.
"""
import math
import re

import maya.cmds as cmds
import maya.api.OpenMaya as om

WINDOW = "mcaJointAxisTwistDialog"
EPS = 1e-5


def _check_transform(node):
    if cmds.referenceQuery(node, isNodeReferenced=True):
        raise RuntimeError("Referenced node: " + node)
    if cmds.lockNode(node, query=True, lock=True)[0]:
        raise RuntimeError("Locked node: " + node)
    if len(cmds.ls(node, long=True, allPaths=True)) != 1:
        raise RuntimeError("Instanced node: " + node)
    attrs = [kind + axis for kind in ("translate", "rotate", "scale", "rotateAxis") for axis in "XYZ"]
    if cmds.nodeType(node) == "joint":
        attrs += ["jointOrient" + axis for axis in "XYZ"]
    for attr in attrs:
        plug = node + "." + attr
        if not cmds.getAttr(plug, settable=True) or cmds.listConnections(plug, source=True, destination=False):
            raise RuntimeError("Locked/driven channel: " + plug)
    if cmds.listConnections(node, source=False, destination=True, type="skinCluster"):
        raise RuntimeError("Skinned joint: " + node)
    if cmds.listConnections(node, type="ikHandle") or cmds.listConnections(node, type="ikEffector"):
        raise RuntimeError("IK joint: " + node)
    if cmds.listRelatives(node, shapes=True, fullPath=True):
        raise RuntimeError("Direct shape children are not supported: " + node)
    current = node
    identity = [1.0 if i % 5 == 0 else 0.0 for i in range(16)]
    while current:
        for attr, expected in (("scale", (1, 1, 1)), ("shear", (0, 0, 0)),
                               ("rotatePivot", (0, 0, 0)), ("scalePivot", (0, 0, 0)),
                               ("rotatePivotTranslate", (0, 0, 0)), ("scalePivotTranslate", (0, 0, 0))):
            value = cmds.getAttr(current + "." + attr)[0]
            if any(abs(a - b) > EPS for a, b in zip(value, expected)):
                raise RuntimeError("Non-default {} on {}".format(attr, current))
        if not cmds.getAttr(current + ".inheritsTransform"):
            raise RuntimeError("inheritsTransform is off: " + current)
        offset = cmds.getAttr(current + ".offsetParentMatrix")
        if any(abs(a - b) > EPS for a, b in zip(offset, identity)):
            raise RuntimeError("Non-identity offsetParentMatrix: " + current)
        parents = cmds.listRelatives(current, parent=True, fullPath=True) or []
        current = parents[0] if parents else None


def _joint(node):
    found = cmds.ls(node, long=True, type="joint") or []
    if len(found) != 1:
        raise RuntimeError("Missing, ambiguous or non-joint: " + node)
    if len(cmds.ls(found[0], long=True, allPaths=True)) != 1:
        raise RuntimeError("Instanced joint: " + found[0])
    return found[0]


def _matrix(node):
    return cmds.xform(node, query=True, worldSpace=True, matrix=True)


def _axis(matrix, axis):
    index = "XYZ".index(axis) * 4
    return om.MVector(*matrix[index:index + 3]).normal()


def make_pairs(sources, targets, fill="hierarchy"):
    """Pair in list order; explicitly fill the shorter list by the chosen rule."""
    sources, targets = ([_joint(n) for n in items] for items in (sources, targets))
    if not sources or not targets:
        raise RuntimeError("Load both joint lists first.")
    if len(set(sources)) != len(sources):
        raise RuntimeError("Source list contains duplicate joints.")
    count = max(len(sources), len(targets))

    def expand(items):
        original = list(items)
        while len(items) < count:
            if fill == "hierarchy":
                children = cmds.listRelatives(items[-1], children=True, fullPath=True, type="joint") or []
                if len(children) != 1:
                    raise RuntimeError("Cannot auto-fill: expected exactly one joint child: " + items[-1])
                if children[0] in items:
                    raise RuntimeError("Auto-fill would duplicate a joint: " + children[0])
                items.append(children[0])
            elif fill == "last":
                items.append(original[-1])
            elif fill == "cycle":
                items.append(original[len(items) % len(original)])
            else:
                raise ValueError("Unknown fill policy: " + fill)
        return items

    sources, targets = expand(sources), expand(targets)
    if len(set(sources)) != len(sources):
        raise RuntimeError("Auto-fill repeats a source joint. Add source joints or use hierarchy fill.")
    if any(s == t for s, t in zip(sources, targets)):
        raise RuntimeError("A joint cannot aim at itself.")
    return list(zip(sources, targets))


def apply_twist(pairs, fixed_axis="X", aim_axis="Z", aim_sign=1, follow_pairs=None):
    """Twist normal pairs; minimally rotate followers to the planned aim axis."""
    if fixed_axis not in "XYZ" or len(fixed_axis) != 1:
        raise ValueError("Invalid fixed axis")
    if aim_axis not in "XYZ" or len(aim_axis) != 1 or fixed_axis == aim_axis:
        raise ValueError("Fixed and aim axes must be different.")
    if aim_sign not in (-1, 1):
        raise ValueError("Invalid aim sign")
    pairs = [(_joint(s), _joint(t)) for s, t in pairs]
    follow_pairs = [(_joint(s), _joint(t)) for s, t in (follow_pairs or [])]
    all_pairs = pairs + follow_pairs
    if not pairs or len({s for s, _ in all_pairs}) != len(all_pairs):
        raise RuntimeError("Sources must be nonempty and unique.")
    if not cmds.undoInfo(query=True, state=True):
        raise RuntimeError("Enable Maya Undo before applying.")
    jobs, before = [], {}
    planned = {}
    for index, (source, target) in enumerate(all_pairs):
        if source == target:
            raise RuntimeError("A joint cannot aim at itself: " + source)
        _check_transform(source)
        for child in cmds.listRelatives(source, children=True, fullPath=True) or []:
            _check_transform(child)
        matrix = _matrix(source)
        origin = om.MVector(*matrix[12:15])
        fixed = _axis(matrix, fixed_axis)
        if index >= len(pairs):
            if target not in planned:
                raise RuntimeError("Axis follow requires a previously planned joint: " + target)
            direction = planned[target]
        else:
            direction = om.MVector(*_matrix(target)[12:15]) - origin
        if direction.length() < EPS:
            raise RuntimeError("Source and target overlap: " + source)
        following = index >= len(pairs)
        projected = om.MVector(direction) if following else direction - fixed * (direction * fixed)
        if projected.length() / direction.length() < EPS:
            raise RuntimeError("Target lies on the fixed axis; twist is undefined: " + source)
        projected.normalize()
        if following:
            # Follow only the aim direction, without copying the target's roll
            # or projecting onto this joint's original fixed-axis plane.
            fixed = None
        # Store the resulting world-space aim direction (the signed local axis),
        # so a follower can inherit the same direction for either + or - aim.
        planned[source] = projected * aim_sign
        jobs.append((source, fixed, projected, origin))
        affected = [source] + (cmds.listRelatives(source, allDescendents=True, fullPath=True, type="transform") or [])
        for node in affected:
            before[node] = _matrix(node)
    intended = {s: (f, p, o) for s, f, p, o in jobs}
    followers = dict(follow_pairs)
    # Finish ordinary chains first, then follow their actual final world axes.
    # Within each phase process ancestors before children.
    jobs.sort(key=lambda job: (job[0] in followers, job[0].count("|")))
    error = None
    cmds.undoInfo(openChunk=True, chunkName="MCA Joint Axis Twist")
    try:
        for source, fixed, projected, origin in jobs:
            children = cmds.listRelatives(source, children=True, fullPath=True) or []
            saved = [(child, _matrix(child)) for child in children]
            matrix = _matrix(source)
            current = _axis(matrix, aim_axis) * aim_sign
            if fixed is None:
                # current and projected are both expressed as the requested
                # signed aim direction. This keeps rotateTo stable for -X/-Y/-Z.
                projected = _axis(_matrix(followers[source]), aim_axis) * aim_sign
                intended[source] = (None, projected, origin)
                rotation = current.rotateTo(projected)
            else:
                angle = math.atan2(fixed * (current ^ projected), current * projected)
                rotation = om.MQuaternion(angle, fixed)
            for offset in (0, 4, 8):
                vector = om.MVector(*matrix[offset:offset + 3]).rotateBy(rotation)
                matrix[offset:offset + 3] = list(vector)
            cmds.xform(source, worldSpace=True, matrix=matrix)
            for child, matrix in saved:
                cmds.xform(child, worldSpace=True, matrix=matrix)
        for node, matrix in before.items():
            after = _matrix(node)
            if node in intended:
                fixed, projected, origin = intended[node]
                if ((fixed is not None and _axis(after, fixed_axis) * fixed < 1 - EPS) or
                        _axis(after, aim_axis) * projected * aim_sign < 1 - EPS or
                        (om.MVector(*after[12:15]) - origin).length() > EPS):
                    raise RuntimeError("Axis/position verification failed: " + node)
            elif max(abs(a - b) for a, b in zip(after, matrix)) > EPS:
                raise RuntimeError("Child world transform verification failed: " + node)
        for source, target in follow_pairs:
            if _axis(_matrix(source), aim_axis) * _axis(_matrix(target), aim_axis) < 1 - EPS:
                raise RuntimeError("Follow axis mismatch: {} -> {}".format(source, target))
    except Exception as exc:
        error = exc
    finally:
        cmds.undoInfo(closeChunk=True)
    if error is not None:
        cmds.undo()
        raise RuntimeError("No changes kept: " + str(error))
    return len(jobs)


def parse_input(text):
    """Resolve a pasted list of full paths or unique joint names; no naming rules."""
    tokens = re.split(r"[\s,;]+", text.strip())
    nodes = []
    for token in filter(None, tokens):
        token = token.strip("\"'[]()")
        if token:
            node = _joint(token)
            if node not in nodes:
                nodes.append(node)
    if not nodes:
        raise RuntimeError("Input이 비었습니다. Outliner에서 joint들을 선택해 Input에 넣으세요.")
    return nodes


def capture_chains(nodes):
    selected = list(dict.fromkeys(_joint(n) for n in nodes))
    if not selected:
        raise RuntimeError("기준 체인과 정렬할 체인을 함께 선택하세요.")
    roots = [n for n in selected if not any(n.startswith(p + "|") for p in selected if p != n)]
    chains = []

    def collect(root):
        children = cmds.listRelatives(root, children=True, fullPath=True, type="joint") or []
        if len(children) > 1:
            for child in children:
                collect(child)
            return
        chain = [root]
        while children:
            chain.append(children[0])
            children = cmds.listRelatives(chain[-1], children=True, fullPath=True, type="joint") or []
            if len(children) > 1:
                raise RuntimeError("체인 중간 분기: 분기 아래 시작 joint들을 입력하세요. " + chain[-1])
        chains.append(chain)

    for root in roots:
        collect(root)
    if len(chains) < 2:
        raise RuntimeError("기준을 포함해 최소 2개 체인을 입력하세요.")
    return chains


def build_chain_pairs(chains, reference_index=0, automatic_order=True):
    if not 0 <= reference_index < len(chains):
        raise RuntimeError("기준 체인을 선택하세요.")
    chains = [[_joint(n) for n in chain] for chain in chains]
    flat = [n for chain in chains for n in chain]
    if len(set(flat)) != len(flat):
        raise RuntimeError("체인들이 서로 겹칩니다.")
    remaining = [c for i, c in enumerate(chains) if i != reference_index]
    ordered = [chains[reference_index]]
    while remaining:
        if automatic_order:
            origin = om.MVector(*_matrix(ordered[-1][0])[12:15])
            remaining.sort(key=lambda c: ((om.MVector(*_matrix(c[0])[12:15]) - origin).length(), c[0]))
        ordered.append(remaining.pop(0))
    pairs = [(node, target[min(i, len(target) - 1)])
             for target, source in zip(ordered, ordered[1:]) for i, node in enumerate(source)]
    return pairs, ordered


def show_dialog():
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)
    window = cmds.window(WINDOW, title="체인 축 정렬 v3 | 최종 축 방향 일치", widthHeight=(780, 850))
    cmds.scrollLayout(childResizable=True)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=7)
    cmds.text(label="① Outliner에서 기준 + 정렬할 joint 전체를 선택 → Input에 넣기", align="left")
    cmds.text(label="시작 joint만 입력해도 하위 joint 자동 포함. 이름과 선택 순서에 의존하지 않습니다.", align="left")
    cmds.button(label="선택 joint 전체를 Input에 넣고 자동 매칭", height=38, command=lambda *_: load_selection())
    cmds.text(label="Input — joint 이름/전체 경로를 여러 줄로 붙여넣을 수도 있습니다.", align="left")
    input_box = cmds.scrollField(height=145, wordWrap=False, text="")
    cmds.button(label="Input 내용으로 다시 자동 매칭", command=lambda *_: guarded_load())
    reference = cmds.optionMenu(label="② 연결 시작 체인 (대상 없음)", changeCommand=lambda *_: preview())
    auto = cmds.checkBox(label="기준에서 가까운 체인 순서로 연결 (해제: Input의 체인 순서)", value=True,
                         changeCommand=lambda *_: preview())
    follow = cmds.checkBox(label="대상이 없는 체인: 이전 체인의 '대상을 향할 축' 방향만 따름 (기본 켜짐)", value=True,
                           changeCommand=lambda *_: preview())
    fixed = cmds.optionMenuGrp(label="보존할 현재 joint 축", changeCommand=lambda *_: preview())
    for label in "XYZ":
        cmds.menuItem(label=label)
    aim = cmds.optionMenuGrp(label="대상을 향할 축", changeCommand=lambda *_: preview())
    for label in ("+Z", "-Z", "+Y", "-Y", "+X", "-X"):
        cmds.menuItem(label=label)
    cmds.text(label="기본: 각 joint의 현재 X방향 보존 → X축 주위로 비틀어 +Z 정렬", align="left")
    cmds.text(label="Z는 X축에 수직인 평면에서 대상에 가장 가까운 방향으로 정렬됩니다.", align="left")
    cmds.text(label="대상 없는 체인은 예외: 향할 축만 최소 회전으로 일치시킵니다. 보존 축은 복사하지 않으며 회전될 수 있습니다.", align="left")
    cmds.text(label="같은 단계끼리 연결 / 대상이 짧으면 마지막 joint 사용 / 대상 없는 체인은 인접 체인의 정렬된 축 사용", align="left")
    report = cmds.scrollField(height=185, editable=False, wordWrap=False)
    status = cmds.text(label="입력 대기", align="left")
    cmds.button(label="③ 자동 정렬 적용", height=42, command=lambda *_: apply())
    state = {"roots": [], "text": None}

    def error(exc):
        cmds.text(status, edit=True, label=str(exc))
        cmds.warning(str(exc))

    def load_input():
        text = cmds.scrollField(input_box, query=True, text=True)
        chains = capture_chains(parse_input(text))
        old_items = cmds.optionMenu(reference, query=True, itemListLong=True) or []
        index = cmds.optionMenu(reference, query=True, select=True) - 1 if old_items else -1
        old_id = state["roots"][index] if 0 <= index < len(state["roots"]) else None
        for item in old_items:
            cmds.deleteUI(item)
        state["roots"] = [cmds.ls(c[0], uuid=True)[0] for c in chains]
        for i, chain in enumerate(chains, 1):
            cmds.menuItem(parent=reference, label="{}. {} ({} joints)".format(i, chain[0].rsplit("|", 1)[-1], len(chain)))
        chosen = state["roots"].index(old_id) + 1 if old_id in state["roots"] else 1
        cmds.optionMenu(reference, edit=True, select=chosen)
        state["text"] = text
        return chains

    def resolve():
        if cmds.scrollField(input_box, query=True, text=True) != state["text"]:
            chains = load_input()
        else:
            roots = []
            for uid in state["roots"]:
                matches = cmds.ls(uid, long=True) or []
                if len(matches) != 1:
                    raise RuntimeError("입력 joint가 변경되었습니다. 다시 불러오세요.")
                roots.append(matches[0])
            chains = capture_chains(roots)
        pairs, ordered = build_chain_pairs(chains, cmds.optionMenu(reference, query=True, select=True) - 1,
                                           cmds.checkBox(auto, query=True, value=True))
        f = cmds.optionMenuGrp(fixed, query=True, value=True)
        a = cmds.optionMenuGrp(aim, query=True, value=True)
        if f == a[1]:
            raise RuntimeError("보존할 축과 대상을 향할 축은 달라야 합니다.")
        return pairs, ordered, f, a

    def preview():
        try:
            pairs, chains, _, _ = resolve()
            following = cmds.checkBox(follow, query=True, value=True)
            lines = [("대상 없는 체인: " if following else "기준 유지: ") + chains[0][0].rsplit("|", 1)[-1], ""]
            if following:
                lines.append("{}: {}의 정렬된 '대상을 향할 축'만 따름 (최소 회전, 보존 축 복사 안 함)".format(
                    chains[0][0].rsplit("|", 1)[-1], chains[1][0].rsplit("|", 1)[-1]))
                for i, node in enumerate(chains[0]):
                    target = chains[1][min(i, len(chains[1]) - 1)]
                    lines.append("  軸 {} = {}".format(node.rsplit("|", 1)[-1], target.rsplit("|", 1)[-1]))
            for target, source in zip(chains, chains[1:]):
                lines.append("{} → {}".format(source[0].rsplit("|", 1)[-1], target[0].rsplit("|", 1)[-1]))
            lines += ["", "마디별 자동 매칭:"]
            lines += [s.rsplit("|", 1)[-1] + " → " + t.rsplit("|", 1)[-1] for s, t in pairs]
            cmds.scrollField(report, edit=True, text="\n".join(lines))
            cmds.text(status, edit=True, label="{}개 체인 / {}개 joint 매칭 완료. 기준 체인 확인 후 적용.".format(len(chains), len(pairs)))
        except Exception as exc:
            cmds.scrollField(report, edit=True, text=str(exc))
            error(exc)

    def guarded_load():
        try:
            load_input()
            preview()
        except Exception as exc:
            error(exc)

    def load_selection():
        selected = cmds.ls(selection=True, long=True, type="joint") or []
        if not selected:
            error("Outliner에서 joint들을 선택하세요.")
            return
        cmds.scrollField(input_box, edit=True, text="\n".join(selected))
        guarded_load()

    def apply():
        try:
            pairs, chains, f, a = resolve()
            follow_pairs = []
            if cmds.checkBox(follow, query=True, value=True):
                follow_pairs = [(node, chains[1][min(i, len(chains[1]) - 1)])
                                for i, node in enumerate(chains[0])]
            count = apply_twist(pairs, f, a[1], 1 if a[0] == "+" else -1, follow_pairs)
            detail = ""
            if follow_pairs:
                angles = [math.degrees(math.acos(max(-1.0, min(1.0,
                    _axis(_matrix(s), a[1]) * _axis(_matrix(t), a[1]))))) for s, t in follow_pairs]
                detail = " {} ↔ {}: {}축 최대 차이 {:.6f}°.".format(
                    chains[0][0].rsplit("|", 1)[-1], chains[1][0].rsplit("|", 1)[-1], a[1], max(angles))
            cmds.text(status, edit=True, label="{}개 정렬 완료.{} Ctrl+Z로 전체 복원.".format(count, detail))
        except Exception as exc:
            error(exc)

    cmds.showWindow(window)
    if cmds.ls(selection=True, type="joint"):
        load_selection()
    return window


if __name__ == "__main__":
    show_dialog()
