"""ORM models. Import every model module here so Alembic autogenerate sees it."""

from ticketing.models.base import Base

__all__ = ["Base"]
