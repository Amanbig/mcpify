"""mcpify — turn any OpenAPI/REST API into an MCP server in one command."""

from .generator import Operation, parse_spec
from .server import build_server, serve

__version__ = "0.1.0"
__all__ = ["Operation", "parse_spec", "build_server", "serve", "__version__"]
