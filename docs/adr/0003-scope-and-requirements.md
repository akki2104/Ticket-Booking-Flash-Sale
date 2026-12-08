# ADR 0003: Scope and requirements (design review, Step 1)

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

Step 1 of the 7-step framework (topic 002): clarify and scope before any design. The draft plan's
requirements section mixed solutions into the requirements ("stays correct if Redis is down", "use the
database clock", "WebSocket updates"), had no availability or durability target, no number for seat-map
staleness, and left reserved seating versus general admission ambiguous.

## Decisions

**D1. Inventory model: reserved seats.** Users pick specific seats and a request can span several
seats, which is where overlap, deadlock ordering and all-or-nothing behaviour become real.
Rejected: a general-admission counter (one atomic `UPDATE`, little to learn) and building both (two
designs against a budget that is already over).

**D2. Hold semantics: hold, then confirm, with expiry.** A seat is held for a fixed window while the user
pays, then confirmed or released. This is the common pattern in ticketing because a seat is unique and
perishable. Rejected: pay-first with no hold (a user can pay and then lose the seat, so refunds become
the normal path) and a waiting room plus hold (see D3).

**D3. Fairness: first request to reach the database wins; fairness and a waiting room are out of
scope.** Admission control is a separate component from a hold strategy, and it costs time the budget
does not have. **Known limitation:** under contention, network timing decides who wins a seat. The
mitigation we would add is a waiting room or arrival-ordered queue in front of the hold path.

## Requirements

**Functional**
- List events and show each seat's status.
- Hold 1 to 4 seats, all-or-nothing, for 5 minutes.
- One active hold per user per event.
- Confirm a hold into a booking after a mock payment. A retried confirm returns the same booking.
- Release a hold early, or let it expire.
- Users see seat-status changes. How they are delivered is a design choice, not a requirement.

**Non-functional**

| Quality | Target | Reason |
|---|---|---|
| Correctness | Oversell count is 0. A seat is never actively held by two users at once. | An invariant, so no percentile. Selling a seat twice is the failure the project exists to prevent. |
| Correctness independence | Losing any cache or other non-authoritative component never causes a wrong booking. It may only cost speed or sales. | Correctness must not depend on components that can be flushed or wrong (ADR 0001). |
| Latency | Hold request p99 < 200 ms at 1,000 requests/s | A measured target on one laptop, not a production claim. |
| Freshness | Seat map at most 5 s stale. Hold and confirm are never stale. | Display staleness is harmless: a stale click is rejected correctly at hold time. |
| Durability | A confirmed booking is never lost on a crash (RPO 0) | Money was taken. |
| Availability | 99.9% for hold and confirm during the sale window. Correctness wins over availability: fail closed. | Refusing a request is recoverable; a double-sold seat is not. |
| Abuse | Per-user rate limiting | One client must not hoard inventory. |

**Out of scope:** real payments, pricing tiers, refunds beyond one mock path, user accounts beyond a user
id, a full UI, fairness and waiting room (D3), general admission (D1).

**Moved out of Step 1** (these are design, not requirements):
- Using the database clock for expiry comparisons goes to the Step 5 and 6 notes.
- WebSocket becomes the stretch implementation of the freshness requirement. Polling the cached seat map
  already meets the 5 s target.

## Consequences

- The 4-seat limit, one-hold-per-user rule and the numeric targets are design targets proposed during
  the review and accepted as proposed. Step 2 (estimation) may revise them.
- General admission (draft plan section 6.5) is dropped from the build.
- **Deferred:** the clarifying-questions exercise for Step 1 was skipped by choice on 2026-12-08 and is
  to be revisited before the design review closes.
