"""Build neutral animator controls from selected joints without editing sources."""
from maya_rig_toolkit.core.transactions import undo_chunk
from maya_rig_toolkit.core.logging_utils import logger
from maya_rig_toolkit.core.joint_chain import base_joint_name


def preflight_control(cmds, joint, size=1.0, shape="circle", color_index=17,
                      with_space=False, base_name=None):
    """Validate names and source before creating any control nodes."""
    if not cmds.objExists(joint) or cmds.nodeType(joint) != "joint":
        raise ValueError("선택한 노드가 joint가 아닙니다: " + joint)
    if not isinstance(size, (int, float)) or size <= 0:
        raise ValueError("control size는 0보다 커야 합니다.")
    if not isinstance(color_index, int) or not 0 <= color_index <= 31:
        raise ValueError("Maya color index는 0에서 31 사이여야 합니다.")
    if shape not in ("circle", "cube"):
        raise ValueError("지원하는 control shape은 circle, cube입니다.")
    base = base_name or base_joint_name(joint)
    names = [base + "_CTL", base + "_PLACEMENT_GRP", base + "_OFFSET_GRP"]
    if with_space:
        names.append(base + "_SPACE_GRP")
    conflicts = [name for name in names if cmds.objExists(name)]
    if conflicts:
        raise RuntimeError("기존 노드를 덮어쓰지 않습니다. 이름 충돌: " + ", ".join(conflicts))
    return {"joint": joint, "baseName": base, "names": names,
            "worldMatrix": cmds.xform(joint, query=True, worldSpace=True, matrix=True),
            "sceneChanged": False}


def build_control(cmds, joint, size=1.0, shape="circle", color_index=17,
                  with_space=False, base_name=None):
    preflight = preflight_control(cmds, joint, size, shape, color_index,
                                  with_space, base_name)
    base = preflight["baseName"]
    control_name = base + "_CTL"
    placement = base + "_PLACEMENT_GRP"
    offset = base + "_OFFSET_GRP"
    space = base + "_SPACE_GRP"
    created = []
    try:
        with undo_chunk(cmds, "Build Rig Toolkit Control"):
            parent = None
            if with_space:
                parent = cmds.group(empty=True, name=space)
                created.append(parent)
            placement_node = cmds.group(empty=True, name=placement)
            created.append(placement_node)
            cmds.xform(placement_node, worldSpace=True, matrix=preflight["worldMatrix"])
            if parent:
                cmds.parent(placement_node, parent, absolute=True)
            offset_node = cmds.group(empty=True, name=offset)
            created.append(offset_node)
            cmds.parent(offset_node, placement_node, relative=True)
            if shape == "circle":
                control = cmds.circle(name=control_name, normal=(0, 1, 0), radius=size,
                                      constructionHistory=False)[0]
            else:
                points = [(-size, -size, -size), (size, -size, -size), (size, size, -size),
                          (-size, size, -size), (-size, -size, -size), (-size, -size, size),
                          (size, -size, size), (size, size, size), (-size, size, size),
                          (-size, -size, size), (size, -size, size), (size, -size, -size),
                          (size, size, -size), (size, size, size), (-size, size, size),
                          (-size, size, -size)]
                control = cmds.curve(name=control_name, degree=1, point=points)
            created.append(control)
            cmds.parent(control, offset_node, relative=True)
            for shape_node in cmds.listRelatives(control, shapes=True, fullPath=True) or []:
                cmds.setAttr(shape_node + ".overrideEnabled", 1)
                cmds.setAttr(shape_node + ".overrideColor", color_index)
        return {"control": control, "placement": placement_node, "offset": offset_node,
                "space": parent, "created": created}
    except Exception:
        for node in reversed(created):
            if cmds.objExists(node):
                try:
                    cmds.delete(node)
                except Exception as cleanup_error:
                    logger.exception("Owned-node cleanup failed for %s: %s", node, cleanup_error)
        raise


def build_from_selection(cmds, **kwargs):
    selection = cmds.ls(selection=True, long=True, type="joint") or []
    if not selection:
        raise ValueError("joint를 하나 이상 선택하세요.")
    plans = [preflight_control(cmds, node, **kwargs) for node in selection]
    names = [name for plan in plans for name in plan["names"]]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise RuntimeError("선택 joint들이 같은 표준 이름을 생성합니다: " + ", ".join(duplicates))
    results = []
    try:
        for node in selection:
            results.append(build_control(cmds, node, **kwargs))
        return results
    except Exception:
        for result in reversed(results):
            for node in reversed(result["created"]):
                if cmds.objExists(node):
                    try:
                        cmds.delete(node)
                    except Exception as cleanup_error:
                        logger.exception("Batch control cleanup failed for %s: %s", node, cleanup_error)
        raise
