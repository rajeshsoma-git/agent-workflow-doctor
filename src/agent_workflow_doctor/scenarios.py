"""Exact finite candidate comparison on an explicit deterministic DAG model."""
from .core import ID, MODEL, WorkflowError, parse_workflow
from .regression import check_regression, validate_policy

MAX_SCENARIOS = 64
BASELINE_ID = "baseline"


def optimize_scenarios(baseline, manifest, policy):
    """Compare full, caller-supplied workflows and return feasible Pareto sets.

    Strict minimization of modeled makespan and complete declared total cost.
    No candidate generation and no inference of equivalent quality/workload.
    The baseline participates if it meets the same constraints.
    """
    parse_workflow(baseline)
    policy = validate_policy(policy)
    if not isinstance(manifest, dict) or set(manifest) != {"scenarios"}:
        raise WorkflowError("scenario manifest: expected only scenarios")
    scenarios = manifest["scenarios"]
    if not isinstance(scenarios, list) or not 1 <= len(scenarios) <= MAX_SCENARIOS:
        raise WorkflowError(f"scenarios: expected 1–{MAX_SCENARIOS} candidate workflows")
    candidates = {BASELINE_ID: baseline}
    for entry in scenarios:
        if not isinstance(entry, dict) or set(entry) != {"id", "workflow"}:
            raise WorkflowError("scenario: expected id and complete workflow")
        name = entry["id"]
        if not isinstance(name, str) or not ID.fullmatch(name):
            raise WorkflowError("scenario id: expected 1–64 safe identifier characters")
        if name in candidates:
            raise WorkflowError("duplicate or reserved scenario id")
        try:
            parse_workflow(entry["workflow"])
        except WorkflowError as exc:
            raise WorkflowError(f"scenario {name}: {exc}") from exc
        candidates[name] = entry["workflow"]

    rows = {}
    eligible = {}
    for name in sorted(candidates):
        assessment = check_regression(baseline, candidates[name], policy)
        after = assessment["candidate"]
        row = {
            "id": name,
            "is_baseline": name == BASELINE_ID,
            "constraint_status": assessment["status"],
            "checks": assessment["checks"],
            "delta_from_baseline": {
                "makespan_ms": after["makespan_ms"] - assessment["baseline"]["makespan_ms"],
                "total_cost_microusd": (
                    None if after["total_cost_microusd"] is None
                    or assessment["baseline"]["total_cost_microusd"] is None
                    else after["total_cost_microusd"] - assessment["baseline"]["total_cost_microusd"]
                ),
            },
            "topology": assessment["topology"],
            "makespan_ms": after["makespan_ms"],
            "total_cost_microusd": after["total_cost_microusd"],
            "known_cost_microusd": after["known_cost_microusd"],
            "unknown_cost_tasks": after["unknown_cost_tasks"],
            "dominated_by": [],
        }
        statuses = {check["status"] for check in assessment["checks"]}
        if "BLOCKED" in statuses:
            # Surface blockers even when other constraints fail.
            row["status"] = "BLOCKED"
        elif "FAIL" in statuses:
            row["status"] = "INFEASIBLE"
        elif row["total_cost_microusd"] is None:
            row["status"] = "INCOMPARABLE"
        else:
            eligible[name] = (row["makespan_ms"], row["total_cost_microusd"])
        rows[name] = row

    # Exact pairwise dominance; equal objective vectors do not dominate each
    # other. Preserve all ties rather than arbitrarily choosing a winner.
    for name, (duration, cost) in eligible.items():
        dominators = sorted(other for other, (other_duration, other_cost) in eligible.items()
                            if (other_duration <= duration and other_cost <= cost
                                and (other_duration < duration or other_cost < cost)))
        rows[name]["dominated_by"] = dominators
        rows[name]["status"] = "DOMINATED" if dominators else "PARETO"
    summaries = [rows[name] for name in sorted(rows)]
    return {
        "schema_version": 1,
        "model": MODEL,
        "scope": ("modeled duration and declared cost under supplied assumptions; "
                  "does not establish equivalent quality, workload, correctness, or real runtime"),
        "policy": policy,
        "objectives": ["minimize makespan_ms", "minimize total_cost_microusd"],
        "baseline_included_when_eligible": True,
        "pareto_ids": [row["id"] for row in summaries if row["status"] == "PARETO"],
        "incomparable_ids": [row["id"] for row in summaries if row["status"] == "INCOMPARABLE"],
        "blocked_ids": [row["id"] for row in summaries if row["status"] == "BLOCKED"],
        "infeasible_ids": [row["id"] for row in summaries if row["status"] == "INFEASIBLE"],
        "inputs": summaries,
    }
