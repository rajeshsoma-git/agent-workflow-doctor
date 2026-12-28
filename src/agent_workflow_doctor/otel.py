"""Offline OTLP JSON timing summaries; no inferred workflow edges."""
from dataclasses import dataclass
import re
from .core import WorkflowError, parse_workflow, _keys, MAX_NODES

UINT64 = 2**64 - 1
NS_PER_MS = 1_000_000
MAX_SPANS = 5000

@dataclass(frozen=True)
class Span:
    trace_id: str
    span_id: str
    parent_id: str | None
    start: int | None
    end: int | None

def _object(v):
    if not isinstance(v, dict):
        raise WorkflowError("expected OTLP JSON object")
    return v

def _array(v):
    if not isinstance(v, list):
        raise WorkflowError("expected OTLP JSON array")
    return v

def _identifier(v, length):
    if not isinstance(v, str) or not re.fullmatch(f"[a-fA-F0-9]{{{length}}}", v) or int(v, 16) == 0:
        raise WorkflowError("missing or invalid OTLP identifier")
    return v.lower()

def _ns(v):
    # Omitted or zero timestamps do not establish a measured interval.
    if v is None:
        return None
    if isinstance(v, str) and re.fullmatch(r"[0-9]{1,20}", v):
        v = int(v)
    if type(v) is not int or not 0 <= v <= UINT64:
        raise WorkflowError("invalid OTLP unsigned nanosecond timestamp")
    return v or None

def parse_trace_export(raw):
    """Accepted subset of OTLP/HTTP ExportTraceServiceRequest JSON."""
    raw = _object(raw)
    if "resourceSpans" not in raw:
        raise WorkflowError("missing OTLP resourceSpans")
    traces = {}
    count = 0
    for resource in _array(raw["resourceSpans"]):
        resource = _object(resource)
        if "scopeSpans" not in resource:
            raise WorkflowError("missing OTLP scopeSpans")
        for scope in _array(resource["scopeSpans"]):
            scope = _object(scope)
            if "spans" not in scope:
                raise WorkflowError("missing OTLP spans")
            for span in _array(scope["spans"]):
                count += 1
                if count > MAX_SPANS:
                    raise WorkflowError("excessive span count")
                span = _object(span)
                trace_id = _identifier(span.get("traceId"), 32)
                sid = _identifier(span.get("spanId"), 16)
                parent = span.get("parentSpanId", "")
                parent = None if parent == "" else _identifier(parent, 16)
                start = _ns(span.get("startTimeUnixNano"))
                end = _ns(span.get("endTimeUnixNano"))
                if start is not None and end is not None and end < start:
                    raise WorkflowError("end timestamp precedes start timestamp")
                group = traces.setdefault(trace_id, {})
                if sid in group:
                    raise WorkflowError("duplicate span identifier in trace")
                group[sid] = Span(trace_id, sid, parent, start, end)
    if not count:
        raise WorkflowError("empty OTLP export: no span evidence")
    return traces

def _union(intervals):
    total = 0
    cursor = None
    for start, end in sorted(intervals):
        if cursor is None or start > cursor:
            total += end - start
            cursor = end
        elif end > cursor:
            total += end - cursor
            cursor = end
    return total

def _parent_checks(group, selected=frozenset()):
    """Linear parent validation, memoizing completion and selected ancestors."""
    memo = {}
    for sid in group:
        if sid in memo:
            continue
        path = []
        pending = set()
        current = sid
        while current in group and current not in memo:
            if current in pending:
                raise WorkflowError("cycle in recorded parent references")
            pending.add(current)
            path.append(current)
            current = group[current].parent_id
        complete, selected_above = memo.get(current, (current is None, False))
        selected_above = selected_above or current in selected
        for node in reversed(path):
            memo[node] = (complete, selected_above)
            selected_above = selected_above or node in selected
    return memo

def summarize(raw):
    traces = parse_trace_export(raw)
    result = []
    for tid, group in sorted(traces.items()):
        _parent_checks(group)
        timed = [s for s in group.values() if s.start is not None and s.end is not None]
        intervals = [(s.start, s.end) for s in timed]
        union = _union(intervals)
        envelope = max(b for a,b in intervals) - min(a for a,b in intervals) if intervals else None
        missing = sum(s.parent_id is not None and s.parent_id not in group for s in group.values())
        root_count = sum(s.parent_id is None for s in group.values())
        result.append({
            "trace_id": tid, "span_count": len(group), "timed_span_count": len(timed),
            "missing_interval_count": len(group)-len(timed), "missing_parent_count": missing,
            "recorded_root_count": root_count,
            "recorded_shape": "multiple_roots_nonconforming_or_ambiguous" if root_count > 1 else "partial_or_unverified",
            "observed_envelope_ns": str(envelope) if envelope is not None else None,
            "observed_interval_union_ns": str(union) if intervals else None,
            "observed_uncovered_ns": str(envelope-union) if envelope is not None else None,
            "total_cost_microusd": None,
            "completeness": "unknown",
            "workflow_dependencies_inferred": False,
        })
    return {
        "model": "observed timestamps in supplied OTLP JSON; union is not compute time, envelope is not critical path",
        "limitations": [
            "partial export, sampling and unsynchronized clocks may distort observed intervals",
            "zero or absent timestamps excluded from observations; IDs remain correlation-sensitive",
            "cost not measured; no dependencies inferred from chronology, links or parent references"
        ],
        "traces": result,
    }

def explicit_workflow(raw, manifest):
    """Convert selected, measured spans using only independently supplied task dependencies."""
    _keys(manifest, {"trace_id", "tasks", "dependencies_are_finish_to_start"},
          {"trace_id", "tasks", "dependencies_are_finish_to_start"}, "manifest")
    if manifest["dependencies_are_finish_to_start"] is not True:
        raise WorkflowError("explicit finish-to-start dependency attestation required")
    traces = parse_trace_export(raw)
    tid = _identifier(manifest["trace_id"], 32)
    if tid not in traces:
        raise WorkflowError("selected trace missing")
    group = traces[tid]
    tasks = manifest["tasks"]
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= MAX_NODES:
        raise WorkflowError("invalid selected task count")
    mapped = {}
    workflow = {"tasks": []}
    selected = set()
    for t in tasks:
        _keys(t, {"id", "span_id", "depends_on"}, {"id", "span_id", "depends_on"}, "manifest task")
        sid = _identifier(t["span_id"], 16)
        if sid in selected or sid not in group:
            raise WorkflowError("duplicate or missing mapped span")
        selected.add(sid)
        s = group[sid]
        if s.start is None or s.end is None:
            raise WorkflowError("mapped span lacks complete measured interval")
        if not isinstance(t["id"], str):
            raise WorkflowError("invalid task identifier")
        mapped[t["id"]] = s
        workflow["tasks"].append({
            "id": t["id"], "duration_ms": (s.end - s.start + NS_PER_MS-1)//NS_PER_MS,
            "depends_on": t["depends_on"],
        })
    ancestry = _parent_checks(group, selected)
    if sum(s.parent_id is None for s in group.values()) > 1:
        raise WorkflowError("multiple recorded roots in selected trace")
    for sid in selected:
        complete, selected_above = ancestry[sid]
        if not complete:
            raise WorkflowError("mapped span ancestry incomplete; nesting cannot be excluded")
        if selected_above:
            raise WorkflowError("mapped parent/descendant spans may double count duration")
    parsed = parse_workflow(workflow)
    for task in parsed:
        for dep in task.depends_on:
            if mapped[dep].end > mapped[task.id].start:
                raise WorkflowError("explicit finish-to-start dependency conflicts with observed timestamps")
    # No cost fields: trace attributes are not assumed to represent task costs.
    return workflow
