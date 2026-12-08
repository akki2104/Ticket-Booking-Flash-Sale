# ADR 0002: Stack and repository layout

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

The project's value is correctness under contention and honest measurement, not framework novelty.
The stack should be boring, widely understood and easy to reproduce on a laptop.

## Decision

| Choice | Picked | Considered | Why |
|---|---|---|---|
| Language / framework | Python 3.12, FastAPI | Go, Django | Async by default, typed request schemas, fast iteration. The workload is database-bound, not CPU-bound. |
| Database | PostgreSQL 16 | MySQL, Redis only | Multi-row ACID transactions, row locks, partial unique indexes and `clock_timestamp()` are all needed. |
| Data access | SQLAlchemy 2 (async) + asyncpg, raw SQL where the strategy is the point | Synchronous driver, ORM-only | Async keeps the event loop free while waiting on locks. Hold strategies are written as explicit SQL so the locking behaviour is visible. |
| Migrations | Alembic with a naming convention | Hand-written SQL | Reviewable, reproducible, deterministic constraint names. |
| Cache / filter | Redis 7 | Memcached | Lua scripts give atomic multi-key operations and the same Redis serves pub/sub for the live seat map. |
| Load testing | k6 (run from its Docker image) | Locust | Realistic HTTP load, built-in thresholds and percentiles, no extra install. Locust would keep everything in Python but its own overhead distorts results at this request rate. |
| Dependencies | `uv` with a committed `uv.lock` | pip, poetry | Fast, reproducible, one tool for Python version and environment. |
| Quality gates | ruff, mypy `--strict`, pytest, pre-commit, GitHub Actions | | The same checks run locally and in CI. |
| Layout | `src/` layout, one package `ticketing` | flat layout | Prevents accidentally importing from the working directory instead of the installed package. |

## Consequences

- A fresh clone needs only Docker and `uv`.
- Integration tests use real PostgreSQL through testcontainers rather than mocks, because the thing
  under test *is* the database's behaviour.
- Pool sizes and Postgres settings stay at defaults until the benchmark milestone, where they become
  measured and documented decisions.
