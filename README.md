# Agent Workflow Doctor

**A 10× faster AI component can make a workflow 0% faster. Find out why before deploying it.**

A deterministic, dependency-only preflight simulator for AI agent workflows. Model a workflow as a directed acyclic graph (DAG), locate its critical path, compare proposed optimizations, and identify which individual task speedups would actually reduce end-to-end time.

No LLM API key. No telemetry. No service to deploy. No runtime dependencies.

> **Status:** v0.2.0 preview. Model-based regression checks and a local interactive debugger. This is not a runtime observability system or proof of measured speedups.

## Try it in 60 seconds

Python 3.10+ is required. From this repository directory:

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

Run on the baseline and candidate workflow snapshots produced by your own trusted application or benchmark. Keep the budget policy outside candidate-controlled inputs, pin dependencies in production, and enforce equivalent workload and quality separately. A standalone packaged GitHub Action and OpenTelemetry import are future work.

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

This is not a runtime trace parser, LLM quality evaluator, policy enforcement layer, compliance certification, real-world latency predictor, or full scheduler. Each supplied graph models a fixed topology, one execution per task, deterministic durations, unconditional dependencies and unlimited parallel capacity. It does not model queues, workers, contention, retries, conditional routing, failures, caching, stochastic latency or provider prices. Results may be optimistic compared with actual systems. Do not use a modeled result as proof of production performance. Inputs must be authorized; avoid storing private traces or credentials.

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

Contributions welcome via reproducible bug reports and focused pull requests. Include synthetic fixtures instead of private data. See [security notes](SECURITY.md). MIT-licensed.

## Interactive example

Open [docs/demo.html](docs/demo.html) locally in a browser. The four-task example allows you to adjust both branches without installing Python. The demo is narrowly scoped to that synthetic example; arbitrary validated graphs use the report command above.
