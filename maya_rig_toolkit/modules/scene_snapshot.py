"""Category based, selection-scoped Maya scene snapshot packages.

The package records node identity, hierarchy, transforms, readable scalar
attributes, exact plug connections, and optional skin weights. Applying a
package never creates, deletes, renames, or reparents nodes. Exact connections
are restored only in the separate connection category after endpoint, plug,
conflict, reference, and cycle preflight. Skin weights use Maya
deformerWeights XML and require matching existing geometry and influences.
"""
from __future__ import annotations

import json
import hashlib
import os
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from maya_rig_toolkit.core.dg_utils import would_create_cycle

SCHEMA_VERSION = 1
CATEGORIES = ("joints", "controllers", "constraints", "skinClusters", "dgNodes", "dagNodes", "connections")


def _uuid(cmds, node):
    values = cmds.ls(node, uuid=True) or []
    return values[0] if len(values) == 1 else None


def _node_by_uuid(cmds, node_uuid):
    if not node_uuid:
        return None
    matches = cmds.ls(node_uuid, long=True) or []
    if len(matches) != 1:
        return None
    node = matches[0]
    return node if _uuid(cmds, node) == node_uuid else None


def _safe_value(cmds, plug):
    try:
        value = cmds.getAttr(plug)
        if isinstance(value, (int, float, str, bool)) or value is None:
            return value
        if isinstance(value, (list, tuple)):
            if len(value) == 1 and isinstance(value[0], (tuple, list)):
                value = value[0]
            return list(value) if all(isinstance(v, (int, float, str, bool)) or v is None for v in value) else None
    except (RuntimeError, TypeError, ValueError):
        pass
    return None


def _attributes(cmds, node):
    result = {}
    for attr in cmds.listAttr(node, read=True, scalar=True) or []:
        if attr in {"message", "caching", "isHistoricallyInteresting"}:
            continue
        plug = node + "." + attr
        value = _safe_value(cmds, plug)
        if value is not None:
            result[attr] = value
    return result


def _split_plug(plug):
    node, separator, attribute = plug.partition(".")
    return (node, attribute) if separator else (node, "")


def _connection_signature(cmds, node):
    """Capture incident DG edges with stable node identity and direction."""
    raw = cmds.listConnections(node, source=True, destination=True,
                               connections=True, plugs=True) or []
    signature = []
    for index in range(0, len(raw) - 1, 2):
        left_node, left_attr = _split_plug(raw[index])
        right_node, right_attr = _split_plug(raw[index + 1])
        # With connections=True, Maya returns the queried node's plug first in each pair.
        local_node, local_attr, other_node, other_attr = left_node, left_attr, right_node, right_attr
        try:
            if cmds.isConnected(local_node + "." + local_attr, other_node + "." + other_attr):
                direction = "outgoing"
            elif cmds.isConnected(other_node + "." + other_attr, local_node + "." + local_attr):
                direction = "incoming"
            else:
                direction = "unknown"
        except RuntimeError:
            direction = "unknown"
        resolved_other = cmds.ls(other_node, long=True) or [other_node]
        signature.append({
            "localAttribute": local_attr,
            "direction": direction,
            "otherUuid": _uuid(cmds, resolved_other[0]) if len(resolved_other) == 1 else None,
            "otherNode": resolved_other[0] if len(resolved_other) == 1 else other_node,
            "otherAttribute": other_attr,
        })
    return sorted(signature, key=lambda item: (item["localAttribute"], item["direction"],
                                                item["otherUuid"] or item["otherNode"],
                                                item["otherAttribute"]))


def _node_record(cmds, node):
    record = {"name": node, "uuid": _uuid(cmds, node), "type": cmds.nodeType(node),
              "attributes": _attributes(cmds, node), "userAttributes": {}}
    for attr in cmds.listAttr(node, userDefined=True) or []:
        value = _safe_value(cmds, node + "." + attr)
        if value is not None:
            record["userAttributes"][attr] = value
    kind = cmds.nodeType(node)
    if (cmds.objectType(node, isAType="dagNode") and kind in {"transform", "joint"}) or not cmds.objectType(node, isAType="dagNode"):
        record["connectionSignature"] = _connection_signature(cmds, node)
    if kind.endswith("Constraint") or kind == "skinCluster":
        record["connections"] = cmds.listConnections(
            node, source=True, destination=True, connections=True, plugs=True) or []
    if cmds.objectType(node, isAType="dagNode"):
        record["parent"] = (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
        if cmds.nodeType(node) in ("transform", "joint"):
            record["localMatrix"] = cmds.xform(node, query=True, objectSpace=True, matrix=True)
            record["worldMatrix"] = cmds.xform(node, query=True, worldSpace=True, matrix=True)
            record["transformChannels"] = {
                attr: list(cmds.getAttr(node + "." + attr)[0])
                for attr in ("translate", "rotate")
            }
        if cmds.nodeType(node) == "joint":
            record["jointOrient"] = list(cmds.getAttr(node + ".jointOrient")[0])
            record["rotateOrder"] = cmds.getAttr(node + ".rotateOrder")
    return record


def _mesh_topology_signature(cmds, node):
    """Return a stable topology-only signature for supported polygon meshes."""
    if cmds.nodeType(node) != "mesh":
        return None
    vertices = cmds.polyEvaluate(node, vertex=True)
    polygons = cmds.polyEvaluate(node, face=True)
    face_data = cmds.polyInfo(node, faceToVertex=True) or []
    digest = hashlib.sha256("\n".join(face_data).encode("utf-8")).hexdigest()
    return {"vertices": int(vertices), "polygons": int(polygons), "facesSha256": digest}


def _node_identity(record):
    return record.get("uuid") or record.get("name")


def _read_weight_signature(xml_data, geometries, influences):
    """Parse deformerWeights XML into UUID-keyed sparse vertex-weight maps."""
    def aliases(records):
        result = {}
        for record in records:
            name = record["name"]
            leaf = name.rsplit("|", 1)[-1]
            for alias in {name, leaf, leaf.rsplit(":", 1)[-1]}:
                result.setdefault(alias, set()).add(_node_identity(record))
        return result

    geometry_aliases = aliases(geometries)
    influence_aliases = aliases(influences)

    def resolve(mapping, alias, label):
        matches = mapping.get(alias, set())
        if len(matches) != 1:
            raise ValueError("%s 식별자가 없거나 모호합니다: %s" % (label, alias))
        return next(iter(matches))

    try:
        root = ET.fromstring(xml_data)
    except ET.ParseError as exc:
        raise ValueError("Skin 웨이트 XML을 읽을 수 없습니다: %s" % exc) from exc
    signature = {}
    for block in root.findall("weights"):
        influence_id = resolve(influence_aliases, block.get("source", ""), "influence")
        geometry_id = resolve(geometry_aliases, block.get("shape", ""), "geometry")
        key = (influence_id, geometry_id)
        values = {int(point.get("index")): float(point.get("value"))
                  for point in block.findall("point")}
        signature[key] = {"default": float(block.get("defaultValue", 0.0)), "values": values}
    return signature


def _weight_differences(saved, current, tolerance=1e-5, sample_limit=12):
    differences = []
    for key in sorted(set(saved) | set(current)):
        saved_block = saved.get(key, {"default": 0.0, "values": {}})
        current_block = current.get(key, {"default": 0.0, "values": {}})
        indices = set(saved_block["values"]) | set(current_block["values"])
        indices.update(set(current_block["values"]) ^ set(saved_block["values"]))
        # A block-level default difference affects any unlisted component.
        for index in indices:
            before = saved_block["values"].get(index, saved_block["default"])
            after = current_block["values"].get(index, current_block["default"])
            if abs(before - after) > tolerance:
                differences.append({"influence": key[0], "geometry": key[1],
                                    "componentIndex": index, "saved": before, "current": after})
        if abs(saved_block["default"] - current_block["default"]) > tolerance:
            differences.append({"influence": key[0], "geometry": key[1],
                                "componentIndex": None,
                                "savedDefault": saved_block["default"],
                                "currentDefault": current_block["default"]})
    return {"count": len(differences), "sample": differences[:sample_limit]}


def _selection_scope(cmds, selection=None):
    selection = selection if selection is not None else (cmds.ls(selection=True, long=True) or [])
    if not selection:
        raise ValueError("Outliner에서 저장할 노드 또는 그룹을 먼저 선택하세요.")
    roots = []
    for item in selection:
        matches = cmds.ls(item, long=True) or []
        if len(matches) != 1:
            raise ValueError("선택 항목을 고유하게 찾을 수 없습니다: " + str(item))
        roots.append(matches[0])
    nodes = set(roots)
    for root in roots:
        # Outliner can expose dependency nodes (constraints, skinClusters, DG
        # utilities) alongside DAG objects. Only DAG roots have descendants.
        if cmds.objectType(root, isAType="dagNode"):
            nodes.update(cmds.listRelatives(root, allDescendents=True, fullPath=True) or [])
    return roots, nodes


def record_matches_scope(record, scope_paths, scope_uuids):
    """Return whether a saved node is selected directly or through one DG edge."""
    if record.get("category") == "connections":
        return record.get("sourceUuid") in scope_uuids or record.get("destinationUuid") in scope_uuids
    if record.get("name") in scope_paths:
        return True
    node_uuid = record.get("uuid")
    if node_uuid and node_uuid in scope_uuids:
        return True
    return any(edge.get("otherUuid") in scope_uuids
               for edge in record.get("connectionSignature", []))


def scope_package_to_selection(cmds, snapshot, selection=None):
    """Filter a package to selected DAG roots, descendants, and directly linked DG nodes.

    An explicit Outliner selection is required so restore/compare never silently
    expands to the entire package. UUID matching keeps the scope stable when a
    selected node was renamed after capture.
    """
    selection = selection if selection is not None else (cmds.ls(selection=True, long=True) or [])
    if not selection:
        raise ValueError("Outliner에서 snapshot 대상 노드나 그룹을 먼저 선택하세요. 선택이 없으면 전체 패키지를 처리하지 않습니다.")
    roots, scope = _selection_scope(cmds, selection)
    scope_uuids = set()
    for node in scope:
        values = cmds.ls(node, uuid=True) or []
        if len(values) == 1:
            scope_uuids.add(values[0])
    scoped = dict(snapshot)
    scoped["categories"] = {
        category: [record for record in snapshot.get("categories", {}).get(category, [])
                   if record_matches_scope(record, scope, scope_uuids)]
        for category in CATEGORIES
    }
    scoped["selectionScope"] = {"roots": roots, "uuids": sorted(scope_uuids)}
    return scoped


def _connection_records(categories):
    """Build unique, directional plug edges from captured node signatures."""
    result, seen = [], set()
    for category, records in categories.items():
        if category == "connections":
            continue
        for record in records:
            local_uuid, local_name = record.get("uuid"), record.get("name")
            for edge in record.get("connectionSignature", []):
                direction = edge.get("direction")
                other_uuid, other_name = edge.get("otherUuid"), edge.get("otherNode")
                if direction == "outgoing":
                    source_uuid, source_name = local_uuid, local_name
                    source_attr = edge.get("localAttribute")
                    destination_uuid, destination_name = other_uuid, other_name
                    destination_attr = edge.get("otherAttribute")
                elif direction == "incoming":
                    source_uuid, source_name = other_uuid, other_name
                    source_attr = edge.get("otherAttribute")
                    destination_uuid, destination_name = local_uuid, local_name
                    destination_attr = edge.get("localAttribute")
                else:
                    continue
                if not source_attr or not destination_attr:
                    continue
                key = (source_uuid or source_name, source_attr,
                       destination_uuid or destination_name, destination_attr)
                if key in seen:
                    continue
                seen.add(key)
                result.append({
                    "category": "connections",
                    "sourceUuid": source_uuid, "sourceNode": source_name,
                    "sourceAttribute": source_attr,
                    "destinationUuid": destination_uuid, "destinationNode": destination_name,
                    "destinationAttribute": destination_attr,
                })
    return result


def capture_selection(cmds, selection=None, include_skin_weights=True):
    """Capture selected Outliner roots and descendants into category records."""
    roots, scope = _selection_scope(cmds, selection)
    records = {category: [] for category in CATEGORIES}
    dag_scope = {node for node in scope if cmds.objectType(node, isAType="dagNode")}
    for node in sorted(scope):
        kind = cmds.nodeType(node)
        if kind == "joint":
            category = "joints"
        elif kind == "transform" and node.rsplit("|", 1)[-1].split(":")[-1].casefold().endswith("_ctl"):
            category = "controllers"
        elif cmds.objectType(node, isAType="dagNode"):
            category = "dagNodes"
        else:
            continue
        records[category].append(_node_record(cmds, node))

    constraint_types = {"pointConstraint", "orientConstraint", "parentConstraint",
                        "poleVectorConstraint", "aimConstraint", "scaleConstraint",
                        "geometryConstraint", "normalConstraint", "tangentConstraint"}
    constraint_nodes = set()
    dependency_nodes = {node for node in scope
                        if cmds.objExists(node)
                        and not cmds.objectType(node, isAType="dagNode")
                        and cmds.nodeType(node) not in constraint_types | {"skinCluster"}}
    for node in dag_scope:
        for connected in cmds.listConnections(node, source=True, destination=True) or []:
            if not cmds.objExists(connected):
                continue
            kind = cmds.nodeType(connected)
            if kind in constraint_types:
                constraint_nodes.add(connected)
            elif kind != "skinCluster" and not cmds.objectType(connected, isAType="dagNode"):
                leaf = connected.rsplit("|", 1)[-1]
                if not leaf.startswith(("default", "initial", "MayaNodeEditor", "ngSkinToolsData")) and leaf not in {
                        "time1", "ikSystem", "renderPartition", "characterPartition"}:
                    dependency_nodes.add(connected)
    for node in sorted(scope):
        if cmds.objExists(node) and cmds.nodeType(node) in constraint_types:
            constraint_nodes.add(node)
    records["constraints"] = [_node_record(cmds, node) for node in sorted(constraint_nodes)]
    records["dgNodes"] = [_node_record(cmds, node) for node in sorted(dependency_nodes)]

    skin_nodes = set()
    skin_nodes.update(node for node in scope if cmds.nodeType(node) == "skinCluster")
    for node in dag_scope:
        skin_nodes.update(cmds.listConnections(node, source=True, destination=True, type="skinCluster") or [])
    for skin in sorted(skin_nodes):
        geometry = cmds.skinCluster(skin, query=True, geometry=True) or []
        influences = cmds.skinCluster(skin, query=True, influence=True) or []
        geometry_paths = [cmds.ls(item, long=True)[0] for item in geometry if cmds.ls(item, long=True)]
        influence_paths = [cmds.ls(item, long=True)[0] for item in influences if cmds.ls(item, long=True)]
        records["skinClusters"].append({
            "name": skin, "uuid": _uuid(cmds, skin), "type": "skinCluster",
            "attributes": _attributes(cmds, skin),
            "connectionSignature": _connection_signature(cmds, skin),
            "connections": cmds.listConnections(skin, source=True, destination=True,
                                                connections=True, plugs=True) or [],
            "geometry": [{"name": item, "uuid": _uuid(cmds, item),
                          "topology": _mesh_topology_signature(cmds, item)} for item in geometry_paths],
            "influences": [{"name": item, "uuid": _uuid(cmds, item)} for item in influence_paths],
            "weightsIncluded": bool(include_skin_weights),
        })

    records["connections"] = _connection_records(records)
    return {"schemaVersion": SCHEMA_VERSION, "packageType": "maya_scene_snapshot",
            "mayaVersion": cmds.about(version=True), "capturedAtUtc": datetime.now(timezone.utc).isoformat(),
            "roots": roots, "categories": records, "skinWeightFiles": []}


def filter_package_categories(snapshot, categories):
    """Return a shallow package copy containing only explicitly chosen categories.

    Keeping empty category keys preserves the package schema. Connection edges
    are independent records, so callers can save them without also saving the
    node-value categories.
    """
    selected = tuple(dict.fromkeys(categories))
    unknown = set(selected) - set(CATEGORIES)
    if unknown:
        raise ValueError("알 수 없는 snapshot 카테고리입니다: " + ", ".join(sorted(unknown)))
    if not selected:
        raise ValueError("저장할 snapshot 카테고리를 하나 이상 선택하세요.")
    result = dict(snapshot)
    source = snapshot.get("categories", {})
    result["categories"] = {
        category: list(source.get(category, [])) if category in selected else []
        for category in CATEGORIES
    }
    result["includedCategories"] = list(selected)
    return result


def save_package(cmds, snapshot, path):
    """Write a new .mrtpkg zip with JSON manifest and optional weight XML."""
    path = os.path.abspath(path)
    if not path.lower().endswith(".mrtpkg"):
        path += ".mrtpkg"
    if os.path.exists(path):
        raise FileExistsError("기존 snapshot을 덮어쓰지 않습니다. 다른 파일명을 선택하세요: " + path)
    directory = os.path.dirname(path)
    with tempfile.TemporaryDirectory(dir=directory) as temporary:
        weight_entries = []
        for index, record in enumerate(snapshot["categories"].get("skinClusters", [])):
            if not record.get("weightsIncluded"):
                continue
            filename = "skin_weights_%03d.xml" % index
            try:
                cmds.deformerWeights(filename, export=True, deformer=record["name"], path=temporary)
            except (RuntimeError, TypeError) as exc:
                raise RuntimeError("skinCluster 웨이트 내보내기 실패 (%s): %s" % (record["name"], exc)) from exc
            exported = os.path.join(temporary, filename)
            if not os.path.isfile(exported):
                raise RuntimeError("Maya가 skinCluster 웨이트 파일을 생성하지 않았습니다: " + record["name"])
            record["weightsFile"] = filename
            weight_entries.append(filename)
        snapshot["skinWeightFiles"] = weight_entries
        manifest = os.path.join(temporary, "snapshot.json")
        with open(manifest, "w", encoding="utf-8") as stream:
            json.dump(snapshot, stream, ensure_ascii=False, indent=2)
        descriptor = None
        package_created = False
        try:
            flags = os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_BINARY", 0)
            descriptor = os.open(path, flags, 0o666)
            package_created = True
            with os.fdopen(descriptor, "w+b") as package_stream:
                descriptor = None
                with zipfile.ZipFile(package_stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                    archive.write(manifest, "snapshot.json")
                    for filename in weight_entries:
                        archive.write(os.path.join(temporary, filename), filename)
                package_stream.flush()
                os.fsync(package_stream.fileno())
        except Exception as exc:
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except OSError:
                    pass
            if package_created:
                try:
                    os.remove(path)
                except OSError as cleanup_error:
                    raise RuntimeError(
                        "Snapshot 패키지 저장에 실패했고 불완전한 파일을 지우지 못했습니다: %s (%s)"
                        % (path, cleanup_error)
                    ) from exc
            raise
    return path


def load_package(path):
    with zipfile.ZipFile(path, "r") as archive:
        names = set(archive.namelist())
        if "snapshot.json" not in names:
            raise ValueError("snapshot.json이 없는 패키지입니다.")
        data = json.loads(archive.read("snapshot.json").decode("utf-8"))
        if data.get("schemaVersion") != SCHEMA_VERSION or data.get("packageType") != "maya_scene_snapshot":
            raise ValueError("지원하지 않는 scene snapshot 형식입니다.")
        for filename in data.get("skinWeightFiles", []):
            if filename not in names or os.path.basename(filename) != filename:
                raise ValueError("skin weight 파일이 없거나 잘못된 경로입니다: " + filename)
    data.setdefault("categories", {})
    for category in CATEGORIES:
        data["categories"].setdefault(category, [])
    data["_packagePath"] = os.path.abspath(path)
    return data


def _resolve_connection_node(cmds, node_uuid, node_name):
    node = _node_by_uuid(cmds, node_uuid)
    if node:
        return node
    matches = cmds.ls(node_name, long=True) or [] if node_name else []
    return matches[0] if len(matches) == 1 else None


def _connection_plugs(cmds, record):
    source = _resolve_connection_node(cmds, record.get("sourceUuid"), record.get("sourceNode"))
    destination = _resolve_connection_node(cmds, record.get("destinationUuid"), record.get("destinationNode"))
    if not source or not destination:
        return None, None
    return (source + "." + record["sourceAttribute"],
            destination + "." + record["destinationAttribute"])


def _is_referenced_node(cmds, node):
    try:
        return bool(cmds.referenceQuery(node, isNodeReferenced=True))
    except RuntimeError:
        return False


def _protected_connection_reason(cmds, node):
    """Keep skinCluster graph and skin-bound ENV joints outside generic reconnection."""
    node_type = cmds.nodeType(node)
    if node_type == "skinCluster":
        return "SkinCluster 입력/출력 연결은 generic DG 복원에서 변경하지 않습니다. 웨이트 복원 카테고리만 사용하세요."
    leaf = node.rsplit("|", 1)[-1].rsplit(":", 1)[-1].casefold()
    if node_type == "joint" and (leaf.endswith("_env") or
            cmds.listConnections(node, source=True, destination=True, type="skinCluster")):
        return "ENV 또는 skinCluster 영향 joint 연결은 generic DG 복원에서 변경하지 않습니다."
    return None


def compare_package(cmds, snapshot, categories=None):
    """Read-only compare by UUID first, then exact full DAG path/name."""
    categories = categories or CATEGORIES
    issues = []
    for category in categories:
        for saved in snapshot.get("categories", {}).get(category, []):
            if category == "connections":
                source, destination = _connection_plugs(cmds, saved)
                if not source or not destination:
                    issues.append({"category": category, "node": saved.get("sourceNode", "(missing endpoint)"),
                                   "kind": "connection_endpoint_missing"})
                elif not cmds.objExists(source) or not cmds.objExists(destination):
                    issues.append({"category": category, "node": source + " -> " + destination,
                                   "kind": "connection_plug_missing"})
                elif not cmds.isConnected(source, destination):
                    issues.append({"category": category, "node": source + " -> " + destination,
                                   "kind": "connection_missing"})
                continue
            node = _node_by_uuid(cmds, saved.get("uuid"))
            matches = [node] if node else (cmds.ls(saved["name"], long=True) or [])
            if len(matches) != 1:
                issues.append({"category": category, "node": saved["name"],
                               "kind": "missing_or_ambiguous", "matches": matches})
                continue
            node = matches[0]
            if cmds.nodeType(node) != saved["type"]:
                issues.append({"category": category, "node": node, "kind": "type_changed"})
                continue
            if "parent" in saved:
                parent = (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
                if parent != saved["parent"]:
                    issues.append({"category": category, "node": node, "kind": "parent_changed",
                                   "saved": saved["parent"], "current": parent})
            if cmds.nodeType(node) in {"transform", "joint"}:
                for matrix_key, world_space in (("localMatrix", False), ("worldMatrix", True)):
                    if matrix_key not in saved:
                        continue
                    current_matrix = cmds.xform(node, query=True, worldSpace=world_space,
                                                objectSpace=not world_space, matrix=True)
                    expected_matrix = saved[matrix_key]
                    if any(abs(float(a) - float(b)) > 1e-5
                           for a, b in zip(current_matrix, expected_matrix)):
                        issues.append({"category": category, "node": node,
                                       "kind": "world_matrix_changed" if world_space else "local_matrix_changed",
                                       "saved": expected_matrix, "current": current_matrix})
            for attr, expected in saved.get("transformChannels", {}).items():
                current = list(cmds.getAttr(node + "." + attr)[0])
                if any(abs(float(a) - float(b)) > 1e-5 for a, b in zip(current, expected)):
                    issues.append({"category": category, "node": node, "kind": "transform_changed",
                                   "attribute": attr, "saved": expected, "current": current})
            if "jointOrient" in saved:
                current = list(cmds.getAttr(node + ".jointOrient")[0])
                if any(abs(float(a) - float(b)) > 1e-5 for a, b in zip(current, saved["jointOrient"])):
                    issues.append({"category": category, "node": node, "kind": "joint_orientation_changed"})
            if "rotateOrder" in saved and cmds.getAttr(node + ".rotateOrder") != saved["rotateOrder"]:
                issues.append({"category": category, "node": node, "kind": "rotate_order_changed"})
            if "connectionSignature" in saved:
                current_connections = _connection_signature(cmds, node)
                if current_connections != saved["connectionSignature"]:
                    issues.append({"category": category, "node": node, "kind": "connections_changed",
                                   "saved": saved["connectionSignature"],
                                   "current": current_connections})
            if category == "skinClusters":
                current_geometry = []
                for geometry in cmds.skinCluster(node, query=True, geometry=True) or []:
                    paths = cmds.ls(geometry, long=True) or [geometry]
                    current_geometry.append({"name": paths[0], "uuid": _uuid(cmds, paths[0]),
                                             "topology": _mesh_topology_signature(cmds, paths[0])})
                saved_geometry = saved.get("geometry", [])
                saved_geo_ids = {item.get("uuid") or item["name"] for item in saved_geometry}
                current_geo_ids = {item.get("uuid") or item["name"] for item in current_geometry}
                if saved_geo_ids != current_geo_ids:
                    issues.append({"category": category, "node": node, "kind": "skin_geometry_changed",
                                   "saved": sorted(saved_geo_ids), "current": sorted(current_geo_ids)})
                else:
                    saved_topology = {item.get("uuid") or item["name"]: item.get("topology")
                                      for item in saved_geometry}
                    current_topology = {item.get("uuid") or item["name"]: item.get("topology")
                                        for item in current_geometry}
                    if saved_topology != current_topology:
                        issues.append({"category": category, "node": node, "kind": "skin_topology_changed"})
                current_influences = []
                for influence in cmds.skinCluster(node, query=True, influence=True) or []:
                    paths = cmds.ls(influence, long=True) or [influence]
                    current_influences.append({"name": paths[0], "uuid": _uuid(cmds, paths[0])})
                saved_influence_ids = {item.get("uuid") or item["name"] for item in saved.get("influences", [])}
                current_influence_ids = {item.get("uuid") or item["name"] for item in current_influences}
                if saved_influence_ids != current_influence_ids:
                    issues.append({"category": category, "node": node, "kind": "skin_influences_changed",
                                   "saved": sorted(saved_influence_ids), "current": sorted(current_influence_ids)})
                weight_file = saved.get("weightsFile")
                package_path = snapshot.get("_packagePath")
                if weight_file and package_path:
                    try:
                        with zipfile.ZipFile(package_path, "r") as archive:
                            saved_xml = archive.read(weight_file)
                        with tempfile.TemporaryDirectory() as temporary:
                            current_filename = "current_weights.xml"
                            cmds.deformerWeights(current_filename, export=True, deformer=node, path=temporary)
                            with open(os.path.join(temporary, current_filename), "rb") as stream:
                                current_xml = stream.read()
                        saved_weights = _read_weight_signature(
                            saved_xml, saved_geometry, saved.get("influences", []))
                        current_weights = _read_weight_signature(
                            current_xml, current_geometry, current_influences)
                        weight_diff = _weight_differences(saved_weights, current_weights)
                        if weight_diff["count"]:
                            issues.append({"category": category, "node": node,
                                           "kind": "skin_weights_changed", **weight_diff})
                    except Exception as exc:
                        issues.append({"category": category, "node": node,
                                       "kind": "skin_weights_compare_failed", "reason": str(exc)})
            current_attrs = _attributes(cmds, node)
            for attr, expected in saved.get("attributes", {}).items():
                if attr in current_attrs and current_attrs[attr] != expected:
                    issues.append({"category": category, "node": node, "kind": "attribute_changed",
                                   "attribute": attr, "saved": expected, "current": current_attrs[attr]})
            current_user = {attr: _safe_value(cmds, node + "." + attr)
                            for attr in saved.get("userAttributes", {}) if cmds.objExists(node + "." + attr)}
            for attr, expected in saved.get("userAttributes", {}).items():
                if attr in current_user and current_user[attr] != expected:
                    issues.append({"category": category, "node": node, "kind": "user_attribute_changed",
                                   "attribute": attr, "saved": expected, "current": current_user[attr]})
    return issues


def _find_node(cmds, record):
    by_uuid = _node_by_uuid(cmds, record.get("uuid"))
    matches = [by_uuid] if by_uuid else (cmds.ls(record["name"], long=True) or [])
    return matches[0] if len(matches) == 1 else None


def _normalise_attr_value(value):
    """Flatten Maya's one-element compound return wrapper for JSON values."""
    if isinstance(value, (tuple, list)) and len(value) == 1 and isinstance(value[0], (tuple, list)):
        return list(value[0])
    return value


def _set_attr_value(cmds, plug, value, attr_type=None):
    """Write a captured scalar or supported compound attribute value."""
    attr_type = attr_type or cmds.getAttr(plug, type=True)
    value = _normalise_attr_value(value)
    if attr_type == "string":
        cmds.setAttr(plug, value or "", type="string")
    elif attr_type in {"double2", "double3", "float2", "float3", "long2", "long3", "short2", "short3"}:
        cmds.setAttr(plug, *value, type=attr_type)
    elif isinstance(value, (tuple, list)):
        cmds.setAttr(plug, *value)
    else:
        cmds.setAttr(plug, value)


def _values_equal(left, right, tolerance=1e-6):
    left, right = _normalise_attr_value(left), _normalise_attr_value(right)
    if isinstance(left, (tuple, list)) and isinstance(right, (tuple, list)):
        return len(left) == len(right) and all(_values_equal(a, b, tolerance) for a, b in zip(left, right))
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return abs(float(left) - float(right)) <= tolerance
    return left == right


def _import_weight_file(cmds, filename, node, directory):
    cmds.deformerWeights(filename, im=True, deformer=node, path=directory, method="index")


def preview_apply(cmds, snapshot, categories):
    """Preflight existing-node values and exact saved connections without editing the scene."""
    plan, issues, skipped = [], [], []
    for category in categories:
        for record in snapshot.get("categories", {}).get(category, []):
            if category == "connections":
                source, destination = _connection_plugs(cmds, record)
                label = "%s -> %s" % (source or record.get("sourceNode", "?"),
                                       destination or record.get("destinationNode", "?"))
                if not source or not destination:
                    issues.append({"node": label, "reason": "연결 끝점 노드를 UUID/전체 경로로 고유하게 찾을 수 없습니다."})
                    continue
                if not cmds.objExists(source) or not cmds.objExists(destination):
                    issues.append({"node": label, "reason": "저장된 연결 플러그가 현재 씬에 없습니다."})
                    continue
                source_node, destination_node = source.rsplit(".", 1)[0], destination.rsplit(".", 1)[0]
                if _is_referenced_node(cmds, source_node) or _is_referenced_node(cmds, destination_node):
                    issues.append({"node": label, "reason": "Reference 소속 노드의 연결은 복원하지 않습니다."})
                    continue
                protected_reason = (_protected_connection_reason(cmds, source_node) or
                                    _protected_connection_reason(cmds, destination_node))
                if protected_reason:
                    skipped.append({"category": category, "node": label, "reason": protected_reason})
                    continue
                if cmds.isConnected(source, destination):
                    skipped.append({"category": category, "node": label, "reason": "이미 저장된 연결과 같습니다."})
                    continue
                if cmds.getAttr(destination, lock=True):
                    issues.append({"node": label, "reason": "목적지 플러그가 잠겨 있습니다."})
                    continue
                incoming = cmds.listConnections(destination, source=True, destination=False,
                                                plugs=True) or []
                if incoming:
                    issues.append({"node": label, "reason": "목적지 플러그에 다른 입력이 연결되어 있습니다: " + ", ".join(incoming)})
                    continue
                source_type, destination_type = cmds.getAttr(source, type=True), cmds.getAttr(destination, type=True)
                if source_type != destination_type:
                    issues.append({"node": label, "reason": "소스와 목적지 플러그 자료형이 호환되지 않습니다: %s -> %s" % (source_type, destination_type)})
                    continue
                if would_create_cycle(source, destination):
                    issues.append({"node": label, "reason": "기존 DG 입력 경로에서 순환이 예상되어 연결하지 않습니다."})
                    continue
                plan.append({"category": category, "node": label,
                             "connection": {"source": source, "destination": destination}})
                continue
            node = _find_node(cmds, record)
            if not node or cmds.nodeType(node) != record["type"]:
                issues.append({"node": record["name"], "reason": "노드가 없거나 타입이 일치하지 않습니다."})
                continue
            try:
                is_referenced = bool(cmds.referenceQuery(node, isNodeReferenced=True))
            except RuntimeError:
                is_referenced = False
            if is_referenced:
                issues.append({"node": node, "reason": "Maya reference 소속 노드는 snapshot 복원 대상이 아닙니다. 원본 reference를 수정한 뒤 갱신하세요."})
                continue
            if category == "joints" and (
                    node.rsplit("|", 1)[-1].rsplit(":", 1)[-1].casefold().endswith("_env") or
                    cmds.listConnections(node, source=True, destination=True, type="skinCluster")):
                issues.append({"node": node, "reason": "ENV 또는 skinCluster 영향 joint는 이 복원 경로에서 변경하지 않습니다."})
                continue
            if category == "joints" and record.get("jointOrient") is not None:
                saved_orient = record["jointOrient"]
                current_orient = cmds.getAttr(node + ".jointOrient")[0]
                if any(abs(float(a) - float(b)) > 1e-5 for a, b in zip(current_orient, saved_orient)):
                    issues.append({"node": node, "reason": "jointOrient가 snapshot과 달라 joint 포즈 복원을 중단합니다."})
                    continue
            if record.get("parent") is not None:
                parent = (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
                if parent != record["parent"]:
                    issues.append({"node": node, "reason": "부모 계층이 바뀌어 복원을 중단합니다."})
                    continue
            if category == "controllers":
                restorable_attributes = record.get("userAttributes", {})
            elif category in ("constraints", "dgNodes"):
                restorable_attributes = record.get("attributes", {})
            else:
                restorable_attributes = {}
            for attr, value in restorable_attributes.items():
                plug = node + "." + attr
                if not cmds.objExists(plug):
                    skipped.append({"category": category, "node": node, "attribute": attr,
                                    "reason": "현재 노드에 저장된 속성이 없습니다."})
                    continue
                if attr in {"translate", "rotate", "scale", "visibility"} or attr.startswith(("translate", "rotate", "scale")):
                    continue
                if cmds.getAttr(plug, lock=True):
                    skipped.append({"category": category, "node": node, "attribute": attr,
                                    "reason": "속성이 잠겨 있습니다."})
                    continue
                if cmds.keyframe(plug, query=True, keyframeCount=True) or 0:
                    skipped.append({"category": category, "node": node, "attribute": attr,
                                    "reason": "속성에 애니메이션 키가 있습니다."})
                    continue
                if cmds.listConnections(plug, source=True, destination=False):
                    skipped.append({"category": category, "node": node, "attribute": attr,
                                    "reason": "속성에 입력 연결이 있습니다."})
                    continue
                plan.append({"category": category, "node": node, "attribute": attr, "value": value})
            if category in ("joints", "controllers", "dagNodes") and "localMatrix" in record:
                for channel in ("translateX", "translateY", "translateZ", "rotateX", "rotateY", "rotateZ"):
                    plug = node + "." + channel
                    if cmds.getAttr(plug, lock=True) or cmds.listConnections(plug, source=True, destination=False) or cmds.keyframe(plug, query=True, keyframeCount=True):
                        issues.append({"node": node, "reason": "변환 채널이 잠김/연결/키 상태여서 안전 복원 불가: " + channel})
                        break
                else:
                    plan.append({"category": category, "node": node,
                                 "transform": record.get("transformChannels", {})})
            if category == "skinClusters":
                weight_file = record.get("weightsFile")
                package_path = snapshot.get("_packagePath")
                if not weight_file or not package_path:
                    issues.append({"node": node, "reason": "패키지에 웨이트 XML이 없거나 파일 경로가 지정되지 않았습니다."})
                    continue
                try:
                    with zipfile.ZipFile(package_path, "r") as archive:
                        if weight_file not in archive.namelist():
                            raise ValueError("웨이트 XML 누락")
                except (OSError, zipfile.BadZipFile, ValueError) as exc:
                    issues.append({"node": node, "reason": "웨이트 XML 확인 실패: " + str(exc)})
                    continue
                geometry_now = cmds.skinCluster(node, query=True, geometry=True) or []
                influence_now = cmds.skinCluster(node, query=True, influence=True) or []
                saved_geometry = record.get("geometry", [])
                saved_influences = record.get("influences", [])
                now_geo = [cmds.ls(item, long=True)[0] for item in geometry_now if cmds.ls(item, long=True)]
                now_inf = [cmds.ls(item, long=True)[0] for item in influence_now if cmds.ls(item, long=True)]
                if len(now_geo) != len(saved_geometry) or len(now_inf) != len(saved_influences):
                    issues.append({"node": node, "reason": "geometry/influence 수가 snapshot과 다릅니다."})
                    continue
                identity_ok = all(_uuid(cmds, current) == saved.get("uuid")
                                  for current, saved in zip(now_geo, saved_geometry))
                influence_ok = {_uuid(cmds, item) for item in now_inf} == {
                    item.get("uuid") for item in saved_influences}
                topology_ok = all(_mesh_topology_signature(cmds, current) == saved.get("topology")
                                  for current, saved in zip(now_geo, saved_geometry))
                if not identity_ok or not influence_ok or not topology_ok:
                    issues.append({"node": node, "reason": "geometry identity/topology 또는 influence UUID가 달라 웨이트 적용을 중단합니다."})
                    continue
                plan.append({"category": category, "node": node, "weightsFile": weight_file})
    return {"plan": plan, "issues": issues, "skipped": skipped,
            "canApply": bool(plan) and not issues, "sceneChanged": False}


def preview_safe_categories(cmds, snapshot, categories=None):
    """Choose restorable categories independently, then preflight their union.

    A blocked category (for example, a keyed controller category or an ENV
    joint category) does not prevent unrelated safe categories from being
    restored. The returned combined preview is the exact plan passed to
    ``apply_package``; callers must show both applicable and blocked categories
    to the user before applying it.
    """
    categories = tuple(CATEGORIES if categories is None else categories)
    per_category = {}
    applicable = []
    blocked = []
    unchanged = []
    for category in categories:
        if not snapshot.get("categories", {}).get(category):
            continue
        preview = preview_apply(cmds, snapshot, [category])
        per_category[category] = preview
        if preview.get("canApply") and preview.get("plan"):
            applicable.append(category)
        elif preview.get("issues"):
            blocked.append(category)
        else:
            unchanged.append(category)
    combined = (preview_apply(cmds, snapshot, applicable) if applicable else
                {"plan": [], "issues": [], "skipped": [], "canApply": False,
                 "sceneChanged": False})
    if applicable and not combined.get("canApply"):
        # Inter-category dependencies can invalidate individually valid plans.
        blocked.extend(applicable)
        applicable = []
    return {"applyCategories": applicable, "blockedCategories": blocked,
            "unchangedCategories": unchanged, "perCategory": per_category,
            "preview": combined, "canApply": bool(applicable) and combined.get("canApply"),
            "sceneChanged": False}


def apply_package(cmds, snapshot, categories):
    preview = preview_apply(cmds, snapshot, categories)
    if not preview["canApply"]:
        raise RuntimeError("복원을 시작하지 않았습니다. 미리보기 오류: " + json.dumps(preview["issues"], ensure_ascii=False))
    from maya_rig_toolkit.core.transactions import undo_chunk
    applied, rollback = [], []
    with tempfile.TemporaryDirectory() as temporary:
        # Prepare all package and rollback weight files before the first scene edit.
        weight_files = {}
        skin_items = [item for item in preview["plan"] if "weightsFile" in item]
        if skin_items:
            with zipfile.ZipFile(snapshot["_packagePath"], "r") as archive:
                for index, item in enumerate(skin_items):
                    source_name = item["weightsFile"]
                    target_name = "restore_%03d.xml" % index
                    target_path = os.path.join(temporary, target_name)
                    with open(target_path, "wb") as stream:
                        stream.write(archive.read(source_name))
                    backup_name = "rollback_%03d.xml" % index
                    cmds.deformerWeights(backup_name, export=True, deformer=item["node"], path=temporary)
                    backup_path = os.path.join(temporary, backup_name)
                    if not os.path.isfile(backup_path):
                        raise RuntimeError("현재 skinCluster 웨이트 백업을 만들지 못했습니다: " + item["node"])
                    weight_files[id(item)] = (target_name, backup_name)

        with undo_chunk(cmds, "Apply Scene Snapshot"):
            try:
                for item in preview["plan"]:
                    if "connection" in item:
                        source = item["connection"]["source"]
                        destination = item["connection"]["destination"]
                        cmds.connectAttr(source, destination, force=False)
                        rollback.append(("connection", source, destination))
                        if would_create_cycle(source, destination):
                            raise RuntimeError("Actual plug dependency cycle detected after connection: " + source + " -> " + destination)
                        applied.append(source + " -> " + destination)
                    elif "attribute" in item:
                        plug = item["node"] + "." + item["attribute"]
                        current = _safe_value(cmds, plug)
                        attr_type = cmds.getAttr(plug, type=True)
                        rollback.append(("attribute", plug, current, attr_type))
                        _set_attr_value(cmds, plug, item["value"], attr_type)
                        applied.append(plug)
                    elif "transform" in item:
                        values = item["transform"]
                        for attr in ("translate", "rotate"):
                            if values.get(attr) is None:
                                continue
                            plug = item["node"] + "." + attr
                            old_value = _safe_value(cmds, plug)
                            rollback.append(("attribute", plug, old_value, "double3"))
                            cmds.setAttr(plug, *values[attr], type="double3")
                        applied.append(item["node"] + ".transform")
                    elif "weightsFile" in item:
                        target_name, backup_name = weight_files[id(item)]
                        rollback.append(("weights", item["node"], backup_name, temporary))
                        _import_weight_file(cmds, target_name, item["node"], temporary)
                        applied.append(item["node"] + ".weights")
                verification_errors = []
                for item in preview["plan"]:
                    if "connection" in item:
                        source = item["connection"]["source"]
                        destination = item["connection"]["destination"]
                        if not cmds.isConnected(source, destination):
                            verification_errors.append(source + " -> " + destination)
                    elif "attribute" in item:
                        plug = item["node"] + "." + item["attribute"]
                        if not _values_equal(_safe_value(cmds, plug), item["value"]):
                            verification_errors.append(plug)
                    elif "transform" in item:
                        for attr, expected in item["transform"].items():
                            if expected is not None and not _values_equal(
                                    _safe_value(cmds, item["node"] + "." + attr), expected):
                                verification_errors.append(item["node"] + "." + attr)
                if verification_errors:
                    raise RuntimeError("Snapshot 적용 후 값 확인에 실패했습니다: " + ", ".join(verification_errors))
            except Exception as exc:
                rollback_errors = []
                for operation in reversed(rollback):
                    try:
                        if operation[0] == "attribute":
                            _, plug, old_value, attr_type = operation
                            _set_attr_value(cmds, plug, old_value, attr_type)
                        elif operation[0] == "connection":
                            _, source, destination = operation
                            if cmds.isConnected(source, destination):
                                cmds.disconnectAttr(source, destination)
                        else:
                            _, node, filename, directory = operation
                            _import_weight_file(cmds, filename, node, directory)
                    except Exception as rollback_exc:
                        rollback_errors.append("%s: %s" % (operation[1], rollback_exc))
                message = "Snapshot 적용 실패; 변경 전 상태로 되돌렸습니다: %s" % exc
                if rollback_errors:
                    message = "Snapshot 적용 실패: %s\n되돌리기 실패: %s" % (exc, "; ".join(rollback_errors))
                raise RuntimeError(message) from exc

        return {"applied": applied, "verified": not bool(skin_items), "sceneChanged": bool(applied),
                "topologyChanged": False,
                "connectionsChanged": any("connection" in item for item in preview["plan"]),
                "weightsImported": [item["node"] for item in skin_items],
                "verificationNote": "Skin 웨이트 import 성공만 확인했습니다. 복원 값 검증은 분류형 snapshot 비교를 실행하세요." if skin_items else None}
