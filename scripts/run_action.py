"""Offline Linux GitHub Action adapter; inputs are untrusted data, not commands."""
import os
from pathlib import Path
import re
import stat
import sys

# Import only the implementation bundled with the reviewed action SHA.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agent_workflow_doctor.cli import load
from agent_workflow_doctor.regression import check_regression

PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
STATUS = {"PASS", "FAIL", "BLOCKED", "INVALID"}


def data_path(root, name, prefix):
    parts = name.split("/")
    if len(parts) < 2 or len(parts) > 20 or parts[0] != prefix:
        raise ValueError("wrong source tree")
    if not all(PART.fullmatch(p) for p in parts) or not parts[-1].endswith(".json"):
        raise ValueError("unsafe path")
    path = root
    for index, part in enumerate(parts):
        path /= part
        info = path.lstat()  # rejects symlinks, including directory components
        final = index == len(parts) - 1
        if final and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            raise ValueError("regular non-hardlinked file required")
        if not final and not stat.S_ISDIR(info.st_mode):
            raise ValueError("directory required")
    return path


def result(status, report=None):
    assert status in STATUS
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
        file.write(f"status={status}\n")
    # No paths, task IDs, candidate strings, or exception details emitted.
    print(f"Agent Workflow Doctor: {status}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write(f"## Agent Workflow Doctor: {status}\n\n")
            file.write("Modeled duration and declared cost only; not measured runtime, quality or evidence authenticity.\n")
            if report is not None:
                file.write("\n| Check | Status | Baseline | Candidate | Limit |\n|---|---|---:|---:|---:|\n")
                for check in report["checks"]:
                    file.write(f"| {check['name']} | {check['status']} | {check.get('baseline', '—')} | "
                               f"{check.get('candidate', '—')} | {check.get('limit', '—')} |\n")
    return {"PASS": 0, "FAIL": 1, "BLOCKED": 1, "INVALID": 2}[status]


def main():
    try:
        if sys.version_info < (3, 10):
            raise ValueError("Python 3.10 required")
        root = Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True)
        baseline = data_path(root, os.environ["AWD_BASELINE"], "trusted")
        candidate = data_path(root, os.environ["AWD_CANDIDATE"], "candidate")
        policy = data_path(root, os.environ["AWD_POLICY"], "trusted")
        if len({baseline, candidate, policy}) != 3:
            raise ValueError("three distinct inputs required")
        report = check_regression(load(baseline), load(candidate), load(policy))
        if report["status"] not in STATUS - {"INVALID"}:
            raise ValueError("invalid model status")
    except (ValueError, OSError, KeyError, RecursionError, TypeError, OverflowError):
        # Invalid or blocked evidence must not become green. Don't print raw input.
        return result("INVALID")
    return result(report["status"], report)


if __name__ == "__main__":
    raise SystemExit(main())
