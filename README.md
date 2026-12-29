# Agent Workflow Doctor

**A 10× faster AI component can make a workflow 0% faster. Find the bottleneck before you deploy.**

An offline, deterministic preflight tool for AI agent workflows: analyze dependency graphs, compare proposed configurations, inspect cost and latency trade-offs, and catch modeled budget regressions.

[**Try the Scenario Lab**](https://rajeshsoma-git.github.io/agent-workflow-doctor/optimizer-demo.html) · [Critical-path demo](https://rajeshsoma-git.github.io/agent-workflow-doctor/demo.html) · [Download the public alpha](https://github.com/rajeshsoma-git/agent-workflow-doctor/releases/tag/v0.3.0a0) · [Contribute](CONTRIBUTING.md)

[![Scenario Lab: synthetic latency and cost trade-offs](docs/assets/social-preview.png)](https://rajeshsoma-git.github.io/agent-workflow-doctor/optimizer-demo.html)

### Quick start (no installation)

1. Open the [Scenario Lab](https://rajeshsoma-git.github.io/agent-workflow-doctor/optimizer-demo.html).
2. Choose **Both constraints**: a 30 ms duration cap and a 20 micro-USD declared-cost cap.
3. Inspect why the 25 ms / 40 micro-USD alternative fails the cost cap and the 75 ms / 15 micro-USD alternative fails the duration cap. Download the input JSON to reproduce the scenario using the development CLI.

The example is synthetic, not a measurement of production performance. With both caps active, the supplied defaults offer no eligible complete-cost alternative. Missing required cost blocks a comparison rather than being treated as zero.

[View the actual Scenario Lab screen](docs/assets/scenario-lab-both-constraints.jpg).

**Replay your result locally.** Download all three JSON files from the lab into one folder. From that folder, in a fresh Python 3.10+ virtual environment with Git installed, run the following commands. This installs the pinned development preview with the optimizer. The v0.3 alpha below lacks the `scenarios` command.

~~~sh
python -m pip install "git+https://github.com/rajeshsoma-git/agent-workflow-doctor.git@b96fd82c47e63ac4c51a040ed329906a4e2f93fa"
workflow-doctor scenarios baseline.json manifest.json --policy policy.json
~~~

Compare each option’s status with the browser table. If they disagree, [report a reproducible mismatch](https://github.com/rajeshsoma-git/agent-workflow-doctor/issues/new) with the synthetic inputs, CLI version and expected versus actual result. Keep private traces and credentials out of reports.

**No API key. No network requests from the Scenario Lab after loading. No data upload.** The core runtime has no external runtime dependencies; optional adapters and build tools have their own dependencies.

| Availability | What you can try |
|---|---|
| Public release [v0.3.0a0](https://github.com/rajeshsoma-git/agent-workflow-doctor/releases/tag/v0.3.0a0) | Critical-path analysis, regression budgets, offline debugger, experimental offline OTLP and restricted LangGraph adapters. |
| Development preview (main, v0.5.0a0 source) | Scenario comparison and Pareto trade-offs, plus the browser Scenario Lab. This is not part of the tagged v0.3 alpha or published on PyPI. |

Public alpha: non-production preview. [Release checks](https://github.com/rajeshsoma-git/agent-workflow-doctor/actions/runs/52373223304) passed for Python 3.10/3.12/3.13, Chromium and the pinned LangGraph integration. [Post-merge development checks](https://github.com/rajeshsoma-git/agent-workflow-doctor/actions/runs/52406004965) passed, including 188 fixed-demo UI states checked against the Python optimizer. These are project-generated synthetic tests, not independent validation.

## Install the verified alpha

Python 3.10+ is required. Download the [wheel and checksum](https://github.com/rajeshsoma-git/agent-workflow-doctor/releases/tag/v0.3.0a0) from GitHub Releases. Verify the wheel against SHA256SUMS.txt, then run from your download directory:

```sh
python -m pip install agent_workflow_doctor-0.3.0a0-py3-none-any.whl
workflow-doctor --version
```

Download or clone the [tagged source](https://github.com/rajeshsoma-git/agent-workflow-doctor/tree/v0.3.0a0) for the reproducible examples. From that source directory, use the installed CLI:

```sh
workflow-doctor analyze examples/quote.json
workflow-doctor compare examples/quote.json examples/faster-pricing.json
```

Expected synthetic baseline: 600000 ms; faster pricing alone: 600000 ms. No performance claim beyond the supplied model.

## Scenario optimizer (development preview)

[Open the interactive scenario lab](https://rajeshsoma-git.github.io/agent-workflow-doctor/optimizer-demo.html) (synthetic examples only). Adjust latency and cost budgets, inspect all decisions, and download the exact inputs for CLI reproduction. No install or API key needed.

Compare explicit hypothetical alternatives against duration and cost budgets, and
see the non-dominated trade-offs with the exact reasons an option is blocked or
infeasible. This is a **source-only development preview**; the tagged v0.3 alpha
above does not include this command.

```sh
PYTHONPATH=src python -m agent_workflow_doctor.cli scenarios examples/scenarios-baseline.json examples/scenarios-manifest.json --policy examples/scenarios-policy.json
```

Budget passes are modeled under the supplied assumptions, not runtime measurements,
quality guarantees or proof of equivalent work. Unknown cost is never treated as
zero. See [scenario comparison](docs/scenario-optimizer.md) and the
[synthetic consistency lab](benchmarks/README.md).

## Run from source

From this repository directory:

```sh
python -m pip install .
workflow-doctor analyze examples/quote.json
workflow-doctor compare examples/quote.json examples/faster-pricing.json
workflow-doctor compare examples/quote.json examples/faster-eligibility.json
workflow-doctor rank examples/quote.json --factor 2
```

Alternatively, without installation, run from the repository directory on macOS/Linux:
```sh
PYTHONPATH=src python -m agent_workflow_doctor.cli analyze examples/quote.json
```

### The paradox

```mermaid
flowchart TD
  A[Prepare: 1 min] --> B[AI pricing: 2 min]
  A --> C[Eligibility: 8 min]
  B --> D[Finalize: 1 min]
  C --> D
  classDef critical fill:#ffdfa8,stroke:#a86500,color:#3c2600
  class A,C,D critical
```

| Synthetic scenario | Modeled workflow duration | Time saved |
|---|---:|---:|
| Baseline | 10 min | — |
| 10× faster pricing | 10 min | 0 min |
| 2× faster eligibility | 6 min | 4 min |

These are deterministic calculations for assumed durations, not measured application performance. The model assumes independent parallel branches and unlimited capacity.

## New in v0.2: catch a regression before deployment

Compare full baseline and candidate workflow definitions against explicit budgets:

```sh
workflow-doctor check examples/regression-baseline.json examples/regression-candidate.json --policy examples/regression-policy.json
```

The supplied synthetic candidate increases modeled duration from 5.7 s to 7.9 s and declared cost from $0.013 to $0.020. It exceeds the example budgets, so the command returns exit code **1**. This says nothing about production latency, model quality, or equivalent business outcomes.

Generate an offline interactive report:

```sh
workflow-doctor report examples/regression-baseline.json examples/regression-candidate.json --policy examples/regression-policy.json --output report.html
```

Open the generated file in your browser (no server or network). Switch between versions, filter task IDs, isolate critical tasks, and inspect predecessor/successor links, timings, slack and budget outcomes. The timeline shares one scale across versions. The report contains declared task data; do not publish confidential inputs. The report refuses to overwrite an existing file.

### Budget policy contract

```json
{
  "max_makespan_increase_bps": 1000,
  "max_cost_increase_bps": 1500,
  "max_makespan_ms": 6500,
  "max_total_cost_microusd": 16000
}
```

At least one budget is required. All configured budgets must pass. Relative limits are basis points (100 = 1%); thresholds are checked with exact integer arithmetic, inclusive of the limit. Absolute cost needs complete candidate costs; relative cost needs both totals. An unknown cost blocks a configured cost gate, never becomes zero. A zero baseline under a relative cap permits only a zero candidate. By default, task IDs and dependencies must match; set `"allow_topology_change": true` only after reviewing the change and comparable workload. This does not establish semantic equivalence.

- **Exit 0:** all configured gates pass.
- **Exit 1:** FAIL (budget exceeded) or BLOCKED (required evidence missing or topology not permitted).
- **Exit 2:** invalid input/policy or file error.
- JSON output retains individual checks and reasons, even when a FAIL and BLOCKED coexist.

### CI integration (shell step)

Run on the baseline and candidate workflow snapshots produced by your own trusted application or benchmark. Keep the budget policy outside candidate-controlled inputs, pin dependencies in production, and enforce equivalent workload and quality separately. The reusable GitHub Action remains a separate experimental prototype, held pending genuine cross-fork validation. The experimental offline OTLP import is described below.

```yaml
- name: Check declared workflow budgets
  run: workflow-doctor check baseline.json candidate.json --policy trusted-policy.json
```

## Define your own workflow

```json
{
  "tasks": [
    {"id": "retrieve", "duration_ms": 800},
    {"id": "policy", "duration_ms": 150},
    {"id": "generate", "duration_ms": 1400, "depends_on": ["retrieve", "policy"], "cost_microusd": 25000}
  ]
}
```

- IDs: unique, 1–64 ASCII letters, digits, period, underscore or dash (must start with an alphanumeric).
- Durations: nonnegative integers in milliseconds.
- Dependencies: optional array of task IDs; each dependency is mandatory and must finish before the task starts.
- Costs: optional nonnegative integers in millionths of US dollars; 25000 means USD 0.025. Missing or null means unknown, not zero.
- Maximum 500 tasks and 1 MiB per CLI input. All tasks execute exactly once; cycles are rejected.
- Cost total is null if any task cost is missing, with known subtotal and unknown tasks reported separately.

To compare a potential improvement, create an override file:

```json
{"retrieve": {"duration_ms": 400}, "generate": {"cost_microusd": 15000}}
```

```sh
workflow-doctor compare workflow.json overrides.json
```

The analysis and check commands emit JSON to stdout; errors go to stderr and invalid input exits 2. The output includes modeled makespan, representative critical path, all zero-slack tasks, task start/finish times, slack, cost completeness, and scenario deltas. The rank command recomputes the DAG after speeding up each individual task by a factor (integer ceiling, cost held constant). It ranks modeled time saved, not return on investment. Ties are deterministic.

## Reuse in Python or an agent

```python
from agent_workflow_doctor import analyze
result = analyze({"tasks": [{"id": "call", "duration_ms": 500}]})
assert result["makespan_ms"] == 500
```

An optional [agent skill](skills/workflow-doctor/SKILL.md) provides a local analysis procedure. Copy it into your agent's supported skill directory manually; refer to that agent's current documentation. It does not install anything or execute remote commands. Agent integrations are not yet independently tested.

## How it works

Topological sorting finds earliest possible start and finish times. A reverse pass finds latest starts given the modeled makespan. Zero slack identifies every critical task, including tied paths. Scenario changes recompute the entire graph, so the bottleneck can move. Single-task ranking evaluates the DAG once per task. Integer arithmetic is used for durations and costs.

## Limitations

This is not a live runtime trace collector, LLM quality evaluator, policy enforcement layer, compliance certification, real-world latency predictor, or full scheduler. Each supplied graph models a fixed topology, one execution per task, deterministic durations, unconditional dependencies and unlimited parallel capacity. It does not model queues, workers, contention, retries, conditional routing, failures, caching, stochastic latency or provider prices. Results may be optimistic compared with actual systems. Do not use a modeled result as proof of production performance. Inputs must be authorized; avoid storing private traces or credentials.

## Related work and research context

Critical-path analysis is established. [CRISP](https://github.com/uber-research/CRISP) and [Calligator](https://github.com/google/calligator) analyze distributed traces; [AgentTrace](https://github.com/happli-sys/AgentTrace) focuses on agent runtime diagnostics. This project is deliberately narrower: locally test a proposed dependency graph and explicit what-if changes before runtime instrumentation. It does not claim comparative superiority.

The commercial workflow example is an illustrative extension inspired by Rajesh Soma's published CPQ optimization framework: [DOI 10.48084/etasr.18471](https://doi.org/10.48084/etasr.18471). The paper's literature/benchmark-based assessment did not evaluate this tool.

## Development

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
# Optional with separately installed Playwright and Chromium:
python tests/browser_smoke.py
```

Contributions welcome via reproducible bug reports and focused pull requests. Start with the [contributor guide](CONTRIBUTING.md). Include only synthetic fixtures instead of private data. See [security notes](SECURITY.md). MIT-licensed.

## Interactive example

Open [docs/demo.html](docs/demo.html) locally in a browser. The four-task example allows you to adjust both branches without installing Python. The demo is narrowly scoped to that synthetic example; arbitrary validated graphs use the report command above.
## Experimental v0.3: local OTLP JSON import

This experimental extension accepts one saved OTLP/HTTP JSON trace request, not a live collector, SDK-specific console output, JSON Lines, protobuf binary, Jaeger, or general-purpose trace backend. Synthetic fixtures only are shipped. It is not a full schema validator or OTLP receiver; ignored fields are not validated.

```sh
PYTHONPATH=src python -m agent_workflow_doctor.cli otel-summary examples/otel-synthetic.json
PYTHONPATH=src python -m agent_workflow_doctor.cli otel-workflow examples/otel-synthetic.json --manifest examples/otel-manifest.json > /tmp/awd-explicit.json
PYTHONPATH=src python -m agent_workflow_doctor.cli analyze /tmp/awd-explicit.json
```

Summary outputs one entry per trace: span/root counts, missing-parent and missing-interval counts, envelope and interval union/gap in exact decimal nanosecond strings. On the fixture, 5 spans yield 120 ms envelope, 110 ms union and 10 ms uncovered. Nested/overlapping spans are counted once in the union. These are observations of recorded timestamps, **not CPU/compute time, service utilization, a complete latency measurement, or causal critical path**. Distributed clocks may disagree; sampling, incomplete exports and unsynchronized clocks make completeness unknowable. Null cost stays unknown; no inference from attributes, tokens or billing. Zero durations are permitted when both timestamps are nonzero and equal. Zero/absent timestamps are treated as unknown; invalid reversed intervals, duplicate IDs and parent cycles fail closed. Missing expected resource/scope/span arrays and an explicitly empty export fail closed because they provide no usable evidence. Unknown unrelated fields are ignored. Multiple recorded roots are labeled ambiguous/nonconforming in the summary, and explicit conversion rejects them. Parent chains are checked iteratively with linear-time memoization.

The separate explicit export requires an independently justified finish-to-start dependency list for every selected span and a caller attestation. It rejects missing/duplicate selections, incomplete recorded parent chains, selected ancestor/descendant pairs, invalid DAGs, and dependencies that contradict observed timestamps. Links, parent relationships and sequence are NEVER turned into finish-to-start edges automatically. The source of edge justification is caller responsibility; an attestation is not independently verified by software. Select only spans known to represent distinct model tasks; disjoint parent trees do not prove separate operations. **Duration is rounded UP independently per task to integer milliseconds (1 ns becomes 1 ms).** This matches existing core units, not measured equivalence; rounding may materially inflate tiny-duration tasks. For the synthetic example the caller-specified graph makespan is 55 ms under deterministic unlimited-concurrency assumptions, not a reconstruction of the 120 ms observation. Queues, gaps, contention, omitted work, clock skew, duration variability and external systems are not modeled. No cost data are emitted, preserving unknown costs.

Save sanitized caller-authorized data only, locally. Names, attributes, events, links and resource contents are not included in CLI output, but trace IDs and task names remain potentially sensitive. Only use sanitized identifiers; duplicate-key errors omit raw key names. Input cap 1 MiB and 5,000 spans; explicit workflows capped at 500 tasks. This offline experimental subset accepts lowerCamelCase fields, hex IDs, and integer/string decimal timestamps; it deliberately rejects floating/exponential timestamp encodings. It is not a network parser or an OTLP compliance claim.

References checked Dec. 28, 2026:
- [OpenTelemetry OTLP specification, OTLP/HTTP JSON encoding](https://opentelemetry.io/docs/specs/otlp/) (v1.12.0 at check): hex identifiers, integer enum values, lowerCamelCase keys and 64-bit integer encoding.
- [OpenTelemetry traces data model](https://opentelemetry.io/docs/specs/otel/trace/data-model/) (release candidate at check): parent causality, links, skew, incomplete traces. Trace causality is not the finish-to-start workflow scheduling model.
- [OpenTelemetry tracing API](https://opentelemetry.io/docs/specs/otel/trace/api/): span identity, timing and relationships.

Prototype tests use only locally constructed synthetic records. No real SDK/collector output or independent external experiment has been verified.

[Reproduction guide and scope comparison](docs/adapter-preview.md).

### Experimental LangGraph static model adapter

The optional adapter supports a trusted uncompiled **LangGraph 1.3.6** (requires Python 3.11+; locally tested on Python 3.12)
StateGraph with an explicitly modeled, unconditional linear sequence. Install
from the checkout with `pip install ".[langgraph]"`. The caller provides
durations, exact dependencies and optional costs, and explicitly attests the
one-shot execution assumptions. The adapter does not measure runtime or prove
that node code cannot change control flow. It rejects visible branching,
cycles, nested compiled graphs and configured execution policies.
See [the adapter contract](docs/langgraph-adapter.md).
