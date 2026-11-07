"""Importing this package registers every tool on `server.mcp`."""

from __future__ import annotations

from . import tickets, users

__all__ = ["tickets", "users"]
