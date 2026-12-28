# Scenario comparison (development preview)

Compare a bounded caller-provided list of alternative task models; no search
over possible graphs and no automatic restructuring. This is exact enumeration
of at most 64 complete candidate workflows, using the same deterministic DAG
model and integer-millisecond/microUSD units as AWD. It is an offline modeled
comparison, not a measured optimization, runtime forecast, equivalence proof,
or quality/security recommendation.

## Run

```sh
PYTHONPATH=src python -m agent_workflow_doctor.cli scenarios \
  examples/scenarios-baseline.json examples/scenarios-manifest.json \
  --policy examples/scenarios-policy.json
```

After normal package installation the equivalent command is
`workflow-doctor scenarios ... --policy ...`.

Library:
```python
from agent_workflow_doctor import optimize_scenarios
result = optimize_scenarios(baseline, manifest, policy)
```

Each scenario is `{"id": "safe-unique-name", "workflow": {"tasks": [...]}}`.
A complete explicit workflow avoids ambiguity when multiple duration, cost or
dependency fields change. A scenario that omits cost denotes unknown cost, not
inheritance from the baseline. The reserved ID `baseline` is evaluated under
the same policy, allowing the current design to dominate proposed alternatives.
No baseline or manifest mutation occurs. Invalid/duplicate IDs, invalid graphs,
invalid policy, and unknown manifest fields reject the entire input instead of
silently dropping options. All CLI source JSON files retain the existing 1 MiB
limit and duplicate-key/nonfinite-number rejection. Each workflow retains
existing task limits and validation.

Policy uses the existing regression budget schema (at least one numeric
budget), including exact basis-point thresholds, absolute makespan and cost
limits. The optional boolean `allow_topology_change` defaults false. A changed
set of task IDs or dependency edges is BLOCKED unless true; true permits
comparison but does not establish equivalent workload or correctness. The
caller must independently confirm whether changes preserve output quality,
business constraints, resource/parallelism limits, reliability and any other
required semantics.

## Outcomes

- `PARETO`: passes all constraints and has complete costs. No other eligible
  supplied option has both no worse makespan and no worse cost and one strictly
  better objective. All ties are retained. There is no total ranking or winner.
- `DOMINATED`: passes constraints and has complete costs, but another eligible
  option dominates it; exact dominating scenario IDs are provided.
- `INCOMPARABLE`: passes supplied constraints but total cost is unknown.
  It does not participate in the two-objective frontier. Known partial cost
  is displayed only as partial information, never as total cost.
- `BLOCKED`: required data missing or topology comparison lacks permission.
  Individual checks preserve any simultaneous budget failures; the underlying
  existing regression status is retained.
- `INFEASIBLE`: no blockers, but one or more budget violations.

Each option includes signed absolute deltas from baseline (null cost delta when either total is unknown), full constraint checks with limits and observed inputs for numerical budgets, and explicit lists of blocked and infeasible IDs. Displayed change basis points are rounded for readability; decisions use exact integer arithmetic. All comparisons use exact integer objectives and existing exact integer
budget comparisons. Unknown costs never participate in dominance; ordering is
lexicographic by ID, independent of manifest ordering. Equal objective values
are retained as distinct options. An empty frontier is valid and does not
mean no alternative exists outside the supplied list. CLI exit 0 means the
comparison completed; it does **not** mean a feasible scenario exists; exit 2
means invalid data or an I/O failure. The existing `check` command remains the
regression gate for CI.

The example is synthetic: baseline 50ms/30 microUSD, fast 25ms/40, cheap
75ms/15, all on the modeled frontier. Unknown cost is incomparable; a candidate
over 100ms is infeasible; the hypothetical parallel scenario is blocked without
explicit permission. No real runtime or customer data were used. Parallel
capacity remains unlimited in the core model, not a claim about actual capacity.

## Verification

Run `PYTHONPATH=src python -m unittest discover -s tests -p 'test_scenarios.py' -v`.
The scenario tests exercise ties, exact relative boundaries, ordering, cost
unknowns, no feasible options, topology changes, mixed blockers/failures,
unexpected inputs, 64-scenario ceiling, and CLI validation.
