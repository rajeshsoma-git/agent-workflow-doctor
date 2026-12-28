"""Create offline HTML debugger from validated graphs; no client-side network."""
import json
from importlib.resources import files
from .core import analyze, parse_workflow, WorkflowError
from .regression import check_regression

def _view(raw):
    tasks = {t.id: t for t in parse_workflow(raw)}
    result = analyze(raw)
    for row in result["tasks"]:
        task = tasks[row["id"]]
        row["depends_on"] = list(task.depends_on)
        row["duration_ms"] = task.duration_ms
        row["cost_microusd"] = task.cost_microusd
    return result

def render_report(baseline, candidate=None, policy=None):
    if policy is not None and candidate is None:
        raise WorkflowError("report policy requires candidate")
    data = {
        "baseline": _view(baseline),
        "candidate": _view(candidate) if candidate is not None else None,
        "gate": None if policy is None else check_regression(baseline, candidate, policy),
    }
    # Script raw-text context: escape HTML delimiters, not just quotes.
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    template = files("agent_workflow_doctor").joinpath("debugger.html").read_text(encoding="utf-8")
    return template.replace("__WORKFLOW_DATA__", payload, 1)
