"""Database engine and session factory."""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def create_engine(database_url: str, *, echo: bool = False) -> AsyncEngine:
    # pool_pre_ping discards connections the server has already closed.
    # Pool sizing is deliberately left at defaults until the benchmark milestone,
    # where it becomes a measured, documented decision.
    return create_async_engine(database_url, echo=echo, pool_pre_ping=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: objects stay readable after commit without a refresh query.
    return async_sessionmaker(engine, expire_on_commit=False)
