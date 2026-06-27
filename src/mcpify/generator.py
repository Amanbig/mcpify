"""Turn an OpenAPI spec into a list of callable MCP tools.

The generator reads an OpenAPI 3.x document, walks every operation, and produces
one :class:`Operation` per endpoint. Each Operation knows how to build its JSON
schema (for the MCP tool definition) and how to execute itself as an HTTP request.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin

import httpx
import yaml


@dataclass
class Operation:
    """A single API endpoint exposed as an MCP tool."""

    name: str
    method: str
    path: str
    description: str
    # parameter name -> {"in": "query"|"path"|"header", "schema": {...}, "required": bool}
    parameters: dict[str, dict[str, Any]] = field(default_factory=dict)
    request_body_schema: dict[str, Any] | None = None

    def input_schema(self) -> dict[str, Any]:
        """JSON schema describing this tool's arguments (MCP `inputSchema`)."""
        properties: dict[str, Any] = {}
        required: list[str] = []
        for pname, meta in self.parameters.items():
            properties[pname] = dict(meta.get("schema") or {"type": "string"})
            properties[pname].setdefault("description", f"{meta['in']} parameter")
            if meta.get("required"):
                required.append(pname)
        if self.request_body_schema is not None:
            properties["body"] = self.request_body_schema
            required.append("body")
        return {"type": "object", "properties": properties, "required": required}

    def build_request(self, base_url: str, args: dict[str, Any]) -> httpx.Request:
        """Construct an httpx.Request for this operation from tool arguments."""
        path = self.path
        query: dict[str, Any] = {}
        headers: dict[str, Any] = {}
        for pname, meta in self.parameters.items():
            if pname not in args:
                continue
            location = meta["in"]
            value = args[pname]
            if location == "path":
                path = path.replace("{" + pname + "}", str(value))
            elif location == "query":
                query[pname] = value
            elif location == "header":
                headers[pname] = str(value)
        url = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
        json_body = args.get("body") if self.request_body_schema is not None else None
        return httpx.Request(
            self.method.upper(), url, params=query or None, headers=headers or None,
            json=json_body,
        )


def _load_document(source: str) -> dict[str, Any]:
    """Load an OpenAPI document from a URL or a local file path."""
    if source.startswith(("http://", "https://")):
        text = httpx.get(source, timeout=30, follow_redirects=True).text
    else:
        with open(source, encoding="utf-8") as fh:
            text = fh.read()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return yaml.safe_load(text)


def _slug(method: str, path: str) -> str:
    """Derive a stable, readable tool name from method + path."""
    parts = [p for p in path.strip("/").split("/") if p]
    cleaned = [p.strip("{}") for p in parts] or ["root"]
    return f"{method.lower()}_{'_'.join(cleaned)}".replace("-", "_")


def parse_spec(source: str) -> tuple[str, list[Operation]]:
    """Parse an OpenAPI spec into (base_url, operations).

    :param source: URL or file path to an OpenAPI 3.x JSON/YAML document.
    :returns: the inferred server base URL and the list of operations.
    """
    doc = _load_document(source)
    servers = doc.get("servers") or [{"url": "/"}]
    base_url = servers[0].get("url", "/")

    operations: list[Operation] = []
    for path, path_item in (doc.get("paths") or {}).items():
        shared_params = path_item.get("parameters", [])
        for method, op in path_item.items():
            if method.lower() not in {"get", "post", "put", "patch", "delete"}:
                continue
            op = op or {}
            name = op.get("operationId") or _slug(method, path)
            description = op.get("summary") or op.get("description") or f"{method.upper()} {path}"

            parameters: dict[str, dict[str, Any]] = {}
            for param in [*shared_params, *op.get("parameters", [])]:
                if "name" not in param:
                    continue
                parameters[param["name"]] = {
                    "in": param.get("in", "query"),
                    "schema": param.get("schema", {"type": "string"}),
                    "required": param.get("required", param.get("in") == "path"),
                }

            body_schema = None
            content = (op.get("requestBody") or {}).get("content", {})
            if "application/json" in content:
                body_schema = content["application/json"].get("schema", {"type": "object"})

            operations.append(
                Operation(
                    name=name, method=method, path=path, description=description,
                    parameters=parameters, request_body_schema=body_schema,
                )
            )
    return base_url, operations
