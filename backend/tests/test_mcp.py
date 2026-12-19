"""End-to-end MCP test: start the server over stdio like an AI assistant would, list tools, call them."""

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

BACKEND = Path(__file__).resolve().parents[1]


def _payload(result):
    if getattr(result, "structured_content", None) or getattr(result, "structuredContent", None):
        data = getattr(result, "structured_content", None) or result.structuredContent
        return data.get("result", data)
    return json.loads(result.content[0].text)


async def _session_flow(sample_text):
    params = StdioServerParameters(command=sys.executable, args=["-m", "app.mcp.server"], cwd=str(BACKEND),
                                   env={**os.environ})
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            assert {"check_document", "get_findings", "explain_requirement", "list_requirements"} <= tools

            res = _payload(await session.call_tool("check_document", {"text": sample_text, "principles": ["P5", "P10"]}))
            assert res["requirements_checked"] == 7
            assert any(g["requirement_id"] == "P10-R2" for g in res["gaps"])
            assert "pending human review" in res["note"]

            got = _payload(await session.call_tool("get_findings", {"analysis_id": res["analysis_id"], "status": "missing"}))
            assert got["findings"] and all(f["status"] == "missing" for f in got["findings"])

            exp = _payload(await session.call_tool("explain_requirement", {"requirement_id": "p5-r2"}))
            assert exp["principle"].startswith("Limiting use") and exp["law"]


def test_mcp_server_end_to_end(sample_text):
    asyncio.run(_session_flow(sample_text))
