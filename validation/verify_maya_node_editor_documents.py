"""Verify official document retrieval; arguments: repository, optional node type."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from mca_maya_mcp import node_editor as n
sources = list(n.SOURCES)
params = {}
if len(sys.argv) > 2:
    sources.append("node")
    params["node_type"] = sys.argv[2]
report = []
for source in sources:
    result = n.documentation(dict(params, source=source, limit=1))
    assert result["total"] > 0
    report.append({"source": result["source"], "total": result["total"], "passed": True})
    print(source, result["total"], result["items"])
output = Path(__file__).resolve().parent / "results" / "maya_node_editor_documents.json"
output.parent.mkdir(exist_ok=True)
output.write_text(json.dumps(report, indent=2), encoding="utf-8")
