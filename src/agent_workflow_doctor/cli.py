"""No network calls, shell execution, or dependency on an AI provider."""
import argparse
import json
from pathlib import Path
import sys
from .core import analyze, compare, rank_speedups, WorkflowError
from . import __version__

MAX_BYTES = 1024 * 1024

def _pairs(items):
    out = {}
    for k, v in items:
        if k in out:
            raise WorkflowError(f"duplicate JSON key: {k}")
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
    args = p.parse_args(argv)
    try:
        raw = load(args.workflow)
        if args.command == "analyze":
            result = analyze(raw)
        elif args.command == "compare":
            result = compare(raw, load(args.overrides))
        else:
            result = rank_speedups(raw, args.factor)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, RecursionError) as exc:
        print(f"workflow-doctor: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
