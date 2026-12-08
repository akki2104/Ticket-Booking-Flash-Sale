# Ticket Booking / Flash Sale

A ticket-booking backend built to answer one question properly: **when 10,000 users race for 100
seats, how do you guarantee exactly 100 bookings and zero seats sold twice, and how do you prove it?**

> **Status: work in progress. Milestone 0 (scaffold) is complete. There are no benchmark results yet.**
> Numbers appear in this README only after they come from a reproducible run. Until then there are none.
> The design review (scope, estimation, API, data model, architecture) comes next. See [CLAUDE.md](CLAUDE.md).

## The idea

Most ticket-booking demos show a single approach that works. This project instead:

1. **Builds the broken version first** (read the seat, then write it, as two steps) and writes a test
   that reproduces the oversell, so every fix is shown to close a real bug.
2. **Implements four concurrency strategies behind one interface** and compares them under three
   contention profiles: pessimistic row locks, conditional updates, a Redis Lua filter in front of the
   database, and a partial unique index where the schema itself refuses a second hold.
3. **Treats the database as the only thing allowed to decide correctness.** Redis and caches make the
   common case fast but are allowed to be wrong, only in the safe direction. This is tested by running
   the whole sale with Redis stopped, flushed and seeded with stale data. See
   [ADR 0001](docs/adr/0001-database-constraint-is-the-guarantee.md).
4. **Verifies independently.** An offline verifier replays an append-only audit log and checks the
   invariants without trusting any strategy's own state.
5. **Injects failures** (killed servers, Redis flushed mid-run, duplicate confirms, a confirm racing
   the expiry sweeper at the exact boundary) and checks the verifier after each.

The full design, with reasoning and rejected alternatives, is in the
[design plan (a draft, under review)](docs/planning/P01_DESIGN_PLAN.md).

## Quick start

Prerequisites: [Docker](https://www.docker.com/) and [uv](https://docs.astral.sh/uv/).

```bash
uv sync                      # create the virtualenv from the lockfile
make test-unit               # fast tests, no Docker needed
make test-integration        # needs Docker running (PostgreSQL in a testcontainer)
make check                   # lint + type check + unit tests (what CI runs, minus Docker tests)

make up                      # API + PostgreSQL + Redis + Prometheus via Docker Compose
curl localhost:8000/healthz  # liveness
curl localhost:8000/readyz   # readiness (checks the database)
```

Copy `.env.example` to `.env` to change local settings. Run `uv run pre-commit install` once to
enable the git hooks.

## Layout

```
src/ticketing/       application package (src layout)
  main.py            app factory, /healthz, /readyz, /metrics
  config.py          typed settings from TICKETING_* environment variables
  db.py              async engine and session factory
  models/            SQLAlchemy models (deterministic constraint names)
alembic/             migrations (async env)
tests/unit/          fast tests, no external services
tests/integration/   real PostgreSQL via testcontainers
docs/adr/            architecture decision records
ops/prometheus/      scrape configuration
```

## Roadmap

| Milestone | Scope | Status |
|---|---|---|
| M0 | Scaffold: tooling, CI, Compose, migrations, ADRs | Done |
| M1 | Schema, seat map, the naive hold, a test that reproduces the oversell | |
| M2 | Strategies A and B behind one interface, audit log, independent verifier | |
| M3 | Expiry (lazy + sweeper), `PAYING` confirm flow, idempotent confirm, expiry-vs-confirm race test | |
| M4 | Redis: seat-map cache, rate limit, Lua filter strategy, unique-index strategy, Redis-down fallback | |
| M5 | k6 harness, benchmark matrix (4 strategies × 3 profiles), failure-injection suite, results | |
| Stretch | Live seat map over WebSocket with reconnect replay | |

## Benchmark method (committed to in advance)

- Every strategy × profile cell is run 3 times; the median and range are reported.
- Hardware and versions are stated. The load generator shares the machine with the system under
  test, so absolute numbers are relative, not absolute.
- A warm-up run is discarded and the database is reset between runs.
- Everything is labelled "synthetic load, one laptop". No claim is made about production capacity.

## Results

Not measured yet.
