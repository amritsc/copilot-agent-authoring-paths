"""The API plugin's backend: two REST endpoints that call the MCP server's tools in-process.

The REST plugin and the MCP plugin share one implementation, so the two agent variants can't drift
apart. This module only translates HTTP to tool calls and tool errors to status codes. The contract is
agents/rest-plugin/appPackage/apiSpecificationFile/openapi.yaml, and tests/test_api.py holds this
app to it.

    uvicorn pricing_api.app:app             # live prices
    AZURE_PRICING_OFFLINE=1 uvicorn ...      # bundled sample data
"""

from __future__ import annotations

import os
from typing import Annotated, Any

import httpx
from azure_pricing_mcp.client import PricingClient
from azure_pricing_mcp.offline import OfflineTransport
from azure_pricing_mcp.server import build_server
from fastapi import Body, FastAPI, Query
from fastapi.responses import JSONResponse
from mcp.server.mcpserver.exceptions import ToolError

UPSTREAM_DOWN = "The Azure pricing API is not responding"


def create_app(offline: bool | None = None) -> FastAPI:
    if offline is None:
        offline = os.getenv("AZURE_PRICING_OFFLINE") == "1"
    http = httpx.AsyncClient(transport=OfflineTransport()) if offline else None
    tools = build_server(PricingClient(http), offline=offline)
    app = FastAPI(title="Azure Pricing API", version="1.0.0", docs_url="/docs")

    async def call(name: str, arguments: dict[str, Any]) -> JSONResponse:
        try:
            result = await tools.call_tool(name, arguments)
        except ToolError as exc:
            message = str(exc).removeprefix(f"Error executing tool {name}: ")
            status = 502 if UPSTREAM_DOWN in message else 400
            return JSONResponse({"error": message}, status_code=status)
        return JSONResponse(result.structured_content)

    @app.get("/compare-regions", operation_id="compareRegions")
    async def compare_regions(
        arm_sku_name: Annotated[str, Query(max_length=64)],
        regions: Annotated[str, Query(description="Comma-separated ARM region names")],
        os: str = "linux",
        currency: str = "USD",
    ) -> JSONResponse:
        region_list = [r.strip() for r in regions.split(",") if r.strip()]
        return await call(
            "compare_regions", {"arm_sku_name": arm_sku_name, "regions": region_list, "os": os, "currency": currency}
        )

    @app.post("/estimate", operation_id="estimateMonthlyCost")
    async def estimate(request: Annotated[dict[str, Any], Body()]) -> JSONResponse:
        # Validation is the tool's job; passing the body through keeps one source of truth for limits.
        return await call("estimate_monthly_cost", request)

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
