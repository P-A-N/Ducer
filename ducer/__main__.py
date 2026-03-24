"""Ducer MCP server entry point.

Usage
-----
    python -m ducer    # Start as MCP server (stdio transport)
"""

from __future__ import annotations

import logging

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s.%(msecs)03.0f [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
    filename="/tmp/ducer.log",
    filemode="a",
)


def main() -> None:
    from .server import mcp

    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
