"""Run the generated tools as an MCP server over stdio.

Uses the low-level MCP Python SDK so we can register tools dynamically at runtime
(one per OpenAPI operation) rather than via decorators known at import time.
"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from .generator import Operation, parse_spec


def build_server(source: str, base_url: str | None = None, auth_header: str | None = None) -> Server:
    """Create an MCP Server exposing every operation in the OpenAPI spec as a tool.

    :param source: URL or path to the OpenAPI document.
    :param base_url: override the server URL inferred from the spec.
    :param auth_header: optional ``"Header: value"`` sent with every request
        (defaults to the ``MCPIFY_AUTH`` env var). Useful for API keys / bearer tokens.
    """
    inferred_base, operations = parse_spec(source)
    effective_base = base_url or inferred_base
    by_name: dict[str, Operation] = {op.name: op for op in operations}

    auth_header = auth_header or os.environ.get("MCPIFY_AUTH")
    default_headers: dict[str, str] = {}
    if auth_header and ":" in auth_header:
        key, _, value = auth_header.partition(":")
        default_headers[key.strip()] = value.strip()

    server = Server("mcpify")

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        return [
            Tool(name=op.name, description=op.description, inputSchema=op.input_schema())
            for op in operations
        ]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
        op = by_name.get(name)
        if op is None:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]
        request = op.build_request(effective_base, arguments or {})
        for header, value in default_headers.items():
            request.headers.setdefault(header, value)
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            response = await client.send(request)
        try:
            payload = json.dumps(response.json(), indent=2)
        except Exception:
            payload = response.text
        prefix = f"HTTP {response.status_code} {request.method} {request.url}\n"
        return [TextContent(type="text", text=prefix + payload)]

    return server


async def serve(source: str, base_url: str | None = None, auth_header: str | None = None) -> None:
    """Run the MCP server over stdio until the client disconnects."""
    server = build_server(source, base_url=base_url, auth_header=auth_header)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())
