import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from agent_workflow_doctor import check_regression, render_report, WorkflowError

def graph(duration=100, cost=100):
    return {"tasks":[{"id":"a","duration_ms":duration,"cost_microusd":cost}]}

class RegressionTests(unittest.TestCase):
    def test_exact_latency_boundary(self):
        p={"max_makespan_increase_bps":1000}
        self.assertEqual(check_regression(graph(),graph(110),p)["status"],"PASS")
        self.assertEqual(check_regression(graph(),graph(111),p)["status"],"FAIL")
    def test_absolute_boundaries(self):
        p={"max_makespan_ms":100,"max_total_cost_microusd":100}
        self.assertEqual(check_regression(graph(),graph(),p)["status"],"PASS")
        self.assertEqual(check_regression(graph(),graph(100,101),p)["status"],"FAIL")
    def test_relative_cost(self):
        p={"max_cost_increase_bps":1250}
        self.assertEqual(check_regression(graph(cost=80),graph(cost=90),p)["status"],"PASS")
        self.assertEqual(check_regression(graph(cost=80),graph(cost=91),p)["status"],"FAIL")
    def test_unknown_relative_cost(self):
        p={"max_cost_increase_bps":0}
        for b,a in [(None,0),(10,None),(None,None)]:
            self.assertEqual(check_regression(graph(cost=b),graph(cost=a),p)["status"],"BLOCKED")
    def test_unknown_absolute_cost(self):
        p={"max_total_cost_microusd":100}
        self.assertEqual(check_regression(graph(cost=None),graph(cost=100),p)["status"],"PASS")
        self.assertEqual(check_regression(graph(cost=10),graph(cost=None),p)["status"],"BLOCKED")
    def test_latency_only_unknown_cost_can_pass(self):
        r=check_regression(graph(cost=None),graph(cost=None),{"max_makespan_ms":100})
        self.assertEqual(r["status"],"PASS")
        self.assertIsNone(r["candidate"]["total_cost_microusd"])
    def test_zero_baseline(self):
        for field in ["max_makespan_increase_bps","max_cost_increase_bps"]:
            p={field:1000}
            self.assertEqual(check_regression(graph(0,0),graph(0,0),p)["status"],"PASS")
            r=check_regression(graph(0,0),graph(1,1),p)
            self.assertEqual(r["status"],"FAIL"); self.assertIsNone(r["checks"][1]["change_bps"])
    def test_topology_changes_block_by_default(self):
        a=graph(); a["tasks"].append({"id":"b","duration_ms":2,"depends_on":["a"]})
        r=check_regression(graph(),a,{"max_makespan_ms":200})
        self.assertEqual(r["status"],"BLOCKED");self.assertEqual(r["topology"]["added"],["b"])
        self.assertEqual(check_regression(graph(),a,{"max_makespan_ms":200,"allow_topology_change":True})["status"],"PASS")
    def test_dependency_change_and_removed(self):
        a={"tasks":[{"id":"a","duration_ms":3},{"id":"b","duration_ms":5,"depends_on":["a"]},{"id":"c","duration_ms":10}]}
        b={"tasks":[{"id":"a","duration_ms":3},{"id":"b","duration_ms":5}]}
        r=check_regression(a,b,{"max_makespan_ms":50})
        self.assertEqual(r["topology"]["removed"],["c"]);self.assertEqual(r["topology"]["dependency_changes"],["b"])
    def test_reordered_tasks_and_deps(self):
        a={"tasks":[{"id":"a","duration_ms":2},{"id":"b","duration_ms":3},{"id":"c","duration_ms":4,"depends_on":["a","b"]}]}
        b=copy.deepcopy(a);b["tasks"].reverse();b["tasks"][0]["depends_on"].reverse()
        self.assertEqual(check_regression(a,b,{"max_makespan_increase_bps":0})["status"],"PASS")
    def test_fail_dominates_blocked_preserves_both(self):
        r=check_regression(graph(),graph(110,None),{"max_makespan_ms":100,"max_total_cost_microusd":100})
        self.assertEqual(r["status"],"FAIL")
        self.assertEqual([x["status"] for x in r["checks"]],["PASS","FAIL","BLOCKED"])
    def test_policy_validation(self):
        for p in [None,{},{"allow_topology_change":True},{"max_makespan_ms":True},
                  {"max_makespan_ms":-1},{"max_makespan_ms":1.2},{"max_makespan_ms":None},
                  {"max_makespan_ms":1,"unknown":5},{"max_cost_increase_bps":1_000_001},
                  {"max_makespan_ms":100,"allow_topology_change":1}]:
            with self.subTest(p=p),self.assertRaises(WorkflowError):
                check_regression(graph(),graph(),p)
    def test_max_precision_boundary(self):
        b=999_999_999_999; a=b+1
        self.assertEqual(check_regression(graph(b),graph(a),{"max_makespan_increase_bps":0})["status"],"FAIL")
    def test_input_not_mutated(self):
        a,b,p=graph(),graph(120),{"max_makespan_ms":110}
        original=copy.deepcopy((a,b,p))
        check_regression(a,b,p)
        self.assertEqual((a,b,p),original)
    def test_cycles_rejected_even_if_opt_in(self):
        a={"tasks":[{"id":"a","duration_ms":3,"depends_on":["a"]}]}
        with self.assertRaises(WorkflowError): check_regression(graph(),a,{"max_makespan_ms":50,"allow_topology_change":True})
    def test_report_contains_metadata_and_no_network(self):
        html=render_report(graph(),graph(120),{"max_makespan_ms":110})
        data=json.loads(html.split('<script id="payload" type="application/json">')[1].split('</script>')[0])
        self.assertEqual(data["gate"]["status"],"FAIL")
        self.assertEqual(data["baseline"]["tasks"][0]["depends_on"],[])
        self.assertIn("connect-src 'none'",html)
        self.assertNotIn("__WORKFLOW_DATA__",html)
    def test_single_report_and_policy_requires_candidate(self):
        html=render_report(graph())
        self.assertIn('"candidate":null',html)
        with self.assertRaises(WorkflowError): render_report(graph(),policy={"max_makespan_ms":5})
    def test_report_rejects_untrusted_id(self):
        raw={"tasks":[{"id":"</script>","duration_ms":0}]}
        with self.assertRaises(WorkflowError): render_report(raw)

class CliTests(unittest.TestCase):
    def setUp(self):
        self.d=tempfile.TemporaryDirectory(); self.root=Path(self.d.name)
        self.write("base.json",graph());self.write("candidate.json",graph(120))
        self.write("policy.json",{"max_makespan_ms":110})
    def tearDown(self): self.d.cleanup()
    def write(self,name,data): (self.root/name).write_text(json.dumps(data))
    def cli(self,*args):
        return subprocess.run([sys.executable,"-m","agent_workflow_doctor.cli",*args],cwd=self.root,
                              env={**os.environ,"PYTHONPATH":os.pathsep.join(str(Path(x).resolve()) for x in sys.path if x)},
                              capture_output=True,text=True)
    def test_gate_exit_codes(self):
        args=("check","base.json","candidate.json","--policy","policy.json")
        r=self.cli(*args);self.assertEqual(r.returncode,1);self.assertEqual(json.loads(r.stdout)["status"],"FAIL")
        self.write("policy.json",{"max_makespan_ms":120})
        self.assertEqual(self.cli(*args).returncode,0)
        self.write("policy.json",{"max_makespan_ms":-1});self.assertEqual(self.cli(*args).returncode,2)
    def test_blocked_exit_and_invalid_json(self):
        self.write("candidate.json",graph(cost=None));self.write("policy.json",{"max_total_cost_microusd":120})
        args=("check","base.json","candidate.json","--policy","policy.json")
        r=self.cli(*args);self.assertEqual(r.returncode,1);self.assertEqual(json.loads(r.stdout)["status"],"BLOCKED")
        (self.root/"policy.json").write_text('{"max_makespan_ms":1,"max_makespan_ms":2}')
        self.assertEqual(self.cli(*args).returncode,2)
    def test_report_refuses_overwrite(self):
        args=("report","base.json","candidate.json","--policy","policy.json","--output","report.html")
        self.assertEqual(self.cli(*args).returncode,0)
        file=self.root/"report.html";before=file.read_bytes()
        self.assertEqual(self.cli(*args).returncode,2);self.assertEqual(file.read_bytes(),before)
    def test_report_policy_requires_candidate(self):
        r=self.cli("report","base.json","--policy","policy.json","--output","report.html")
        self.assertEqual(r.returncode,2);self.assertFalse((self.root/"report.html").exists())

if __name__=="__main__":unittest.main()
