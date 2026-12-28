"""No network calls, shell execution, or dependency on an AI provider."""
import argparse
import json
from pathlib import Path
import sys
from .core import analyze, compare, rank_speedups, WorkflowError
from . import __version__
from .regression import check_regression
from .report import render_report
from .otel import summarize, explicit_workflow
from .scenarios import optimize_scenarios

MAX_BYTES = 1024 * 1024

def _pairs(items):
    out = {}
    for k, v in items:
        if k in out:
            raise WorkflowError("duplicate JSON key")
        out[k] = v
    return out

def _constant(_):
    raise WorkflowError("non-finite JSON numbers are not permitted")

def load(path):
    with Path(path).open("rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise WorkflowError("input exceeds 1 MiB")
    return json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)

def main(argv=None):
    p = argparse.ArgumentParser(description="Offline agent workflow preflight simulator")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("analyze", "compare", "rank"):
        s = sub.add_parser(name)
        s.add_argument("workflow")
        if name == "compare":
            s.add_argument("overrides")
        if name == "rank":
            s.add_argument("--factor", type=int, default=2)
    gate = sub.add_parser("check", help="check a candidate against predeclared budgets")
    gate.add_argument("workflow", help="baseline full workflow JSON")
    gate.add_argument("candidate", help="candidate full workflow JSON")
    gate.add_argument("--policy", required=True, help="budget policy JSON")
    report = sub.add_parser("report", help="generate a self-contained interactive HTML debugger")
    report.add_argument("workflow")
    report.add_argument("candidate", nargs="?")
    report.add_argument("--policy")
    report.add_argument("--output", required=True, help="new HTML path (will not overwrite)")
    otel = sub.add_parser("otel-summary", help="summarize local OTLP/HTTP JSON timing observations")
    otel.add_argument("workflow", help="local OTLP trace request JSON (no upload)")
    convert = sub.add_parser("otel-workflow", help="map spans to a model with explicit dependencies; durations rounded UP to whole milliseconds")
    convert.add_argument("workflow", help="local OTLP trace request JSON")
    convert.add_argument("--manifest", required=True, help="attested finish-to-start graph; each positive duration is rounded up (1 ns becomes 1 ms), not measured equivalence")
    scenarios = sub.add_parser("scenarios", help="compare explicit workflow candidates under modeled budgets")
    scenarios.add_argument("workflow", help="baseline workflow")
    scenarios.add_argument("manifest", help="scenario manifest with full candidate workflows")
    scenarios.add_argument("--policy", required=True, help="budget policy JSON")
    args = p.parse_args(argv)
    try:
        raw = load(args.workflow)
        if args.command == "analyze":
            result = analyze(raw)
        elif args.command == "compare":
            result = compare(raw, load(args.overrides))
        elif args.command == "rank":
            result = rank_speedups(raw, args.factor)
        elif args.command == "otel-summary":
            result = summarize(raw)
        elif args.command == "otel-workflow":
            result = explicit_workflow(raw, load(args.manifest))
        elif args.command == "scenarios":
            result = optimize_scenarios(raw, load(args.manifest), load(args.policy))
        elif args.command == "check":
            result = check_regression(raw, load(args.candidate), load(args.policy))
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0 if result["status"] == "PASS" else 1
        else:
            html = render_report(raw, load(args.candidate) if args.candidate else None,
                                 load(args.policy) if args.policy else None)
            with Path(args.output).open("x", encoding="utf-8") as f:
                f.write(html)
            return 0
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, RecursionError) as exc:
        print(f"workflow-doctor: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
