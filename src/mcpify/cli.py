"""mcpify command-line interface.

    mcpify <openapi-spec> [--base-url URL] [--auth "Header: value"]
    mcpify list <openapi-spec>          # preview the tools without serving
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from .generator import parse_spec
from .server import serve


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcpify",
        description="Turn any OpenAPI/REST API into an MCP server in one command.",
    )
    parser.add_argument("spec", help="URL or path to an OpenAPI 3.x JSON/YAML document")
    parser.add_argument("--base-url", help="override the server base URL from the spec")
    parser.add_argument(
        "--auth",
        help='auth header sent with every request, e.g. "Authorization: Bearer XYZ" '
        "(or set MCPIFY_AUTH)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="print the generated tools and exit (no server)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.list:
        base_url, operations = parse_spec(args.spec)
        print(f"Base URL: {base_url}")
        print(f"Generated {len(operations)} tools:\n")
        for op in operations:
            params = ", ".join(op.parameters) or "—"
            print(f"  • {op.name}  [{op.method.upper()} {op.path}]")
            print(f"      {op.description}")
            print(f"      params: {params}")
        return 0

    try:
        asyncio.run(serve(args.spec, base_url=args.base_url, auth_header=args.auth))
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
