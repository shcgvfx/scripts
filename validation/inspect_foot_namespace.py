"""Read namespace contents supplied by the caller, without editing the scene."""
import json
import maya.cmds as c
result = {}
for name in ARGUMENTS:
    exists = c.namespace(exists=name)
    result[name] = {'exists':exists,
        'nodes':c.namespaceInfo(name,listOnlyDependencyNodes=True,recurse=True,fullName=True) or [] if exists else [],
        'children':c.namespaceInfo(name,listOnlyNamespaces=True,recurse=True) or [] if exists else []}
_mcp_maya_results = json.dumps(result)
