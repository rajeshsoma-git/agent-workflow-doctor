import itertools
import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from agent_workflow_doctor import analyze, compare, rank_speedups, WorkflowError
from agent_workflow_doctor.cli import load

def task(id, duration_ms=1, depends_on=(), **kwargs):
    return dict(id=id, duration_ms=duration_ms, depends_on=list(depends_on), **kwargs)

def workflow(*tasks):
    return {"tasks": list(tasks)}

class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.quote = workflow(task("prepare", 60000), task("pricing", 120000, ["prepare"]),
            task("eligibility", 480000, ["prepare"]), task("finalize", 60000, ["pricing", "eligibility"]))
    def test_quote(self):
        a = analyze(self.quote)
        self.assertEqual(a["makespan_ms"], 600000)
        self.assertEqual(a["representative_critical_path"], ["prepare","eligibility","finalize"])
        self.assertEqual(next(t["slack_ms"] for t in a["tasks"] if t["id"]=="pricing"),360000)
    def test_pricing_no_gain(self):
        self.assertEqual(compare(self.quote, {"pricing":{"duration_ms":12000}})["time_saved_ms"], 0)
    def test_eligibility_gain(self):
        r=compare(self.quote, {"eligibility":{"duration_ms":240000}})
        self.assertEqual((r["scenario"]["makespan_ms"],r["time_saved_pct"]), (360000,40))
    def test_bottleneck_switch(self):
        r=compare(self.quote, {"eligibility":{"duration_ms":10}})
        self.assertEqual(r["scenario"]["representative_critical_path"],["prepare","pricing","finalize"])
    def test_equal_paths(self):
        w=workflow(task("a",10),task("b",10),task("c",1,["a","b"]))
        self.assertEqual(analyze(w)["critical_tasks"],["a","b","c"])
        self.assertEqual(compare(w,{"a":{"duration_ms":1}})["time_saved_ms"],0)
    def test_disconnected(self):
        self.assertEqual(analyze(workflow(task("a",4),task("b",8)))["makespan_ms"],8)
    def test_zero_duration(self):
        w=workflow(task("a",0),task("b",0,["a"]))
        self.assertEqual(analyze(w)["critical_tasks"],["a","b"])
        self.assertIsNone(compare(w,{"a":{"duration_ms":0}})["time_saved_pct"])
    def test_cost_unknown(self):
        a=analyze(workflow(task("a",1,cost_microusd=9),task("b")))
        self.assertEqual(a["known_cost_microusd"],9)
        self.assertIsNone(a["total_cost_microusd"])
    def test_cost_savings(self):
        w=workflow(task("a",1,cost_microusd=100),task("b",1,cost_microusd=50))
        self.assertEqual(compare(w,{"a":{"cost_microusd":25}})["cost_saved_microusd"],75)
    def test_rank(self):
        r=rank_speedups(self.quote,2)
        self.assertEqual(r[0]["id"],"eligibility")
        self.assertEqual(r[0]["time_saved_ms"],240000)
    def test_order_invariance(self):
        rev={"tasks":list(reversed(self.quote["tasks"]))}
        self.assertEqual(analyze(self.quote),analyze(rev))
    def test_small_random_dag_oracle(self):
        rng=random.Random(42)
        for _ in range(150):
            n=rng.randint(1,8)
            durations=[rng.randint(0,30) for _ in range(n)]
            predecessors=[[j for j in range(i) if rng.random()<.35] for i in range(n)]
            nodes=[task(str(i),durations[i],[str(j) for j in predecessors[i]]) for i in range(n)]
            # Exhaustive enumeration of every nonempty increasing dependency path.
            paths=[]
            for size in range(1,n+1):
                for seq in itertools.combinations(range(n),size):
                    if all(a in predecessors[b] for a,b in zip(seq,seq[1:])):
                        paths.append((sum(durations[k] for k in seq),seq))
            longest=max(v for v,_ in paths)
            critical={str(k) for v,seq in paths if v==longest for k in seq}
            a=analyze(workflow(*nodes))
            self.assertEqual(a["makespan_ms"],longest)
            self.assertEqual(set(a["critical_tasks"]),critical)
            self.assertEqual(sum(durations[int(k)] for k in a["representative_critical_path"]),longest)
            self.assertTrue(all(t["slack_ms"]>=0 for t in a["tasks"]))

class ValidationTests(unittest.TestCase):
    def test_bad_input(self):
        invalid=[{}, {"tasks":[]}, workflow(task("a",-1)), workflow(task("a",True)),
                 workflow(task("a",1.5)), workflow(task("a",10**13)), workflow(task("a"),task("a")),
                 workflow(task("a",1,["x"])), workflow(task("a",1,["a"])),
                 workflow(task("a",1,["b"]),task("b",1,["a"])), workflow(task("a",1,["b","b"]),task("b")),
                 workflow(task("a;echo")), workflow(task("a",1,cost_microusd=-1)),
                 workflow(task("a",1,unknown=1)), workflow(*[task(str(i)) for i in range(501)])]
        for bad in invalid:
            with self.subTest(bad=str(bad)[:100]), self.assertRaises(WorkflowError):
                analyze(bad)
    def test_bad_overrides(self):
        for bad in [{},{'x':{'duration_ms':1}},{'a':{}},{'a':{'depends_on':[]}}, {'a':{'duration_ms':None}}]:
            with self.subTest(bad=bad), self.assertRaises(WorkflowError):
                compare(workflow(task("a")),bad)
    def test_bad_factor(self):
        for factor in (0,1,1001,True,2.5):
            with self.assertRaises(WorkflowError): rank_speedups(workflow(task("a")),factor)
    def test_duplicate_json_and_bad_constants(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.json"
            for s in ('{"tasks":[],"tasks":[]}', '{"tasks":NaN}', '{"tasks":Infinity}'):
                p.write_text(s)
                with self.assertRaises(WorkflowError): load(p)
    def test_input_size(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.json"
            p.write_bytes(b" "*(1024*1024+1))
            with self.assertRaises(WorkflowError): load(p)
    def test_cli_success_and_error(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.json"
            p.write_text(json.dumps(workflow(task("a",123))))
            cmd=[sys.executable,"-m","agent_workflow_doctor.cli","analyze",str(p)]
            r=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(json.loads(r.stdout)["makespan_ms"],123)
            p.write_text("{}")
            r=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(r.returncode,2)
            self.assertNotIn("Traceback",r.stderr)

if __name__ == "__main__":
    unittest.main()
