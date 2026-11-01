"""Remove only explicitly reserved nodes created by our temporary verifier."""
import json
import maya.cmds as c
names = []
for prefix in ARGUMENTS:
    names += c.ls(prefix + '*', long=True) or []
# Caller must supply exact temporary namespace/prefixes, not production roots.
if any(not p.startswith(('mcaFootVerification', 'mcaFootFixture', 'mcaFootBuildTransaction')) for p in ARGUMENTS):
    raise RuntimeError('Not an explicitly reserved temporary verification prefix')
names = list(set(names))
if names:
    c.delete(names)
removed_namespaces = []
for ns in sorted(c.namespaceInfo(listOnlyNamespaces=True,recurse=True) or [],key=lambda n:n.count(':'),reverse=True):
    if ns.startswith('mcaFootVerification') and not c.namespaceInfo(ns,listOnlyDependencyNodes=True,recurse=True):
        c.namespace(removeNamespace=ns)
        removed_namespaces.append(ns)
_mcp_maya_results = json.dumps({'deleted_temporary_nodes': len(names), 'removed_empty_test_namespaces':removed_namespaces})
