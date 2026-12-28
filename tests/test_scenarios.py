import copy
import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from agent_workflow_doctor import optimize_scenarios
from agent_workflow_doctor.core import WorkflowError

def workflow(a=10, b=20, ac=10, bc=20, dep=True):
    x = {"id":"a","duration_ms":a,"depends_on":[]}
    y = {"id":"b","duration_ms":b,"depends_on":["a"] if dep else []}
    if ac is not None:
        x["cost_microusd"] = ac
    if bc is not None:
        y["cost_microusd"] = bc
    return {"tasks":[x,y]}

def manifest(**candidates):
    return {"scenarios":[{"id":k,"workflow":v} for k,v in candidates.items()]}

def indexed(result):
    return {x["id"]:x for x in result["inputs"]}


class ScenariosTests(unittest.TestCase):
    def test_tradeoffs_ties_and_dominance(self):
        m = manifest(fast=workflow(5,5,20,20), cheap=workflow(30,30,1,1),
                     tie=workflow(8,2,15,25), worse=workflow(30,30,30,30),
                     equal=workflow())
        r = optimize_scenarios(workflow(),m,{"max_makespan_ms":100})
        self.assertEqual(r["pareto_ids"],["baseline","cheap","equal","fast","tie"])
        self.assertEqual(indexed(r)["worse"]["dominated_by"],["baseline","cheap","equal","fast","tie"])
        self.assertEqual(indexed(r)["fast"]["dominated_by"],[])

    def test_baseline_can_dominate(self):
        r = optimize_scenarios(workflow(),manifest(slower=workflow(20,20)),
                               {"max_makespan_ms":100})
        self.assertEqual(r["pareto_ids"], ["baseline"])

    def test_unknown_cost_incomparable(self):
        r = optimize_scenarios(workflow(),manifest(unknown=workflow(0,0,None,0), complete=workflow(0,0,0,0)),
                               {"max_makespan_ms":100})
        self.assertEqual(r["pareto_ids"],["complete"])
        self.assertEqual(r["incomparable_ids"],["unknown"])
        self.assertIsNone(indexed(r)["unknown"]["total_cost_microusd"])

    def test_unknown_cost_budget_blocks(self):
        r = optimize_scenarios(workflow(),manifest(unknown=workflow(0,0,None,5)),
                               {"max_total_cost_microusd":100})
        self.assertEqual(r["blocked_ids"],["unknown"])
        self.assertEqual(indexed(r)["unknown"]["constraint_status"],"BLOCKED")

    def test_unknown_baseline_absolute_vs_relative(self):
        b = workflow(ac=None)
        m = manifest(known=workflow(5,10))
        absolute = optimize_scenarios(b,m,{"max_total_cost_microusd":100})
        relative = optimize_scenarios(b,m,{"max_cost_increase_bps":10})
        self.assertEqual(absolute["pareto_ids"],["known"])
        self.assertEqual(absolute["blocked_ids"],["baseline"])
        self.assertEqual(relative["blocked_ids"],["baseline","known"])
        self.assertEqual(relative["pareto_ids"],[])

    def test_no_feasible_option(self):
        r = optimize_scenarios(workflow(),manifest(candidate=workflow(0,1,0,1)),
                               {"max_makespan_ms":0})
        self.assertEqual(r["pareto_ids"],[])
        self.assertEqual(indexed(r)["candidate"]["status"],"INFEASIBLE")
        self.assertEqual(indexed(r)["baseline"]["status"],"INFEASIBLE")

    def test_topology_permission(self):
        m = manifest(parallel=workflow(dep=False))
        denied = optimize_scenarios(workflow(),m,{"max_makespan_ms":100})
        allowed = optimize_scenarios(workflow(),m,{"max_makespan_ms":100,"allow_topology_change":True})
        self.assertEqual(indexed(denied)["parallel"]["status"],"BLOCKED")
        self.assertEqual(indexed(denied)["parallel"]["topology"]["dependency_changes"],["b"])
        self.assertEqual(allowed["pareto_ids"],["parallel"])
        self.assertIn("does not establish equivalent",allowed["scope"])

    def test_blockers_and_failures_visible(self):
        r = optimize_scenarios(workflow(),manifest(unapproved=workflow(100,100,dep=False)),
                               {"max_makespan_ms":30})
        row = indexed(r)["unapproved"]
        self.assertEqual(row["status"],"BLOCKED")
        self.assertEqual(row["constraint_status"],"FAIL")
        self.assertEqual({x["status"] for x in row["checks"]},{"BLOCKED","FAIL"})

    def test_exact_relative_boundary(self):
        b = workflow(0,0,10**12,10**12)
        # 1 bp below/at/above exact boundary on integer cost; choose baseline
        # small enough that each task stays inside core ceiling.
        b = workflow(0,0,499999999999,500000000001)
        m = manifest(at=workflow(0,0,500000000000,500100000000),
                     above=workflow(0,0,500000000000,500100000001))
        r = optimize_scenarios(b,m,{"max_cost_increase_bps":1})
        self.assertEqual(indexed(r)["at"]["constraint_status"],"PASS")
        self.assertEqual(indexed(r)["above"]["status"],"INFEASIBLE")

    def test_zero_baseline_cost_relative(self):
        r = optimize_scenarios(workflow(ac=0,bc=0),manifest(positive=workflow(ac=0,bc=1)),
                               {"max_cost_increase_bps":10000})
        self.assertEqual(indexed(r)["positive"]["status"],"INFEASIBLE")

    def test_invalid_graph_rejected(self):
        for bad in ({"tasks":[{"id":"a","duration_ms":1,"depends_on":["a"]}]},
                    {"tasks":[{"id":"a","duration_ms":1,"depends_on":["missing"]}]},
                    workflow(a=True)):
            with self.subTest(bad=bad), self.assertRaises(WorkflowError):
                optimize_scenarios(workflow(),manifest(bad=bad),{"max_makespan_ms":100})

    def test_invalid_schema_and_bounds(self):
        options = [
            {"scenarios":[]}, {"scenarios":[],"extra":1}, {"scenarios":[{"id":"baseline","workflow":workflow()}]},
            {"scenarios":[{"id":"a","workflow":workflow()},{"id":"a","workflow":workflow()}]},
            {"scenarios":[{"id":"x/../","workflow":workflow()}]},
            {"scenarios":[{"id":"x","overrides":{}}]},
            {"scenarios":[{"id":str(i),"workflow":workflow()} for i in range(65)]},
        ]
        for invalid in options:
            with self.subTest(invalid=invalid), self.assertRaises(WorkflowError):
                optimize_scenarios(workflow(),invalid,{"max_makespan_ms":100})
        with self.assertRaises(WorkflowError):
            optimize_scenarios(workflow(),manifest(valid=workflow()),{"allow_topology_change":"yes"})

    def test_determinism_and_immutable_input(self):
        b=workflow()
        m=manifest(a=workflow(1,20),b=workflow(3,40),c=workflow(9,30))
        before = copy.deepcopy((b,m))
        expected = optimize_scenarios(b,m,{"max_makespan_ms":100})
        self.assertEqual((b,m),before)
        for permutation in itertools.permutations(m["scenarios"]):
            self.assertEqual(optimize_scenarios(b,{"scenarios":list(permutation)},{"max_makespan_ms":100}),expected)

    def test_max_scenarios(self):
        r=optimize_scenarios(workflow(),manifest(**{str(i):workflow() for i in range(64)}),{"max_makespan_ms":100})
        self.assertEqual(len(r["pareto_ids"]),65)

    def test_cli_valid_infeasible_and_invalid_inputs(self):
        with tempfile.TemporaryDirectory() as p:
            paths=[Path(p)/name for name in ("b.json","m.json","p.json")]
            for path,obj in zip(paths,(workflow(),manifest(nope=workflow(0,1)),{"max_makespan_ms":0})):
                path.write_text(json.dumps(obj))
            cmd=[sys.executable,"-m","agent_workflow_doctor.cli","scenarios",str(paths[0]),str(paths[1]),"--policy",str(paths[2])]
            p1=subprocess.run(cmd,capture_output=True,text=True,check=False)
            self.assertEqual(p1.returncode,0,p1.stderr)
            self.assertEqual(json.loads(p1.stdout)["pareto_ids"],[])
            paths[1].write_text('{"scenarios":[],"scenarios":[]}')
            p2=subprocess.run(cmd,capture_output=True,text=True,check=False)
            self.assertEqual(p2.returncode,2)
            self.assertEqual(p2.stdout,"")
