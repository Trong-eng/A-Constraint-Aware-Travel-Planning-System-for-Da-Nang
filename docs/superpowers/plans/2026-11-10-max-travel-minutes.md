# Optional travel limit implementation plan

> **For agentic workers:** Use superpowers:executing-plans or superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Support optional `max_travel_minutes` on both `studying` and `next_studying`.

**Architecture:** Parse an optional integer cap into requests, constrain the existing total travel expression, and independently validate/recompute it. Multi-day requests apply one total cap across all days.

**Tech Stack:** Python, OR-Tools CP-SAT, unittest.

**Spec:** User request in this chat: omitted/None means no extra condition; supplied limit is a hard constraint. JSON uses `null` for None. The limit includes all return legs and excludes waiting and visits; the utility objective is unchanged.

## Global constraints

- Default `max_travel_minutes: int | None = None` preserves existing positional callers and JSON inputs.
- Accept nonnegative integers; reject bools, strings, fractions and negative values. Zero is active.
- Cap the solver RHS at the trip horizon to accept huge, nonbinding user limits safely.
- Both branches currently point to the same initial commit with Python sources untracked. Save required source/tests/fixtures locally to both branches; preserve unrelated untracked files and the pre-existing README deletion.

## Review focus

- A zero cap cannot be tested by truthiness.
- An asymmetric return leg must count.
- Waiting/visit durations must not count.
- The validator must recompute travel even when reported totals are forged.
- Multi-day limits must be shared across days, not repeated independently per day.

## Tasks

- [ ] Single day: add failing route, parsing, validator and CLI tests in `tests/test_travel_limit.py`; run `.venv/bin/python -m unittest tests.test_travel_limit -q`; implement in `models.py`, `planner.py`, `validator.py`; rerun to green.
- [ ] Multiple days: add failing tests in `tests/test_multiday_models.py` and `tests/test_multiday_planner.py`; implement in `multiday_models.py`, `multiday_planner.py`, `tests/multiday_oracle.py`; verify the shared cap and randomized oracle comparisons.
- [ ] Reference oracles: test and update `objective_study.py`, `benchmark.py`, `tests/test_solver.py`; keep historical artifacts untouched.
- [ ] Document JSON examples in `data/README.md`; run `.venv/bin/python -m unittest discover -q`; request independent code review.
- [ ] Commit required files locally, fast-forward the second branch, and verify both branch trees and a clean exported checkout.
