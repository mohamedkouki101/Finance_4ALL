"""FINFORALL dimensions 5-6 — AUTONOMY: financial education + impact and autonomy.

Public surface for the api_gateway::

    from autonomy import router, configure, init_db

See README.md in this folder for the feature card and integration contracts.
"""
from .db import configure, init_db
from .router import router

__all__ = ["configure", "init_db", "router"]
