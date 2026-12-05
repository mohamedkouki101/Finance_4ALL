"""FinALL dimension 1 — Access: user-chosen accessibility / simplified / low-data preferences and the
context-aware experience profile the app (Mifos Pay) reads to adapt itself.

    import access
    access.configure(); access.init_db()
    app.include_router(access.router)   # /api/v1/access/preferences, /api/v1/access/profile
    access.hooks.wire()                 # language from dimension 4, USSD status from ussd
"""
from . import hooks
from .db import configure, init_db
from .router import router

__all__ = ["configure", "hooks", "init_db", "router"]
