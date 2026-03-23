"""Ducer MCP server entry point.

Usage
-----
    python -m ducer    # Start as MCP server (stdio transport)
"""

from __future__ import annotations

import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)


def main() -> None:
    from .server import mcp

    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
