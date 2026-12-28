"""Execute the actual composite run step with runner-shaped env and fixtures."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
METADATA = yaml.safe_load((ROOT / "action.yml").read_text())
STEP = METADATA["runs"]["steps"][0]


class GateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        # Include spaces in workspace; user inputs remain deliberately constrained.
        self.workspace = self.root / "work space"
        self.trusted = self.workspace / "trusted"
        self.candidate = self.workspace / "candidate"
        self.trusted.mkdir(parents=True)
        self.candidate.mkdir()
        self.base = self.trusted / "workflow.json"
        self.proposed = self.candidate / "workflow.json"
        self.policy = self.trusted / "policy.json"
        shutil.copy(ROOT / "examples/regression-baseline.json", self.base)
        shutil.copy(self.base, self.proposed)
        shutil.copy(ROOT / "examples/regression-policy.json", self.policy)
        self.output = self.root / "out"
        self.summary = self.root / "summary"
        self.env = dict(os.environ, GITHUB_WORKSPACE=str(self.workspace),
                        GITHUB_OUTPUT=str(self.output), GITHUB_STEP_SUMMARY=str(self.summary),
                        AWD_ACTION_PATH=str(ROOT), AWD_BASELINE="trusted/workflow.json",
                        AWD_CANDIDATE="candidate/workflow.json", AWD_POLICY="trusted/policy.json")

    def check(self, code, status):
        proc = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", STEP["run"]],
                              env=self.env, cwd=self.workspace, text=True, capture_output=True,
                              timeout=10)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        self.assertEqual(self.output.read_text(), f"status={status}\n")
        self.assertIn(f"Agent Workflow Doctor: {status}", self.summary.read_text())
        self.assertEqual(proc.stderr, "")
        return proc.stdout

    def change(self, fn):
        raw = json.loads(self.proposed.read_text())
        fn(raw)
        self.proposed.write_text(json.dumps(raw))

    def test_pass(self):
        self.check(0, "PASS")

    def test_budget_fail(self):
        shutil.copy(ROOT / "examples/regression-candidate.json", self.proposed)
        self.check(1, "FAIL")

    def test_missing_cost_blocks(self):
        self.change(lambda raw: raw["tasks"][0].pop("cost_microusd"))
        self.check(1, "BLOCKED")

    def test_topology_blocks(self):
        self.change(lambda raw: raw["tasks"].append({"id": "extra", "duration_ms": 0,
                                                   "cost_microusd": 0}))
        self.check(1, "BLOCKED")

    def test_invalid_policy(self):
        self.policy.write_text("{}")
        self.check(2, "INVALID")

    def test_invalid_json_duplicate(self):
        self.proposed.write_text('{"tasks": [], "tasks": []}')
        self.check(2, "INVALID")

    def test_error_log_injection_redacted(self):
        self.proposed.write_text('{"x\\n::error::injected": 1, "x\\n::error::injected": 2}')
        output = self.check(2, "INVALID")
        self.assertNotIn("injected", output)
        self.assertNotIn("injected", self.summary.read_text())

    def test_missing_candidate(self):
        self.proposed.unlink()
        self.check(2, "INVALID")

    def test_oversize(self):
        self.proposed.write_bytes(b" " * (1024 * 1024 + 1))
        self.check(2, "INVALID")

    def test_candidate_cannot_be_base(self):
        self.env["AWD_BASELINE"] = "candidate/workflow.json"
        self.check(2, "INVALID")

    def test_candidate_policy_ignored(self):
        shutil.copy(ROOT / "examples/regression-candidate.json", self.proposed)
        (self.candidate / "policy.json").write_text('{"max_makespan_ms": 1000000}')
        self.check(1, "FAIL")

    def test_candidate_cannot_be_policy(self):
        self.env["AWD_POLICY"] = "candidate/policy.json"
        self.check(2, "INVALID")

    def test_symlink_file(self):
        self.proposed.unlink()
        self.proposed.symlink_to(self.base)
        self.check(2, "INVALID")

    def test_symlink_directory(self):
        target = self.candidate / "nested"
        target.symlink_to(self.trusted)
        self.env["AWD_CANDIDATE"] = "candidate/nested/workflow.json"
        self.check(2, "INVALID")

    def test_hardlink(self):
        self.proposed.unlink()
        self.proposed.hardlink_to(self.base)
        self.check(2, "INVALID")

    def test_fifo(self):
        self.proposed.unlink()
        os.mkfifo(self.proposed)
        self.check(2, "INVALID")

    def test_path_traversal(self):
        self.env["AWD_CANDIDATE"] = "candidate/../trusted/workflow.json"
        self.check(2, "INVALID")

    def test_shell_injection_input(self):
        marker = self.workspace / "owned"
        self.env["AWD_CANDIDATE"] = "candidate/$(touch owned).json"
        self.check(2, "INVALID")
        self.assertFalse(marker.exists())

    def test_absolute_input(self):
        self.env["AWD_CANDIDATE"] = str(self.proposed)
        self.check(2, "INVALID")

    def test_pythonpath_ignored(self):
        (self.candidate / "agent_workflow_doctor.py").write_text("raise RuntimeError('untrusted')")
        self.env["PYTHONPATH"] = str(self.candidate)
        self.check(0, "PASS")

    def test_metadata_no_interpolation(self):
        self.assertEqual(STEP["shell"], "bash")
        self.assertNotIn("${{", STEP["run"])
        self.assertIn('"$AWD_ACTION_PATH/scripts/run_action.py"', STEP["run"])
        self.assertEqual(set(STEP["env"]), {"AWD_ACTION_PATH", "AWD_BASELINE",
                                            "AWD_CANDIDATE", "AWD_POLICY"})

    def test_workflow_security_shape(self):
        example = yaml.load((ROOT / "examples/pr-workflow.yml").read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(set(example["on"]), {"pull_request"})
        self.assertEqual(example["permissions"], {"contents": "read"})
        steps = example["jobs"]["budget"]["steps"]
        for step in steps[:2]:
            self.assertRegex(step["uses"], r"actions/checkout@[a-f0-9]{40}$")
            self.assertEqual(step["with"]["persist-credentials"], "false")
        self.assertEqual(steps[0]["with"]["path"], "trusted")
        self.assertEqual(steps[1]["with"]["path"], "candidate")
        self.assertEqual(steps[0]["with"]["ref"], "${{ github.event.pull_request.base.sha }}")
        self.assertEqual(steps[1]["with"]["ref"], "${{ github.event.pull_request.head.sha }}")
        self.assertTrue(steps[2]["with"]["baseline"].startswith("trusted/"))
        self.assertTrue(steps[2]["with"]["policy"].startswith("trusted/"))
        self.assertTrue(steps[2]["with"]["candidate"].startswith("candidate/"))


if __name__ == "__main__":
    unittest.main()
