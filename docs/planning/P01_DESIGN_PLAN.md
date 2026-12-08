# Project 1: Ticket Booking / Flash Sale System

**Status:** DRAFT. Written by an earlier mentor session (finalized 2026-11-17, revised 2026-12-08). The learner has NOT yet reviewed it section by section: treat it as a proposal to challenge, not a decision. Moved into this repository on 2026-12-08. Only the M0 scaffold is built.
**Build order:** 1 of 3
**One-line pitch:** 10,000 users compete for 100 seats at the same instant and exactly 100 bookings are created, with zero seats sold twice, proven by an independent verifier and four strategies benchmarked side by side.
**Code lives in:** this repository (`github.com/akki2104/Ticket-Booking-Flash-Sale`). This plan was moved here from the curriculum repo (`FinalizedProjects/`).
**Stack:** Python 3.12 + FastAPI, PostgreSQL 16, Redis 7, SQLAlchemy (async) + Alembic, `uv`, pytest + testcontainers, **k6** for load tests (run from its Docker image), Prometheus, Docker Compose.

> Follows the 7-step framework from Topic 002. The LLD section is a plan to revisit after the LLD
> pattern sessions (only L001 OOP and L002 SOLID are done).

**Scope rule (decided 2026-12-08): nothing is cut.** Every milestone, all four strategies, the failure-injection suite and the stretch goal are built. Time is tracked in [`TIME_LOG.md`](TIME_LOG.md) and the mentor warns when the budget is at risk. Warnings never remove scope.

---

## 0. What changed in this revision

| Area | v1 (2026-11-17) | v2 (2026-12-08) |
|---|---|---|
| Repo | Code in the system design repo (implied) | Separate repo, standard engineering practice: lint, types, CI, migrations, ADRs |
| Thesis | "Correctness is the hard requirement" | **The database constraint is the guarantee. Redis is an optimization.** Tested by running with Redis down, flushed mid-run, and holding wrong data. |
| Strategies | Three (lock, conditional update, Redis NX) | **Four**, adding a partial-unique-index strategy where the schema itself refuses a second hold |
| Proof | A load test asserting `bookings == seats` | Plus an **independent verifier** that replays an append-only audit log and checks invariants without trusting any strategy's own state |
| Contention | One profile (everyone wants the same 100 seats) | **Three profiles** (hot, spread, skewed 80/20) so the strategy comparison shows where each one wins and loses |
| Expiry | Lazy + sweeper | Same, with the **expiry-versus-confirm race** specified exactly, plus the database-clock rule |
| Confirm | One transaction including payment | Payment is an external call, so it happens **outside any transaction** behind a `PAYING` state |
| Failure testing | A table of expected behaviours | A **failure-injection suite** that makes each row of the table happen |
| Stretch | "Waiting room" mentioned | **Live seat map over WebSocket with reconnect replay** (in scope) |
| Time | 20 hours implied | Honest estimate of **~34 hours** against a **25-hour** budget, tracked with warnings |

---

## 1. Requirements

### Functional
- List events and show a seat map with each seat's status.
- **Hold** one or more seats for a user for a fixed time (default 5 minutes). All-or-nothing.
- **Confirm** a hold into a booking after a mock payment succeeds.
- Release a hold when it expires or the user cancels.
- A seat is never booked by two users.
- A seat is never actively held by two users at the same time.
- A retried confirm request never creates two bookings.
- Live seat-map updates over WebSocket (stretch, in scope).

### Non-functional
- **Correctness is the hard requirement:** zero oversells, proven by the load test and by the independent verifier.
- Hold request latency: target p99 under 200 ms at the test load (a target to measure, not a claim).
- The seat map may be a few seconds stale. The hold and confirm paths may not be stale.
- The system stays correct if Redis is down, flushed or wrong (slower is acceptable).
- All time comparisons use the **database clock**, never an application server's clock.

### Out of scope
Real payment gateway, seat pricing tiers, refunds beyond one mock path, user accounts beyond a user id, a full UI.

---

## 2. Estimation and benchmark method

Test targets for a laptop, not production claims.

```
Flash-sale test:  10,000 virtual users, 100 seats, all arriving within ~10 seconds
Peak hold QPS:    ~1,000/s for a few seconds
Expected result:  exactly 100 successful holds, ~9,900 fast rejections
Seat-map reads:   ~10x hold traffic (read-heavy, cacheable)
Data volume:      tiny (thousands of rows). The hard part is contention, not storage.
```
The lesson in the numbers: this system is small in data and extreme in contention on a few rows. Sharding and replication don't help. Locking strategy does.

### Three contention profiles
| Profile | Shape | What it exposes |
|---|---|---|
| **Hot** | 10,000 users, same 100 seats | Worst-case lock queueing. Where Redis pre-filtering should win. |
| **Spread** | 10,000 users, 10,000 seats chosen at random | Almost no contention. Where locking overhead is pure cost and Redis should add little. |
| **Skewed** | 80% of requests target 20% of 1,000 seats | Realistic hot-spot behaviour between the two extremes |

### Benchmark honesty rules
- Run every strategy × profile cell **3 times** and report the median plus the range.
- State the hardware, versions and that the load generator **shares the machine** with the system under test, so absolute numbers are relative, not absolute.
- Discard a warm-up run. Reset the database between runs.
- Label everything "synthetic load, one laptop". No claim is made about production capacity.
- p99 is only reported when a run has enough samples for it to mean something.

---

## 3. API

```
GET  /events/{event_id}/seats                  seat map (may be cached, a few seconds stale)
WS   /ws/events/{event_id}                     live seat-status stream (stretch), supports resume from a cursor

POST /events/{event_id}/holds                  body: { user_id, seat_ids: [..] }
     201 { hold_id, expires_at }
     409 { error: "SEAT_UNAVAILABLE", seat_ids: [..] }
     429 rate limited

POST /holds/{hold_id}/confirm                  header: Idempotency-Key
     201 { booking_id }
     409 hold is not in a confirmable state
     410 hold expired

DELETE /holds/{hold_id}                        release early, 204
GET  /bookings/{booking_id}
GET  /healthz   GET /metrics
```

---

## 4. Data model (PostgreSQL)

```
events        (id, name, starts_at)
seats         (id, event_id, label, status, hold_id, hold_expires_at, version)
                status: AVAILABLE | HELD | BOOKED
holds         (id, user_id, event_id, status, expires_at, created_at)
                status: ACTIVE | PAYING | CONFIRMED | EXPIRED | RELEASED
hold_seats    (hold_id, seat_id, active BOOLEAN)            -- used by strategy D
                UNIQUE (seat_id) WHERE active
bookings      (id, hold_id UNIQUE, user_id, idempotency_key UNIQUE, payment_ref, status, created_at)
booked_seats  (seat_id PRIMARY KEY, booking_id)
hold_events   (id BIGSERIAL, at timestamptz DEFAULT clock_timestamp(), seat_id, hold_id,
               kind)                                         -- append-only audit log
                kind: HELD | RELEASED | EXPIRED | PAYING | BOOKED
```
- `booked_seats.seat_id` as a primary key is the last line of defence. Even if every application check has a bug, the database refuses a second booking row for the same seat.
- `bookings.idempotency_key UNIQUE` makes a retried confirm return the first result.
- `hold_events` is **append-only and written by the same transaction as the state change**. It exists so the verifier can check invariants without trusting `seats` or `holds`.
- Why PostgreSQL: the core operation needs multi-row ACID transactions and row locks (Topics 024-026). Write volume is small, so nothing forces a NoSQL choice.

---

## 5. High-level design

```
              ┌────────┐
   Client ───►│  Load  │
              │Balancer│
              └───┬────┘
          ┌───────┼────────┐
          ▼       ▼        ▼
      ┌──────┐┌──────┐┌──────┐        ┌───────────────────────────┐
      │ API 1││ API 2││ API 3│ ──────►│ Redis                     │
      └──┬───┘└──┬───┘└──┬───┘        │  - seat-map cache          │
         │       │       │            │  - per-user rate limit      │
         └───────┼───────┘            │  - strategy C hold filter   │
                 ▼                    │  - WebSocket fan-out (stretch)
         ┌───────────────┐            └───────────────────────────┘
         │  PostgreSQL   │◄──── Expiry sweeper (frees ACTIVE holds past expires_at,
         │ source of     │      settles PAYING holds stuck past the payment timeout)
         │ truth         │
         └───────┬───────┘
                 │ hold_events (append-only)
                 ▼
         ┌───────────────┐
         │   Verifier    │  offline: checks invariants against the audit log
         └───────────────┘
```

**Hold flow:** rate-limit check, then one database transaction tries to move every requested seat to HELD using the selected strategy. If any seat fails, the transaction rolls back and the client gets 409.

**Confirm flow (payment is never inside a transaction):**
```
1. Short txn:   lock the hold's seat rows (sorted by id), verify they still belong to this hold,
                CAS the hold  ACTIVE -> PAYING  WHERE expires_at > clock_timestamp()
                0 rows -> 410 (expired) or 409 (wrong state). COMMIT.
2. No txn:      call the mock payment service (idempotent by hold_id).
3. Short txn:   success -> insert booking (idempotency key) + booked_seats, seats BOOKED,
                hold CONFIRMED, hold_events BOOKED.
                failure -> hold back to ACTIVE if time remains, else EXPIRED.
```
`PAYING` stops the sweeper from expiring a hold while a payment is in flight.

**Read flow:** seat map served cache-aside from Redis with a short TTL. A stale seat map is cosmetic: the user clicks a seat that just went, and the hold request correctly returns 409.

---

## 6. Deep dives

### 6.1 The bug this project exists to demonstrate
The naive version reads a seat, sees AVAILABLE, then writes HELD as two steps. Two requests can both read AVAILABLE before either writes, and both succeed. This is the lost-update race from Topic 026. **Milestone 1 builds this broken version on purpose and writes a test that reproduces the oversell**, so every fix can be shown to close it.

### 6.2 Four hold strategies, built behind one interface and compared

**A. Pessimistic lock**
```sql
BEGIN;
SELECT id FROM seats WHERE id = ANY($1) ORDER BY id FOR UPDATE;   -- lock rows, fixed order
-- check all are AVAILABLE (or HELD with hold_expires_at < clock_timestamp())
UPDATE seats SET status='HELD', hold_id=$2, hold_expires_at=$3 WHERE id = ANY($1);
COMMIT;
```
Correct and simple. Requests for the same seat queue behind the row lock. Sorted lock order prevents deadlocks when users request overlapping seats.

**B. Conditional update (optimistic)**
```sql
UPDATE seats
   SET status='HELD', hold_id=$2, hold_expires_at=$3, version=version+1
 WHERE id = ANY($1)
   AND (status='AVAILABLE' OR (status='HELD' AND hold_expires_at < clock_timestamp()));
-- if rows updated < seats requested: ROLLBACK and return 409
```
The check and the write are one statement. A concurrent updater waits for the row, then re-evaluates the WHERE clause against the new row and matches nothing.

**C. Redis filter in front of B**
```
Lua script, atomic across all requested seats:
   if any hold:seat:{id} exists -> return rejected
   else SET hold:seat:{id} {hold_id} PX <ttl> for every seat -> return ok
Release: compare-and-delete in Lua (delete only if the value is still my hold_id)
```
Most of the 9,900 losers are rejected by Redis without touching PostgreSQL. Survivors still run strategy B in the database, which has the final say. Two details that are classic bugs:
- Setting several keys one by one with `SET NX` is not atomic across keys and leaves partial holds. It must be one Lua script.
- Deleting a lock key without checking the value can delete **someone else's** lock after your TTL lapsed. Release is compare-and-delete.

**Redis may only be wrong in the safe direction.** Redis saying "taken" when the database says free causes a false rejection (a lost sale, not corruption). Redis saying "free" when the database says held is caught by B. Redis keys must be released when the database transaction rolls back.

**D. Partial unique index (the schema refuses)**
```sql
CREATE UNIQUE INDEX one_active_hold_per_seat ON hold_seats (seat_id) WHERE active;

-- hold:
UPDATE hold_seats SET active = false
 WHERE seat_id = ANY($1) AND active AND expires_at < clock_timestamp();   -- clear expired first
INSERT INTO hold_seats (hold_id, seat_id, active, expires_at) VALUES ...; -- unique violation = taken
```
No row locks are taken by the application. The index makes a second active hold structurally impossible. The tradeoff to document: an index predicate must be immutable, so it cannot say `expires_at > now()`. Expiry therefore needs an explicit "clear expired" step before the insert, which strategies A and B get for free in their WHERE clause.

The write-up compares A, B, C and D on throughput, p99 latency, database lock wait and CPU, for each of the three contention profiles.

### 6.3 Hold expiry and the database-clock rule
- **Lazy expiry:** a hold query treats a held seat past `hold_expires_at` as available, so an expired hold frees the seat the moment someone else asks. Correctness never depends on a timer firing on time.
- **Sweeper:** a background job marks expired holds EXPIRED and resets seats so the seat map looks right. It also settles `PAYING` holds stuck longer than the payment timeout (a crashed API server mid-payment) by asking the mock payment service for the outcome.
- **Use `clock_timestamp()`, not `now()`.** In PostgreSQL `now()` is frozen at the start of the transaction, so a long-running transaction compares against a stale time. And never compare against an application server's clock, because servers drift. The database is the single clock.
- **Late payment:** a confirm that arrives after expiry returns 410 and the mock payment is marked for refund.

### 6.4 The expiry-versus-confirm race (the subtle bug)
Three actors can touch a hold at the same instant: the user confirming, the sweeper expiring it, and another user taking the seat through lazy expiry. The rule that makes it safe:

1. **Every transition is a compare-and-set on the hold's status.** The confirm step is `UPDATE holds SET status='PAYING' WHERE id=$1 AND status='ACTIVE' AND expires_at > clock_timestamp()`. The sweeper is `UPDATE holds SET status='EXPIRED' WHERE status='ACTIVE' AND expires_at <= clock_timestamp()`. Both target the same row's status, so **exactly one can win**.
2. Confirm locks the hold's seat rows first (sorted) and checks `hold_id` still matches. If lazy expiry let another user take a seat, the ownership check fails and confirm aborts with 409 instead of booking a seat it no longer owns.
3. Confirm **asserts rows-affected equals the number of seats in the hold** and rolls back on any mismatch.
4. `booked_seats` PRIMARY KEY backs all of this. If a bug slips past 1-3, the insert fails rather than double-booking.

A dedicated test fires confirm and the sweeper at the exact expiry boundary thousands of times and asserts the verifier finds no violation.

### 6.5 General-admission variant (flash sale of N identical items)
```sql
UPDATE inventory SET remaining = remaining - 1 WHERE item_id = $1 AND remaining > 0;
```
One atomic statement, or the same logic as a Redis Lua script for a faster front line. Zero rows updated means sold out.

### 6.6 Surge protection
- Per-user rate limit with the token bucket from the Rate Limiter case study (Redis Lua).
- Redis down means rate limiting fails open, and the database path still holds.

### 6.7 Thesis: the database constraint is the guarantee
Redis, caches and application checks make the common case fast. The **only** components allowed to decide correctness are database constraints: `booked_seats` primary key, `bookings` unique keys, the partial unique index, and compare-and-set updates. This is recorded as ADR 0001 in the code repo and is *tested*, not asserted:
- run the whole flash sale with Redis stopped;
- flush Redis in the middle of a run;
- pre-load Redis with stale "held" keys for seats that are actually free (expect false rejections, never oversells);
- run with the application-level check deliberately removed and confirm the constraint alone prevents the oversell.

---

## 7. Failure handling and the injection suite

| Failure | Behaviour | Injection test |
|---|---|---|
| API server dies mid-hold | Transaction rolls back. No seat is left half-held. | Kill the process during a hold; run the verifier |
| API server dies mid-payment | Hold stays `PAYING`; the sweeper settles it after the timeout | Kill between payment call and finalise; assert no stuck seats after the timeout |
| Client retries confirm after a timeout | Idempotency key returns the original booking | Send the same confirm 50 times concurrently |
| Redis down | Skip the fast path, fall back to strategy B. Rate limiting fails open. | Stop Redis for a whole run |
| Redis flushed mid-run | Database still decides. No oversell. | `FLUSHALL` during the run |
| Redis holds stale keys | False rejections only, never an oversell | Pre-seed stale keys |
| Sweeper down | Lazy expiry keeps the system correct. Only the seat map looks stale. | Disable the sweeper for a run |
| Two users, overlapping multi-seat holds | Sorted lock order prevents deadlock. One wins, one gets 409. | Many overlapping pairs; assert no deadlock errors |
| Confirm races the sweeper at expiry | Exactly one wins (6.4) | Boundary-timing test, thousands of iterations |
| Mock payment slow or failing | Hold not leaked; reverts or expires | Fault-injecting payment stub |

**Monitoring:** the four baseline signals first (latency p50/p99, request rate, error rate, saturation: DB connections and lock wait time). Then project-specific ones: holds granted vs rejected, expired holds, `PAYING` holds older than the timeout, and **oversell count (must always be 0, alert if not)**.

**Security:** validate seat ids belong to the event, a user can only confirm or release their own hold, rate limit by user and IP.

---

## 8. The independent verifier

A standalone tool that reads `hold_events` and `bookings` after any run and checks, without using `seats` or `holds` state:

1. **No double booking:** each seat appears in at most one booking.
2. **No overlapping active holds:** for every seat, the intervals between a `HELD` event and its `RELEASED`/`EXPIRED`/`BOOKED` event never overlap another hold on the same seat.
3. **Booked implies held:** every `BOOKED` event is preceded by an active hold by the same hold id with no intervening release or expiry.
4. **Conservation:** bookings equal `min(seats, successful confirms)`.

The verifier is the reason the benchmark numbers can be trusted: a strategy that is fast but wrong fails here, regardless of what the strategy reports about itself. It is run after every load test and every failure-injection test.

---

## 9. Tradeoffs

| Decision | Chose | Rejected | Why |
|---|---|---|---|
| Source of truth | PostgreSQL | Redis only | Bookings need durability and transactions. Redis is the fast filter, not the record. |
| Default strategy | Decided by the benchmark | Picked in advance | Four strategies, three profiles. The write-up reports which wins where. |
| Expiry | Lazy + sweeper | Timers per hold | Correctness without depending on a timer firing on time. |
| Seat map | Cached, stale allowed | Always fresh | Display staleness is harmless. The hold path is where correctness lives. |
| Payment | Outside any transaction, behind `PAYING` | Inside the confirm transaction | A slow payment would otherwise hold row locks and exhaust the connection pool. |
| Clock | Database `clock_timestamp()` | App server time or `now()` | Servers drift and `now()` is frozen per transaction. |
| Redis hold release | Compare-and-delete | Plain `DEL` | Plain delete can remove another user's lock after a TTL lapse. |

---

## 10. LLD plan (revisit after pattern sessions)

```
api/            routers, request/response schemas (validation at the boundary)
services/       HoldService, BookingService, SeatMapService, PaymentClient
domain/         Seat, Hold, Booking + their state transitions
strategies/     SeatHoldStrategy (interface)
                  PessimisticLockStrategy | ConditionalUpdateStrategy
                  RedisFilterStrategy     | UniqueIndexStrategy
repositories/   SeatRepository, HoldRepository, BookingRepository, AuditRepository
infra/          db session, redis client, metrics, rate limiter, clock
workers/        expiry_sweeper
verifier/       invariant checks over the audit log (separate entry point)
realtime/       WebSocket hub, cursor replay (stretch)
```
- **Strategy pattern** for the four hold strategies. Adding a fifth means a new class, not an edited `if` chain (Open/Closed from L002).
- **State machine** for Seat (AVAILABLE → HELD → BOOKED, HELD → AVAILABLE) and Hold (ACTIVE → PAYING → CONFIRMED, ACTIVE/PAYING → EXPIRED, ACTIVE → RELEASED). Illegal transitions raise a domain error.
- **Dependency injection:** services receive repositories, the strategy and a clock; nothing constructs its own database client.
- **One error-translation point:** domain errors (`SeatUnavailable`, `HoldExpired`) map to HTTP codes in one handler.

---

## 11. Build plan and hour estimates

Estimates are the mentor's, made on 2026-12-08. They add up to roughly **34 hours** against the **25-hour budget** you set. The gap is real: this revision added strategy D, the verifier, the failure-injection suite and the `PAYING` flow. Nothing is dropped; the gap is tracked in [`TIME_LOG.md`](TIME_LOG.md).

| Milestone | Deliverable | Est. |
|---|---|---|
| M0 | Repo scaffold: tooling, CI, Compose, migrations, ADRs | 1h |
| M1 | Schema, seat map, the naive hold, and a test that reproduces the oversell | 3h |
| M2 | Strategies A and B behind one interface, audit log, **verifier**. The oversell test now passes. | 5h |
| M3 | Expiry (lazy + sweeper), `PAYING` confirm flow, idempotent confirm, mock payment, expiry-vs-confirm race test | 6h |
| M4 | Redis: seat-map cache, rate limit, strategy C (Lua), strategy D (unique index), Redis-down fallback | 6h |
| M5 | k6 harness, 4 strategies × 3 profiles × 3 runs, failure-injection suite, metrics, README with measured results and the strategy comparison | 8h |
| Stretch | Live seat map over WebSocket with reconnect replay | 5h |
| **Total** | | **34h** |

**Proof to publish:** the load-test scripts, the verifier output (`violations: 0`) for every run, and a strategy × profile table of throughput and p99.

---

## 12. Stretch: live seat map over WebSocket

Reuses the pattern from the Hemut project: Redis pub/sub as the cross-worker bus, and a cursor so a reconnecting client replays what it missed.
- Every state change writes a `hold_events` row; its `id` is the cursor.
- A client connects with `?after=<cursor>`; the server replays events after that id from `hold_events`, then switches to live.
- Pub/sub delivers live events across API workers. Dual connection pools (subscribe vs command) for the same reason as Hemut.
- Test: disconnect a client, make changes, reconnect with the last cursor, assert it sees exactly the missed events once.

---

## 13. Resume plan

Fill in **only measured numbers**:

- Built a ticket-booking backend that sold `<N>` seats to `<M>` concurrent users with zero oversells, confirmed by an independent invariant verifier over an append-only audit log.
- Benchmarked four concurrency strategies (row locks, conditional updates, Redis Lua filter, partial unique index) across three contention profiles; `<strategy>` reached `<X>` req/s at p99 `<Y>` ms under hot contention.
- Proved the database, not the cache, guarantees correctness by running the full sale with Redis stopped, flushed and seeded with stale keys: `<K>` oversells.

**Resume swap:** replace the AgentAudit entry with this project **only after** the README contains these measured numbers. Until then AgentAudit stays. Keep an AI-flavoured resume variant that retains AgentAudit.

---

## 14. Topics this uses

| Already studied | Not studied yet (learn while building) |
|---|---|
| 024 Transactions, 025 Isolation levels, 026 Locks and deadlocks, 027 MVCC | 076 Monitoring (four golden signals) |
| 032-037 Caching, cache-aside, staleness | 069 Retries and backoff (client side) |
| 056 Idempotency, 060 Kafka (replay-by-cursor idea), 061 Delivery guarantees | 099 Distributed locks (the Redis lock discussion) |
| 071 Rate limiting + Rate Limiter case study, Redis atomics (R01 partial) | |

**Interview questions it prepares:** BookMyShow / ticketing (case study #14), flash sale, inventory under contention, "how do you prevent double booking?", "what happens when the hold expires while the user is paying?", "can Redis alone guarantee this?"
