# v0.1.0 pre-release review — 2026-12-28

This is an internal adversarial review, not an independent external audit.

| Challenge | Result |
|---|---|
| Critical path and slack, ties, disconnected graphs, zero durations, reordered input | Tests passed; critical path is a representative longest dependency path, not all paths. |
| Random DAG correctness | 150 seeded small DAGs compared with exhaustive increasing-path enumeration, including tied critical tasks. |
| Scenario bottleneck switching | Tests passed, 10× pricing improvement saves 0 ms while halving eligibility saves 240,000 ms in synthetic quote graph. |
| Cost truthfulness | Unknown costs stay unknown, known subtotals separate, scenario cost comparison unavailable if either complete total missing. |
| Invalid data | Duplicate IDs/JSON keys/dependencies, cycles, unknown dependencies, unsafe identifiers, negative/floating/bool durations, NaN/Infinity, oversized payload rejected in tests. |
| CLI packaging | Local wheel built and installed into fresh venv; test suite passed on Python 3.12. |
| Security surface | Runtime uses standard library, no network, eval or shell execution; bounded inputs. No audit of Python interpreter or build tooling. |
| Market uniqueness | Critical-path ideas are established and competing tools exist; narrow offline planning use case, not a novelty or superiority claim. |
| Real-world fidelity | NOT VALIDATED: no queues, conditional paths, retries, resource contention or empirical production evidence. |
| Compatibility | Python 3.10 and 3.13 declared/CI configuration prepared; not locally tested. Agent skill integration untested. |
| Independent adoption | None verified. Stars/downloads not measured. |

Do not market as a security gate, production benchmark, first-of-kind invention, or guaranteed latency reduction. Treat this as an experimental v0.1.0. Future priority: import carefully scoped, sanitized DAG data and validate predictions against public reproducible workflow measurements.

Demo JavaScript: five assertions passed with a mock DOM in Node. Browser visual/interaction verification was unavailable because the local Chromium executable is missing. Do not claim visual QA or cross-browser validation.
