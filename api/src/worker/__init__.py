"""The background worker (`python -m src.worker`, D-01..D-04): one asyncio loop in its own
container that closes due cycles, runs the scheduled jobs and writes a heartbeat.

The worker is an adapter like `cli.py`: it acts as `SYSTEM`, opens one fresh session per unit of
work and owns every `commit()` / `rollback()`. The services it calls stay flush-only and offline;
no network I/O ever happens inside an open transaction.
"""
