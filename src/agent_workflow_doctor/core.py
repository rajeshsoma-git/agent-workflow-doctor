"""Deterministic DAG scheduling with explicit assumptions and integer units."""
from dataclasses import dataclass, replace
import heapq
import re

MAX_NODES = 500
MAX_VALUE = 10**12
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
MODEL = "deterministic dependency-only DAG; unlimited parallel capacity"

class WorkflowError(ValueError):
    """Invalid or unsupported workflow input."""

@dataclass(frozen=True)
class Task:
    id: str
    duration_ms: int
    depends_on: tuple[str, ...]
    cost_microusd: int | None = None

def _integer(value, field):
    if type(value) is not int or not 0 <= value <= MAX_VALUE:
        raise WorkflowError(f"{field}: expected integer from 0 to {MAX_VALUE}")
    return value

def _keys(value, permitted, required, field):
    if not isinstance(value, dict):
        raise WorkflowError(f"{field}: expected object")
    if set(value) - permitted or required - set(value):
        raise WorkflowError(f"{field}: missing or unknown fields")

def parse_workflow(raw):
    """Validate a JSON-like object and return immutable tasks."""
    _keys(raw, {"tasks"}, {"tasks"}, "workflow")
    nodes = raw["tasks"]
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= MAX_NODES:
        raise WorkflowError(f"tasks: expected 1–{MAX_NODES} entries")
    tasks = {}
    for node in nodes:
        _keys(node, {"id", "duration_ms", "depends_on", "cost_microusd"},
              {"id", "duration_ms"}, "task")
        name = node["id"]
        if not isinstance(name, str) or not ID.fullmatch(name):
            raise WorkflowError("task id: expected 1–64 safe identifier characters")
        if name in tasks:
            raise WorkflowError(f"duplicate task: {name}")
        deps = node.get("depends_on", [])
        if not isinstance(deps, list) or len(deps) > MAX_NODES or any(
            not isinstance(d, str) or not ID.fullmatch(d) for d in deps
        ):
            raise WorkflowError(f"{name}: invalid dependencies")
        if len(set(deps)) != len(deps):
            raise WorkflowError(f"{name}: duplicate dependencies")
        cost = node.get("cost_microusd")
        if cost is not None:
            cost = _integer(cost, f"{name}.cost_microusd")
        tasks[name] = Task(name, _integer(node["duration_ms"], f"{name}.duration_ms"),
                           tuple(sorted(deps)), cost)
    _order(tasks)
    return tuple(tasks[k] for k in sorted(tasks))

def _order(tasks):
    children = {k: [] for k in tasks}
    indegree = {}
    for k, t in tasks.items():
        indegree[k] = len(t.depends_on)
        for p in t.depends_on:
            if p not in tasks:
                raise WorkflowError(f"{k}: unknown dependency {p}")
            children[p].append(k)
    ready = [k for k, v in indegree.items() if not v]
    heapq.heapify(ready)
    order = []
    while ready:
        k = heapq.heappop(ready)
        order.append(k)
        for child in children[k]:
            indegree[child] -= 1
            if not indegree[child]:
                heapq.heappush(ready, child)
    if len(order) != len(tasks):
        raise WorkflowError("dependency cycle: only DAGs are supported")
    return order, children

def _analyze(tasks):
    order, children = _order(tasks)
    starts, ends, parents = {}, {}, {}
    for k in order:
        t = tasks[k]
        parent = min(t.depends_on, key=lambda p: (-ends[p], p), default=None)
        parents[k] = parent
        starts[k] = ends[parent] if parent is not None else 0
        ends[k] = starts[k] + t.duration_ms
    finish = min((k for k in order if not children[k]), key=lambda k: (-ends[k], k))
    total = ends[finish]
    path = []
    while finish is not None:
        path.append(finish)
        finish = parents[finish]
    latest_finish = {}
    latest_start = {}
    for k in reversed(order):
        latest_finish[k] = min((latest_start[c] for c in children[k]), default=total)
        latest_start[k] = latest_finish[k] - tasks[k].duration_ms
    known = sum(t.cost_microusd for t in tasks.values() if t.cost_microusd is not None)
    missing = sorted(k for k,t in tasks.items() if t.cost_microusd is None)
    return {
        "model": MODEL,
        "makespan_ms": total,
        "representative_critical_path": list(reversed(path)),
        "critical_tasks": [k for k in sorted(tasks) if latest_start[k] == starts[k]],
        "known_cost_microusd": known,
        "total_cost_microusd": None if missing else known,
        "unknown_cost_tasks": missing,
        "tasks": [{"id": k, "earliest_start_ms": starts[k], "earliest_finish_ms": ends[k],
                   "slack_ms": latest_start[k] - starts[k]} for k in order],
    }

def analyze(raw):
    """Compute earliest schedule, slack, representative longest path and known costs."""
    return _analyze({t.id: t for t in parse_workflow(raw)})

def compare(raw, overrides):
    """Compare explicit task duration/cost changes; topology is unchanged."""
    tasks = {t.id: t for t in parse_workflow(raw)}
    if not isinstance(overrides, dict) or not overrides:
        raise WorkflowError("overrides: expected nonempty object keyed by task id")
    changed = dict(tasks)
    for k, attrs in overrides.items():
        if k not in tasks:
            raise WorkflowError(f"unknown override task: {k}")
        _keys(attrs, {"duration_ms", "cost_microusd"}, set(), f"override {k}")
        if not attrs:
            raise WorkflowError(f"override {k}: no changes")
        fields = {}
        for field, value in attrs.items():
            fields[field] = None if field == "cost_microusd" and value is None else _integer(value, field)
        changed[k] = replace(tasks[k], **fields)
    before, after = _analyze(tasks), _analyze(changed)
    savings = before["makespan_ms"] - after["makespan_ms"]
    bc, ac = before["total_cost_microusd"], after["total_cost_microusd"]
    return {"baseline": before, "scenario": after, "time_saved_ms": savings,
            "time_saved_pct": None if not before["makespan_ms"] else
                round(100 * savings / before["makespan_ms"], 6),
            "cost_saved_microusd": None if bc is None or ac is None else bc-ac}

def rank_speedups(raw, factor=2):
    """Rank single-task speedups by modeled end-to-end time saved (not ROI)."""
    if type(factor) is not int or not 2 <= factor <= 1000:
        raise WorkflowError("factor: expected integer between 2 and 1000")
    tasks = {t.id: t for t in parse_workflow(raw)}
    baseline = _analyze(tasks)["makespan_ms"]
    rows = []
    for k, t in tasks.items():
        changed = dict(tasks)
        target = (t.duration_ms + factor - 1) // factor
        changed[k] = replace(t, duration_ms=target)
        after = _analyze(changed)["makespan_ms"]
        rows.append({"id": k, "target_duration_ms": target, "makespan_ms": after,
                     "time_saved_ms": baseline-after})
    return sorted(rows, key=lambda x: (-x["time_saved_ms"], x["id"]))
