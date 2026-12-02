"""Network-node records for Toolkit-owned modules.

Existing ENV influences and skinClusters cannot be claimed as owned nodes.
Message connections provide identity across node renames; JSON remains a readable
fallback for diagnostics and file interchange.
"""
import json


def create_module_record(cmds, module_name, version, owned_nodes, *,
                         source_guides=None, rest_data="", input_attachments=None,
                         output_attachments=None):
    owned_nodes = list(dict.fromkeys(owned_nodes))
    # Maya may insert unitConversion nodes implicitly for angle/double plugs.
    # Own only conversions whose source and destination are both already-owned
    # module nodes; never claim a conversion that bridges to user scene data.
    owned_ids = {uid for node in owned_nodes for uid in (cmds.ls(node, uuid=True) or [])}
    conversions = set()
    for owned in tuple(owned_nodes):
        for candidate in cmds.listConnections(owned, source=True, destination=True,
                                               type="unitConversion") or []:
            if candidate in owned_nodes:
                continue
            source_nodes = cmds.listConnections(candidate, source=True, destination=False,
                                                plugs=False) or []
            destination_nodes = cmds.listConnections(candidate, source=False, destination=True,
                                                     plugs=False) or []
            source_owned = any((cmds.ls(node, uuid=True) or [None])[0] in owned_ids
                               for node in source_nodes)
            destination_owned = any((cmds.ls(node, uuid=True) or [None])[0] in owned_ids
                                    for node in destination_nodes)
            if source_owned and destination_owned:
                conversions.update(cmds.ls(candidate, long=True) or [candidate])
    owned_nodes.extend(sorted(conversions))
    owned_nodes = list(dict.fromkeys(owned_nodes))
    for node in owned_nodes:
        if not cmds.objExists(node):
            raise ValueError("소유 노드가 존재하지 않습니다: " + node)
        leaf = node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]
        if leaf.casefold().endswith("_env") or cmds.nodeType(node) == "skinCluster":
            raise ValueError("ENV 및 skinCluster는 Toolkit 모듈 소유 노드로 등록할 수 없습니다: " + node)
    name = module_name + "_MODULE_META"
    if cmds.objExists(name):
        raise RuntimeError("모듈 메타데이터가 이미 존재합니다: " + name)
    node = cmds.createNode("network", name=name)
    try:
        payloads = {
            "moduleName": module_name,
            "moduleVersion": str(version),
            "ownedNodesJson": json.dumps(owned_nodes, ensure_ascii=False),
            "sourceGuidesJson": json.dumps(list(source_guides or []), ensure_ascii=False),
            "restData": str(rest_data),
            "inputAttachmentsJson": json.dumps(input_attachments or {}, ensure_ascii=False),
            "outputAttachmentsJson": json.dumps(output_attachments or {}, ensure_ascii=False),
        }
        for attr, value in payloads.items():
            cmds.addAttr(node, longName=attr, dataType="string")
            cmds.setAttr(node + "." + attr, value, type="string")
        cmds.addAttr(node, longName="ownedNodes", attributeType="message", multi=True)
        for index, owned in enumerate(owned_nodes):
            cmds.connectAttr(owned + ".message", "%s.ownedNodes[%d]" % (node, index), force=False)
    except Exception:
        # This network node was created by this call and is the only node removed.
        if cmds.objExists(node):
            cmds.delete(node)
        raise
    return node


def inspect_module_record(cmds, metadata_node):
    if not cmds.objExists(metadata_node) or cmds.nodeType(metadata_node) != "network":
        raise ValueError("유효한 모듈 metadata network 노드가 아닙니다: " + metadata_node)
    result = {}
    for attr in ("moduleName", "moduleVersion", "ownedNodesJson", "sourceGuidesJson",
                 "restData", "inputAttachmentsJson", "outputAttachmentsJson"):
        if cmds.attributeQuery(attr, node=metadata_node, exists=True):
            result[attr] = cmds.getAttr(metadata_node + "." + attr) or ""
    result["ownedNodes"] = cmds.listConnections(metadata_node + ".ownedNodes", source=True,
                                                 destination=False, plugs=False, shapes=True) or []
    result["ownedNodes"] = [matches[0] if len(matches := (cmds.ls(node, long=True) or [])) == 1 else node
                             for node in result["ownedNodes"]]
    result["readOnly"] = True
    return result
