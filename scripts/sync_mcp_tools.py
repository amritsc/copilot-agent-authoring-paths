"""Regenerate agents/mcp-plugin/appPackage/mcp-tools.json from the MCP server's own tools/list.

The MCP plugin pins its tools (see docs/AUTHORING-PATHS.md, "Pinned or dynamic tools"). Pinned
definitions must match what the server returns, so we generate them from the server instead of
writing them by hand. CI runs this script and fails if the committed file differs.

    python scripts/sync_mcp_tools.py                       # in-process, from the installed package
    python scripts/sync_mcp_tools.py --url https://.../mcp # from a deployed server
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

import httpx
from mcp import Client

OUT = Path(__file__).resolve().parents[1] / "agents" / "mcp-plugin" / "appPackage" / "mcp-tools.json"
# Copilot only needs what a tools/list entry requires; output schemas and _meta add noise to the package.
KEEP = ("name", "title", "description", "inputSchema", "annotations")


async def fetch_tools(url: str | None) -> list[dict]:
    if url:
        target = url
    else:
        from azure_pricing_mcp.client import PricingClient
        from azure_pricing_mcp.offline import OfflineTransport
        from azure_pricing_mcp.server import build_server

        target = build_server(PricingClient(httpx.AsyncClient(transport=OfflineTransport())))
    async with Client(target) as client:
        result = await client.list_tools()
    tools = []
    for tool in result.tools:
        data = tool.model_dump(by_alias=True, exclude_none=True, mode="json")
        tools.append({k: data[k] for k in KEEP if k in data})
    return tools


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url")
    args = parser.parse_args()
    tools = asyncio.run(fetch_tools(args.url))
    OUT.write_text(json.dumps({"tools": tools}, indent=2) + "\n")
    print(f"wrote {len(tools)} tools to {OUT}")


if __name__ == "__main__":
    main()
