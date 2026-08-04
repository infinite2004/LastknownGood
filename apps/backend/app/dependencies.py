"""Shared FastAPI dependencies."""

from app.db.session import get_db  # re-export for route modules

__all__ = ["get_db"]
