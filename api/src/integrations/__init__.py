"""Outbound clients for services the tracker calls (Phase 4: GitHub's REST API).

Network code lives here and in `src/worker/runners.py` only. Services stay flush-only and never
import a client: adapters (the worker runners, REST handlers, the CLI) fetch first, outside any
transaction, then hand plain data to the services.
"""
