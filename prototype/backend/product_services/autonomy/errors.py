"""Shared error shape: ``{"detail": {"code": ..., "message": ...}}`` (same as dimension 4)."""
from __future__ import annotations

from fastapi import HTTPException


def api_error(status: int, code: str, message: str, headers: dict[str, str] | None = None) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message}, headers=headers)


def not_found(what: str = "resource") -> HTTPException:
    return api_error(404, "not_found", f"{what} not found")
