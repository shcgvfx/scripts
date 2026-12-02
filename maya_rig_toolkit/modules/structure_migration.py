"""Read-only preflight for user-directed DAG reorganization."""
from __future__ import annotations


def _full_path(cmds, node: str) -> str:
    matches = cmds.ls(node, long=True) or []
    if len(matches) != 1:
        raise ValueError("Node must resolve to exactly one DAG path: %s" % node)
    resolved = matches[0]
    if cmds.nodeType(resolved) not in ("transform", "joint"):
        raise ValueError("Only transform and joint DAG nodes are supported: %s" % resolved)
    return resolved


def _is_referenced(cmds, node: str) -> bool:
    try:
        return bool(cmds.referenceQuery(node, isNodeReferenced=True))
    except RuntimeError:
        return False


def _keyed_plugs(cmds, node: str) -> list[str]:
    result = []
    for attribute in cmds.listAttr(node, keyable=True) or []:
        plug = "%s.%s" % (node, attribute)
        try:
            if cmds.keyframe(plug, query=True, keyframeCount=True) or 0:
                result.append(plug)
        except RuntimeError:
            continue
    return result


def _connection_pairs(cmds, node: str) -> list[tuple[str, str]]:
    values = cmds.listConnections(
        node, source=True, destination=True, plugs=True, connections=True) or []
    pairs = []
    for index in range(0, len(values) - 1, 2):
        pair = (values[index], values[index + 1])
        pairs.append(pair if pair[0] <= pair[1] else (pair[1], pair[0]))
    return pairs


def _skin_influences(cmds, subtree: set[str]) -> list[dict]:
    result = []
    for skin in cmds.ls(type="skinCluster", long=True) or []:
        for influence in cmds.skinCluster(skin, query=True, influence=True) or []:
            paths = cmds.ls(influence, long=True) or [influence]
            for path in paths:
                if path in subtree:
                    result.append({"skinCluster": skin, "influence": path})
    return result



def _ancestor_context(cmds, node: str) -> list[dict]:
    context = []
    parent = (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
    while parent:
        if cmds.nodeType(parent) in ("transform", "joint"):
            context.append({
                "node": parent,
                "keyedPlugs": _keyed_plugs(cmds, parent),
                "connections": [list(pair) for pair in _connection_pairs(cmds, parent)],
                "referenced": _is_referenced(cmds, parent),
            })
        parent = (cmds.listRelatives(parent, parent=True, fullPath=True) or [None])[0]
    return context


def _constraint_nodes(cmds, nodes) -> list[str]:
    result = set()
    for node in nodes:
        for connected in cmds.listConnections(node, source=True, destination=True) or []:
            try:
                if cmds.nodeType(connected).endswith("Constraint"):
                    result.update(cmds.ls(connected, long=True) or [connected])
            except RuntimeError:
                continue
    return sorted(result)

def preview_dag_reparent(cmds, source_nodes, destination: str) -> dict:
    """Inventory dependency risks for moving selected roots under a target.

    This previews a world-space-preserving parent-absolute operation only.
    It never edits the scene and intentionally never authorizes an automatic move.
    """
    if not source_nodes:
        raise ValueError("Select one or more source DAG nodes first.")
    sources = list(dict.fromkeys(_full_path(cmds, node) for node in source_nodes))
    target = _full_path(cmds, destination)

    for source in sources:
        if source == target:
            raise ValueError("A source node cannot also be the destination group: %s" % source)
        if target.startswith(source + "|"):
            raise ValueError("The destination is inside a selected source subtree: %s" % source)

    roots = [node for node in sources
             if not any(node.startswith(other + "|") for other in sources if other != node)]
    destination_matrix = cmds.xform(target, query=True, worldSpace=True, matrix=True)
    destination_referenced = _is_referenced(cmds, target)
    destination_context = [{
        "node": target,
        "keyedPlugs": _keyed_plugs(cmds, target),
        "connections": [list(pair) for pair in _connection_pairs(cmds, target)],
        "referenced": destination_referenced,
    }] + _ancestor_context(cmds, target)
    destination_constraints = _constraint_nodes(cmds, [target])
    operations = []
    for source in roots:
        descendants = cmds.listRelatives(source, allDescendents=True, fullPath=True) or []
        subtree_nodes = [source] + descendants
        dag_nodes = [node for node in subtree_nodes
                     if cmds.nodeType(node) in ("transform", "joint")]
        subtree_set = set(subtree_nodes)
        keyed = sorted({plug for node in dag_nodes for plug in _keyed_plugs(cmds, node)})
        connections = sorted({pair for node in dag_nodes for pair in _connection_pairs(cmds, node)})
        constraints = _constraint_nodes(cmds, dag_nodes)
        skin_influences = _skin_influences(cmds, subtree_set)
        referenced = sorted(node for node in subtree_nodes if _is_referenced(cmds, node))
        world_before = cmds.xform(source, query=True, worldSpace=True, matrix=True)
        parent = (cmds.listRelatives(source, parent=True, fullPath=True) or [None])[0]
        source_ancestors = _ancestor_context(cmds, source)
        ancestor_references = [item["node"] for item in source_ancestors + destination_context
                               if item["referenced"]]
        context_is_dynamic = any(
            item["keyedPlugs"] or item["connections"]
            for item in source_ancestors + destination_context)
        context_constraints = _constraint_nodes(
            cmds, [item["node"] for item in source_ancestors + destination_context] + [target])
        risk = "low"
        if referenced or skin_influences or destination_referenced or ancestor_references:
            risk = "blocked"
        elif (keyed or connections or constraints or context_constraints or context_is_dynamic
              or any(cmds.nodeType(node) == "joint" for node in dag_nodes)):
            risk = "review"
        operations.append({
            "source": source,
            "sourceUuid": (cmds.ls(source, uuid=True) or [None])[0],
            "sourceParent": parent,
            "destination": target,
            "destinationUuid": (cmds.ls(target, uuid=True) or [None])[0],
            "nodeTypes": {node: cmds.nodeType(node) for node in dag_nodes},
            "dagNodeCount": len(dag_nodes),
            "descendantCount": max(0, len(dag_nodes) - 1),
            "jointCount": sum(cmds.nodeType(node) == "joint" for node in dag_nodes),
            "worldMatrixBefore": world_before,
            "worldMatrixExpectedAfterParentAbsolute": list(world_before),
            "destinationWorldMatrixAtPreview": list(destination_matrix),
            "worldMatrixPolicy": "parent -absolute; re-query and compare after any manual move",
            "keyedPlugs": keyed,
            "connections": [list(pair) for pair in connections],
            "constraintNodes": sorted(constraints),
            "skinInfluences": skin_influences,
            "referencedNodes": referenced,
            "sourceAncestorContext": source_ancestors,
            "destinationContext": destination_context,
            "destinationReferenced": destination_referenced,
            "ancestorReferenceNodes": sorted(set(ancestor_references)),
            "ancestorConstraintNodes": context_constraints,
            "alreadyParentedToDestination": parent == target,
            "riskLevel": risk,
            "sceneChanged": False,
        })

    return {
        "destination": target,
        "operations": operations,
        "selectedSourceCount": len(sources),
        "effectiveRootCount": len(roots),
        "automaticallyApplicable": False,
        "sceneChanged": False,
        "notes": [
            "Read-only dependency preview; no parent operation was executed.",
            "Keyed, connected, constrained, joint, skinned, or referenced content requires explicit review.",
            "World matrix after a proposed move is a target invariant, not a measured post-move result.",
        ],
    }
