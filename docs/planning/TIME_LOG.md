# P01 Time Log

Tracks hours spent on Project 1 (Ticket Booking / Flash Sale) against the budget you set.
**Scope is locked: nothing is cut.** This file exists so the cost is visible, not so scope shrinks.

**Budget:** 25h (set 2026-12-08) · **Mentor estimate for full scope:** ~34h · **Gap:** ~9h (36% over budget)

## How the warnings work
| Hours logged | Warning issued |
|---|---|
| 12.5h (50%) | Check: should be through M2. If not, say how far behind. |
| 20h (80%) | State hours remaining by the estimate and the projected finish. |
| 25h (100%) | Budget reached. State remaining estimated hours. Scope stays. |
| Every +5h after | One-line reminder with the running total. |

A warning is one line, stated once per threshold. It never changes scope.

## Estimate vs actual

| Milestone | Est. | Actual | Delta | Done |
|---|---|---|---|---|
| M0 Scaffold | 1h | | | |
| M1 Schema + naive oversell repro | 3h | | | |
| M2 Strategies A, B + audit log + verifier | 5h | | | |
| M3 Expiry, PAYING confirm, idempotency, race test | 6h | | | |
| M4 Redis (cache, limiter, strategy C) + strategy D | 6h | | | |
| M5 k6 harness, benchmark matrix, failure injection, README | 8h | | | |
| Stretch: WebSocket seat map | 5h | | | |
| **Total** | **34h** | | | |

## Session log
| Date | Work | Hours | Running total |
|---|---|---|---|
| 2026-12-08 | Design revision, repo created, scaffold started | | |

## Honesty notes
- Estimates are the mentor's, not measured. Expect error in both directions.
- Hours are the learner's working time. Mentor-generated scaffold is counted at the learner's review time, not generation time.
- Interview preparation (case studies, mocks) is the competing use of this time. The project does not replace it.
