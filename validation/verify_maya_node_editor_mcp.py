"""Verify installed MCP discovery and live Maya queries without fixed scene node names."""
import asyncio
import json
from datetime import timedelta
from pathlib import Path
import sys
import uuid
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    repo = Path(sys.argv[1]).resolve()
    report = {"repository": str(repo), "checks": []}
    params = StdioServerParameters(command=sys.executable, args=["-B", "-m", "mca_maya_mcp"], cwd=str(repo))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=30)) as session:
            await session.initialize()
            names = {t.name for t in (await session.list_tools()).tools}
            assert len(names) == 8, names
            report["tools"] = sorted(names)
            async def check(name, args):
                result = await session.call_tool(name, args)
                assert not result.isError, result
                value = json.loads(result.content[0].text)
                assert str(value["maya_version"]).split(".", 1)[0] in {"2024", "2027"}, value
                assert "items" in value
                report["checks"].append({"tool": name, "arguments": args, "total": value["total"], "passed": True})
                print("PASS:", name, "total=", value["total"])
                return value
            types = await check("list_maya_node_types", {"limit": 2})
            assert types["items"]
            await check("inspect_maya_node_type", {"node_type": types["items"][0], "limit": 2})
            scene = await check("inspect_maya_graph", {"scope": "scene", "limit": 2})
            await check("inspect_maya_graph", {"scope": "selection", "limit": 2})
            for editor in scene["available_editors"]:
                await check("inspect_maya_graph", {"scope": "editor", "editor": editor, "limit": 2})
            if scene["items"]:
                await check("inspect_maya_node", {"node": scene["items"][0]["name"], "include_values": True, "limit": 5})
            result = await session.call_tool("inspect_maya_node", {"node": "__missing_" + uuid.uuid4().hex})
            assert result.isError, result
            report["invalid_node_is_error"] = True
            report["passed"] = True
    output = Path(__file__).resolve().parent / "results" / "maya_node_editor_mcp.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("PASS: eight tools discovered through actual MCP stdio")
    print("Report:", output)

asyncio.run(main())
