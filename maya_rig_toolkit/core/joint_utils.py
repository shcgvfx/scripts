"""Non-destructive joint inspection helpers."""
def skin_clusters_for_joint(cmds, joint):
    skins = set()
    shapes = cmds.listRelatives(joint, allDescendents=True, type="mesh", fullPath=True) or []
    for shape in shapes:
        for history_node in cmds.listHistory(shape, pruneDagObjects=True) or []:
            if cmds.nodeType(history_node) == "skinCluster":
                skins.add(history_node)
    for skin in cmds.ls(type="skinCluster") or []:
        influences = cmds.skinCluster(skin, query=True, influence=True) or []
        influence_paths = {path for influence in influences
                           for path in (cmds.ls(influence, long=True) or [influence])}
        if joint in influence_paths:
            skins.add(skin)
    return sorted(skins)

def inspect_joint(cmds, joint):
    parent = (cmds.listRelatives(joint, parent=True, fullPath=True) or [None])[0]
    leaf = joint.rsplit("|", 1)[-1]
    namespace = leaf.rsplit(":", 1)[0] if ":" in leaf else ""
    return {"name": joint, "fullDagPath": joint, "namespace": namespace, "parent": parent,
            "translate": cmds.getAttr(joint + ".translate")[0],
            "rotate": cmds.getAttr(joint + ".rotate")[0], "jointOrient": cmds.getAttr(joint + ".jointOrient")[0],
            "rotateOrder": cmds.getAttr(joint + ".rotateOrder"), "worldMatrix": cmds.xform(joint, q=True, ws=True, m=True),
            "skinClusters": skin_clusters_for_joint(cmds, joint)}
