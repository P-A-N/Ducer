"""Wrapper for mcp dev — avoids relative import issues."""

import sys
sys.path.insert(0, ".")

from ducer.server import mcp  # noqa: E402, F401
