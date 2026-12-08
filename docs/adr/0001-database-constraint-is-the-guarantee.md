# ADR 0001: The database constraint is the guarantee

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

The system must never sell a seat twice, never hold a seat for two users at once, and never create two
bookings from one retried request. Several components can reject a request quickly: application
checks, a Redis cache or lock, and the database. They can disagree. Caches get flushed, Redis keys
expire early or late, application servers have bugs and clocks that drift.

## Decision

Only **database constraints and atomic conditional updates** decide correctness:

- `booked_seats.seat_id` is a primary key, so a second booking row for a seat cannot exist.
- `bookings.idempotency_key` and `bookings.hold_id` are unique, so a retried confirm cannot create a
  second booking.
- A partial unique index on active holds makes a second active hold structurally impossible (strategy D).
- Holds and confirms transition through compare-and-set `UPDATE`s on a status column, so exactly one
  of several racing actors wins.
- All expiry comparisons use the database clock (`clock_timestamp()`), never an application clock.

Redis, caches and application-level checks are **optimizations** that make the common case fast.
They are allowed to be wrong, but only in the safe direction: a false *rejection* costs a sale, a
false *acceptance* would corrupt data, so a false acceptance must always be caught by the database.

## Consequences

- The system stays correct with Redis stopped, flushed or holding stale data. This is **tested**, not
  asserted: the flash-sale run is repeated under each of those conditions.
- The application-level check can be removed and the constraint alone still prevents an oversell. A
  test does exactly that.
- Some requests are rejected by the database that Redis could have rejected earlier. That is a
  throughput cost, measured in the strategy comparison.
- Every strategy is judged by an independent verifier reading an append-only audit log, not by what the
  strategy reports about its own state.
