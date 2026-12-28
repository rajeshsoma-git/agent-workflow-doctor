"""Strict, deterministic pre-deployment budget checks for explicitly supplied DAGs."""
from .core import analyze, parse_workflow, WorkflowError, MODEL

BUDGETS = {
    "max_makespan_ms": ("makespan_ms", False),
    "max_makespan_increase_bps": ("makespan_ms", True),
    "max_total_cost_microusd": ("total_cost_microusd", False),
    "max_cost_increase_bps": ("total_cost_microusd", True),
}
MAX_BUDGET = 500 * 10**12
MAX_BPS = 1_000_000

def validate_policy(policy):
    if not isinstance(policy, dict) or set(policy) - (set(BUDGETS) | {"allow_topology_change"}):
        raise WorkflowError("policy: unknown fields or not an object")
    if not set(policy) & set(BUDGETS):
        raise WorkflowError("policy: at least one budget is required")
    if type(policy.get("allow_topology_change", False)) is not bool:
        raise WorkflowError("allow_topology_change: expected boolean")
    for field, (_, relative) in BUDGETS.items():
        if field in policy:
            bound = MAX_BPS if relative else MAX_BUDGET
            if type(policy[field]) is not int or not 0 <= policy[field] <= bound:
                raise WorkflowError(f"{field}: expected integer in [0, {bound}]")
    return dict(policy)

def graph_signature(raw):
    return {task.id: task.depends_on for task in parse_workflow(raw)}

def check_regression(baseline, candidate, policy):
    """Return a machine-readable report; BLOCKED means no safe pass can be inferred.

    Relative limits are nonnegative basis points, checked with exact integer
    arithmetic. A zero baseline permits only zero candidate under a relative cap.
    Absolute cost checks need only complete candidate cost; relative checks
    require both complete totals. Topology changes require explicit opt-in.
    """
    policy = validate_policy(policy)
    before, after = analyze(baseline), analyze(candidate)
    b_graph, a_graph = graph_signature(baseline), graph_signature(candidate)
    added = sorted(set(a_graph) - set(b_graph))
    removed = sorted(set(b_graph) - set(a_graph))
    changed = sorted(k for k in set(b_graph) & set(a_graph) if b_graph[k] != a_graph[k])
    changed_topology = bool(added or removed or changed)
    topology_allowed = policy.get("allow_topology_change", False)
    checks = [{
        "name": "topology", "status": "BLOCKED" if changed_topology and not topology_allowed else "PASS",
        "reason": ("topology changed; explicitly opt in after review" if changed_topology and not topology_allowed
                   else "topology change explicitly permitted" if changed_topology else "same task IDs and dependencies"),
    }]
    for field, (metric, relative) in BUDGETS.items():
        if field not in policy:
            continue
        b, a, threshold = before[metric], after[metric], policy[field]
        if a is None or (relative and b is None):
            status, reason = "BLOCKED", "required cost data missing; unknown is not zero"
        elif relative and b == 0:
            status, reason = ("PASS", "zero baseline and candidate") if a == 0 else (
                "FAIL", "positive candidate against zero baseline")
        else:
            passed = ((a - b) * 10_000 <= b * threshold if relative else a <= threshold)
            status = "PASS" if passed else "FAIL"
            reason = "within budget" if passed else "budget exceeded"
        checks.append({
            "name": field, "metric": metric, "status": status, "limit": threshold,
            "baseline": b, "candidate": a, "delta": None if b is None or a is None else a - b,
            "change_bps": None if b is None or a is None or b == 0 else round((a - b)*10_000/b, 6),
            "reason": reason,
        })
    statuses = {c["status"] for c in checks}
    result = "FAIL" if "FAIL" in statuses else "BLOCKED" if "BLOCKED" in statuses else "PASS"
    return {
        "schema_version": 1, "status": result, "model": MODEL,
        "scope": "modeled duration and declared cost only; does not establish equivalent quality, workload, or real runtime",
        "policy": policy, "topology": {"changed": changed_topology, "added": added, "removed": removed,
                                        "dependency_changes": changed, "allowed": topology_allowed},
        "baseline": before, "candidate": after, "checks": checks,
    }
