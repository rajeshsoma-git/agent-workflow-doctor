import copy
import json
import subprocess
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
import io

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import benchmark_lab as lab

class LabTests(unittest.TestCase):
    def test_fixed_expected_cases(self):
        data=json.loads(lab.FIXTURES.read_text())
        self.assertEqual(len(data["cases"]),11)
        for case in data["cases"]:
            with self.subTest(case=case["id"]):
                self.assertTrue(lab.fixed_case(case)["match"])

    def test_oracle_independent_of_solver(self):
        sample={"tasks":[{"id":"a","duration_ms":1},
                         {"id":"b","duration_ms":2,"depends_on":["a"]},
                         {"id":"c","duration_ms":4}]}
        with patch.object(lab,"analyze",side_effect=AssertionError("not allowed")):
            result=lab.oracle(sample)
        self.assertEqual(result["makespan_ms"],4)
        self.assertEqual(result["critical_tasks"],["c"])
        self.assertEqual(result["slack_ms"],{"a":1,"b":1,"c":0})
        self.assertIsNone(result["total_cost_microusd"])

    def test_mutated_expectation_detected(self):
        case=json.loads(lab.FIXTURES.read_text())["cases"][0]
        case["expected"]["makespan_ms"]=1
        self.assertFalse(lab.fixed_case(case)["match"])

    def test_mutated_solver_detected(self):
        case=json.loads(lab.FIXTURES.read_text())["cases"][0]
        altered=copy.deepcopy(lab.analyze(case["workflow"]))
        altered["tasks"][0]["slack_ms"]+=1
        with patch.object(lab,"analyze",return_value=altered):
            self.assertFalse(lab.fixed_case(case)["match"])

    def test_corrupted_path_and_schedule_detected(self):
        case=json.loads(lab.FIXTURES.read_text())["cases"][0]
        for field in ("representative_critical_path","earliest_start_ms","earliest_finish_ms"):
            altered=copy.deepcopy(lab.analyze(case["workflow"]))
            if field=="representative_critical_path":
                altered[field]=["prepare","pricing","finalize"]  # legal but not longest
            else:
                altered["tasks"][0][field]+=1
            with self.subTest(field=field),patch.object(lab,"analyze",return_value=altered):
                self.assertFalse(lab.fixed_case(case)["match"])

    def test_extras_mutations_detected(self):
        import random
        workflow={"tasks":[{"id":"a","duration_ms":5,"cost_microusd":3}]}
        reference=lab.oracle(workflow)
        for name,field in (("compare","time_saved_ms"),("rank_speedups",None),("check_regression","status")):
            original=getattr(lab,name)
            def mutate(*args, **kwargs):
                out=original(*args,**kwargs)
                if field=="time_saved_ms": out[field]+=1
                elif field=="status": out[field]="IMPOSSIBLE"
                else: out[0]["time_saved_ms"]+=1
                return out
            key={"compare":"compare","rank_speedups":"rank","check_regression":"regression"}[name]
            with self.subTest(name=name),patch.object(lab,name,side_effect=mutate):
                self.assertFalse(lab.generated_extras(workflow,reference,random.Random(2))[key]["match"])

    def test_duplicate_task_rows_detected(self):
        import random
        case=json.loads(lab.FIXTURES.read_text())["cases"][0]
        altered=copy.deepcopy(lab.analyze(case["workflow"]))
        altered["tasks"].append(copy.deepcopy(altered["tasks"][0]))
        with patch.object(lab,"analyze",return_value=altered):
            result=lab.fixed_case(case)
            self.assertFalse(result["match"])
            self.assertFalse(result["mismatch_details"]["valid_task_rows"])
        original=lab.compare
        def duplicate(*args,**kwargs):
            out=original(*args,**kwargs)
            out["scenario"]["tasks"].append(copy.deepcopy(out["scenario"]["tasks"][0]))
            return out
        with patch.object(lab,"compare",side_effect=duplicate):
            result=lab.generated_extras(case["workflow"],lab.oracle(case["workflow"]),random.Random(2))["compare"]
            self.assertFalse(result["match"])
            self.assertFalse(result["mismatch_details"]["scenario"]["valid_task_rows"])

    def test_duplicate_regression_rows_detected(self):
        import random
        cases=json.loads(lab.FIXTURES.read_text())["cases"]
        case=next(c for c in cases if c["kind"]=="regression")
        original=lab.check_regression
        def duplicate(*args,**kwargs):
            out=original(*args,**kwargs)
            out["checks"].append(copy.deepcopy(out["checks"][0]))
            return out
        with patch.object(lab,"check_regression",side_effect=duplicate):
            fixed=lab.fixed_case(case)
            self.assertFalse(fixed["match"])
            self.assertGreater(len(fixed["mismatch_details"]["actual_check_rows"]),len(case["expected"]["checks"]))
            workflow=case["baseline"]
            result=lab.generated_extras(workflow,lab.oracle(workflow),random.Random(2))["regression"]
            self.assertFalse(result["match"])
            self.assertGreater(len(result["mismatch_details"]["actual_check_rows"]),len(result["expected_checks"]))

    def test_limits_and_rejection_reasons(self):
        # Closed-form chain at maximum node count and per-task bound;
        # no exponential path enumeration performed on this large case.
        tasks=[{"id":f"n{i}","duration_ms":10**12,"cost_microusd":10**12,
                "depends_on":[f"n{i-1}"] if i else []} for i in range(500)]
        result=lab.analyze({"tasks":tasks})
        self.assertEqual(result["makespan_ms"],500*10**12)
        self.assertEqual(result["total_cost_microusd"],500*10**12)
        self.assertEqual(result["representative_critical_path"],[t["id"] for t in tasks])
        self.assertEqual(len(result["critical_tasks"]),500)
        for i,t in enumerate(result["tasks"]):
            self.assertEqual((t["earliest_start_ms"],t["earliest_finish_ms"],t["slack_ms"]),
                             (i*10**12,(i+1)*10**12,0))
        malformed=[({"tasks":[]}, "expected 1"),
                   ({"tasks":tasks+[{"id":"extra","duration_ms":0}]}, "expected 1"),
                   ({"tasks":[{"id":"a","duration_ms":10**12+1}]},"expected integer"),
                   ({"tasks":[{"id":"a","duration_ms":True}]},"expected integer"),
                   ({"tasks":[{"id":"a","duration_ms":0},{"id":"a","duration_ms":0}]},"duplicate task"),
                   ({"tasks":[{"id":"a","duration_ms":0,"depends_on":["a","a"]}]},"duplicate dependencies")]
        for wf,reason in malformed:
            with self.subTest(reason=reason),self.assertRaisesRegex(lab.WorkflowError,reason):
                lab.analyze(wf)
        for policy,reason in [({"max_makespan_increase_bps":1000001},"expected integer"),
                              ({"max_makespan_ms":500*10**12+1},"expected integer"),
                              ({},"at least one budget")]:
            with self.assertRaisesRegex(lab.WorkflowError,reason):
                lab.check_regression({"tasks":tasks},{"tasks":tasks},policy)

    def test_reproducible_and_distinct_seeds(self):
        a,b=lab.run(123,30),lab.run(123,30)
        self.assertEqual(a,b)
        self.assertNotEqual(a["generated"],lab.run(124,30)["generated"])
        self.assertEqual(a["summary"]["mismatches"],0)

    def test_closed_form_zero_and_ties(self):
        result=lab.oracle({"tasks":[{"id":"a","duration_ms":0,"cost_microusd":0},
                                    {"id":"b","duration_ms":0,"cost_microusd":0}]})
        self.assertEqual(result["makespan_ms"],0)
        self.assertEqual(result["critical_tasks"],["a","b"])
        self.assertEqual(result["total_cost_microusd"],0)

    def test_cli_default_and_timing(self):
        cmd=[sys.executable,"-I","-B",str(ROOT/"benchmark_lab.py"),"--count","10"]
        result=subprocess.run(cmd,capture_output=True,text=True,check=True)
        report=json.loads(result.stdout)
        self.assertEqual(report["summary"],{"checks":21,"matches":21,"mismatches":0})
        self.assertIsNone(report["measured"]["harness_wall_time_ns"])
        timed=subprocess.run(cmd+["--timing"],capture_output=True,text=True,check=True)
        self.assertIsInstance(json.loads(timed.stdout)["measured"]["harness_wall_time_ns"],int)
        bad=subprocess.run(cmd+["--count","1001"],capture_output=True,text=True)
        self.assertEqual(bad.returncode,2)

    def test_cli_mismatch_exit(self):
        with patch.object(sys,"argv",["benchmark_lab.py","--count","0"]), \
             patch.object(lab,"run",return_value={"summary":{"mismatches":1}}), \
             patch("sys.stdout",new_callable=io.StringIO):
            self.assertEqual(lab.main(),1)

if __name__=="__main__":
    unittest.main()
