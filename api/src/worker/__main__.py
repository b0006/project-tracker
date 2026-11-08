"""`python -m src.worker`: the background worker container's entry point (D-01, D-02)."""

from __future__ import annotations

import asyncio

from .loop import main

if __name__ == "__main__":
    asyncio.run(main())
