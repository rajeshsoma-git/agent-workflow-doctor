"""Correlated synthetic red-team oracle: closed-form two-node graphs only."""
import copy
from fractions import Fraction
import random
import unittest

from agent_workflow_doctor import optimize_scenarios

def model(rng):
    a, b = rng.randrange(12), rng.randrange(12)
    ca, cb = rng.choice([None, 0, 1, 8, 15]), rng.choice([None, 0, 2, 9, 17])
    chained = bool(rng.randrange(2))
    tasks = [{"id": "a", "duration_ms": a, "depends_on": []},
             {"id": "b", "duration_ms": b, "depends_on": ["a"] if chained else []}]
    for task, cost in zip(tasks, (ca, cb)):
        if cost is not None:
            task["cost_microusd"] = cost
    rng.shuffle(tasks)
    return {"tasks": tasks}, (a+b if chained else max(a,b), None if None in (ca,cb) else ca+cb, chained)

def constraints(base, obj, policy):
    outcomes = {"topology": "PASS" if obj[2] == base[2] or policy.get("allow_topology_change") else "BLOCKED"}
    for key, idx, relative in (
        ("max_makespan_ms",0,False), ("max_makespan_increase_bps",0,True),
        ("max_total_cost_microusd",1,False), ("max_cost_increase_bps",1,True)):
        if key not in policy:
            continue
        x, y = base[idx], obj[idx]
        if y is None or (relative and x is None):
            outcomes[key] = "BLOCKED"
        else:
            limit = Fraction(x)*(1+Fraction(policy[key],10000)) if relative else policy[key]
            outcomes[key] = "PASS" if y <= limit else "FAIL"
    return outcomes

class ScenarioOracleTests(unittest.TestCase):
    def test_256_seeded_bundles(self):
        rng = random.Random(20261228)
        for i in range(256):
            baseline,b = model(rng)
            workflows,metrics = {},{"baseline":b}
            for j in range(7):
                name=f"s{j}"
                workflows[name],metrics[name]=model(rng)
            p={"allow_topology_change":bool(rng.randrange(2))}
            all_budget = {"max_makespan_ms":rng.randrange(30), "max_makespan_increase_bps":rng.randrange(10001),
                          "max_total_cost_microusd":rng.randrange(40),"max_cost_increase_bps":rng.randrange(10001)}
            p.update({k:v for k,v in all_budget.items() if rng.randrange(2)})
            if len(p)==1:
                p["max_makespan_ms"]=all_budget["max_makespan_ms"]
            m={"scenarios":[{"id":name, "workflow":w} for name,w in workflows.items()]}
            before=copy.deepcopy((baseline,m,p))
            with self.subTest(bundle=i):
                out=optimize_scenarios(baseline,m,p)
                self.assertEqual(before,(baseline,m,p))
                states={}; eligible={}; check_map={}
                for n,v in metrics.items():
                    checks=constraints(b,v,p); check_map[n]=checks
                    if "BLOCKED" in checks.values(): states[n]="BLOCKED"
                    elif "FAIL" in checks.values(): states[n]="INFEASIBLE"
                    elif v[1] is None: states[n]="INCOMPARABLE"
                    else: eligible[n]=v[:2]
                expected_dominators={}
                for n,(d,c) in eligible.items():
                    dom=sorted(k for k,(e,f) in eligible.items() if e<=d and f<=c and (e,f)!=(d,c))
                    expected_dominators[n]=dom
                    states[n]="DOMINATED" if dom else "PARETO"
                self.assertEqual(len(out["inputs"]),8)
                self.assertEqual([r["id"] for r in out["inputs"]],sorted(metrics))
                for row in out["inputs"]:
                    n=row["id"]; d,c,_=metrics[n]
                    self.assertEqual(row["status"],states[n])
                    self.assertEqual((row["makespan_ms"],row["total_cost_microusd"]),(d,c))
                    self.assertEqual(row["dominated_by"],expected_dominators.get(n,[]))
                    self.assertEqual({ch["name"]:ch["status"] for ch in row["checks"]},check_map[n])
                    self.assertEqual(row["delta_from_baseline"],{
                        "makespan_ms":d-b[0],"total_cost_microusd":None if c is None or b[1] is None else c-b[1]})
                    self.assertEqual(len(row["checks"]),len(check_map[n]))
                    for check in row["checks"]:
                        name=check["name"]
                        if name in all_budget:
                            idx=0 if "makespan" in name else 1
                            self.assertEqual((check["limit"],check["baseline"],check["candidate"]),(p[name],b[idx],metrics[n][idx]))
                for key,state in (("pareto_ids","PARETO"),("incomparable_ids","INCOMPARABLE"),
                                  ("blocked_ids","BLOCKED"),("infeasible_ids","INFEASIBLE")):
                    self.assertEqual(out[key],sorted(k for k,v in states.items() if v==state))
                self.assertEqual(optimize_scenarios(baseline,{"scenarios":list(reversed(m["scenarios"]))},p),out)
