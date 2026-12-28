# Agent Workflow Doctor — v0.5 development benchmark lab

This small offline reproducibility lab checks **synthetic model consistency** using
the unmodified v0.3 candidate model core and regression code. No upload, network,
LLM run, platform adoption, production data, live workload or source repository
modification is involved. It is not a released product or an independent evaluator.

## Run
Requires local Python 3.10+, standard library only. In this directory:

```sh
python3 -I -B benchmark_lab.py > report.json
python3 -I -B benchmark_lab.py --seed 991 --count 1000 > more-cases.json
python3 -B -m unittest discover -s tests -v
```

Use the **same Python version** for byte-for-byte reproducibility (reported in
the JSON; pseudorandom-library details can differ across versions). Default seed
20261228, 150 generated graph bundles and 11 fixed fixtures, seed/count included in the
output. Each generated bundle tests the basic model, one hypothetical override, all single-task speedups for a chosen factor, and one four-budget regression policy. The summary counts bundles, not individual assertions. Each generated task graph, oracle expectation and observed solver output
is persisted in the report. Count range 0–1000. Exit 0 means exact synthetic
model matches, 1 any mismatch, 2 malformed input/solver failure/argument error.
The CLI uses the repository checkout source; no installation is required.

## What is being tested
The machine-readable fixtures at `fixtures/cases.json` include:
- Enterprise quote: parallel pricing and eligibility with unknown eligibility
  cost; modeled makespan 600,000 ms, known cost 20,000 µUSD but total unknown.
- Parallel RAG: retrieval and policy checks converge before generation;
  modeled makespan 2,700 ms and declared complete cost 13,000 µUSD.
- Multi-agent hypothetical: planner, research/risk branches, compose, audit,
  respond; modeled makespan 950 ms and declared complete cost 10,600 µUSD.
- Cycle and missing dependency rejection; pass and over-budget regression;
  missing-cost BLOCKED; topology BLOCKED by default and explicit opt-in;
  nonzero candidate duration against zero relative baseline FAIL.

Fixed expected results are constructed from simple manual calculations. For
small valid model graphs a separately implemented forward path-enumeration
oracle enumerates every directed path and compares longest-path time, slack,
critical task membership, earliest start/finish, known and total cost, and missing-cost IDs. Representative critical paths must be valid source-to-sink maximum-weight paths; tie-break choice is not checked. It does
not invoke the target scheduling algorithm. Graphs are at most 8 nodes, 0–14
integer milliseconds, shuffled task/dependency order, possible missing costs,
arbitrary forward edges and disconnected components. Exhaustive enumeration is
intentionally limited to small DAGs; not a scalability measurement, general
property proof or external independent test. Fixed invalid cases check diagnostic substrings and budget cases compare hand-declared per-check statuses, not the solver against itself.
Each generated graph also gets one duration/cost override, compared with path-oracle results;
all single-task speedups for one factor (2–9) are recomputed by path enumeration and ranked;
and four randomized absolute/relative caps are independently evaluated using exact rational
ratios and explicit unknown/zero handling. Randomized regression uses the same topology;
fixed fixtures cover topology changes. Unit tests additionally verify a closed-form 500-task
chain with maximum declared duration/cost, count/value and selected schema/policy limits,
and mutations of start/finish, representative path, comparison, rank and regression outputs.
Task rows and regression check rows require exact cardinality, unique identities and expected identity sets before projected comparisons can pass. Mismatches include actual nested task rows/path and regression check rows for diagnosis.
This is not exhaustive input validation, topology mutation coverage, deterministic tie-break
verification, regression-report metadata verification, or a large-graph performance test. Separate algorithm and test are authored by the same AI workflow and
must not be described as an independently authored benchmark.

## Interpreting the reports
**Modeled:** fixed task durations, deterministic DAG scheduling under unlimited
parallel capacity, declared costs only. No resource constraints, queuing,
dynamic branches, retries, stateful loops, asynchronous cancellation,
stochastic latency, workload quality or actual budget spend. A branch in these
fixtures is a static parallel task path, not conditional logic. Retry scenarios
and dynamic branch semantics are excluded (not silently flattened); a user may
model a specifically chosen hypothetical DAG separately with explicit
assumptions, never equating it to execution.

**Measured:** optional `--timing` records one invocation's local harness wall
time in nanoseconds; excludes output serialization. This includes fixture I/O,
oracle and solver execution and is non-deterministic, not measured workflow
latency, an efficiency claim, or a comparable throughput score. Default is null
and reproducible. Results contain no actual runtime benchmark of AI agents.

**Unverified:** actual SDK/trace latency (see separate v0.3 candidate), accuracy,
deployment, token billing, scalability, throughput, production outcomes and
external reproducibility. Model consistency does not demonstrate major
significance, operational savings or EB-1A merits. The public lab should require
independent maintainer review, a separately authored holdout oracle, supported
Python execution and a documented release decision.

## Provenance and verification
The in-process report uses schema version 2. This is a private checkout-only harness for candidate 0.5.0a0, not a public or packaged v0.5 release.
Base reconstructed from verified main 16dec85de98378b685b242b1da2195ca01e4e8ec; all 39 existing file Git blob hashes matched the immutable commit. Core and regression code remain unchanged. No public version tag has changed. Fixtures and
oracle were AI-authored for local synthetic verification only. The private verification logs and SHA-256 digests are kept outside the public source delta. Do not describe the private prototype as a release or a public
benchmark result.
