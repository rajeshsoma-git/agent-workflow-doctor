"""Private deterministic workflow model benchmark, not a live performance test."""
import argparse
import copy
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parent
# Read the reviewed candidate source at repository root, not an installed or cwd-shadowed module.
sys.path.insert(0, str(ROOT.parent/"src"))
from agent_workflow_doctor.core import analyze, compare, rank_speedups, WorkflowError
from agent_workflow_doctor.regression import check_regression

FIXTURES = ROOT/"fixtures/cases.json"
FIELDS = ("makespan_ms","known_cost_microusd","total_cost_microusd",
          "unknown_cost_tasks","critical_tasks")
SEED = 20261228
MAX_GENERATED = 1000

def oracle(workflow):
    """Enumerate all directed paths in small acyclic fixtures, not schedules.

    No target analyzer imports are used by the oracle. Deliberately different
    method: exhaustive forward path weights, slack derived by path
    membership. Only intended for small valid graphs; max eight nodes.
    """
    nodes={x["id"]:x for x in workflow["tasks"]}
    if not 1 <= len(nodes) <= 8:
        raise ValueError("oracle limited to 1–8 tasks")
    children={n:[] for n in nodes}
    for n,t in nodes.items():
        for p in t.get("depends_on",[]):
            children[p].append(n)
    paths=[]
    def walk(path, weight):
        paths.append((tuple(path),weight))
        for child in children[path[-1]]:
            if child in path:
                raise ValueError("oracle cycle")
            walk(path+[child],weight+nodes[child]["duration_ms"])
    for n,t in nodes.items():
        walk([n],t["duration_ms"])
    horizon=max(w for _,w in paths)
    longest_through={n:max(w for path,w in paths if n in path) for n in nodes}
    slack={n:horizon-longest_through[n] for n in nodes}
    finishes={n:max(w for path,w in paths if path[-1]==n) for n in nodes}
    starts={n:finishes[n]-nodes[n]["duration_ms"] for n in nodes}
    unknown=sorted(n for n,t in nodes.items() if t.get("cost_microusd") is None)
    known=sum(t["cost_microusd"] for t in nodes.values() if t.get("cost_microusd") is not None)
    return {
        "makespan_ms":horizon,
        "known_cost_microusd":known,
        "total_cost_microusd":None if unknown else known,
        "unknown_cost_tasks":unknown,
        "critical_tasks":sorted(n for n,s in slack.items() if s==0),
        "slack_ms":slack, "earliest_start_ms":starts,"earliest_finish_ms":finishes,
    }

def projection(result, slack=True):
    projected={k:result[k] for k in FIELDS}
    if slack:
        for field in ("slack_ms","earliest_start_ms","earliest_finish_ms"):
            projected[field]={t["id"]:t[field] for t in result["tasks"]}
    return projected

def valid_path(workflow, result, horizon):
    nodes={t["id"]:t for t in workflow["tasks"]}
    path=result["representative_critical_path"]
    return (isinstance(path,list) and bool(path) and
            all(isinstance(n,str) and n in nodes for n in path) and
            len(set(path))==len(path) and
            not nodes[path[0]].get("depends_on") and
            not any(path[-1] in t.get("depends_on",[]) for t in nodes.values()) and
            all(a in nodes[b].get("depends_on",[]) for a,b in zip(path,path[1:])) and
            sum(nodes[n]["duration_ms"] for n in path)==horizon)

def exact_rows(rows, key, expected_keys):
    ids=[row[key] for row in rows]
    return len(ids)==len(expected_keys) and len(set(ids))==len(ids) and set(ids)==set(expected_keys)

def model_check(workflow, result, reference):
    return (exact_rows(result["tasks"],"id",reference["slack_ms"]) and
            projection(result)==reference and valid_path(workflow,result,reference["makespan_ms"]))

def model_diagnostic(workflow, result, reference):
    return {"expected":reference,"actual":projection(result),
            "actual_task_rows":result["tasks"],
            "actual_representative_path":result["representative_critical_path"],
            "valid_task_rows":exact_rows(result["tasks"],"id",reference["slack_ms"]),
            "valid_path":valid_path(workflow,result,reference["makespan_ms"])}


def generated_extras(workflow, reference, rng):
    candidate=copy.deepcopy(workflow)
    task=rng.choice(candidate["tasks"])
    overrides={task["id"]:{"duration_ms":rng.randrange(20),
                            "cost_microusd":rng.choice([None,0,rng.randrange(120)])}}
    task.update(overrides[task["id"]])
    new=oracle(candidate)
    expected_savings=reference["makespan_ms"]-new["makespan_ms"]
    before_cost,after_cost=reference["total_cost_microusd"],new["total_cost_microusd"]
    expected_compare={"time_saved_ms":expected_savings,
        "time_saved_pct":round(100*expected_savings/reference["makespan_ms"],6) if reference["makespan_ms"] else None,
        "cost_saved_microusd":before_cost-after_cost if before_cost is not None and after_cost is not None else None}
    observed=compare(workflow,overrides)
    actual_compare={k:observed[k] for k in expected_compare}
    comparison_ok=(expected_compare==actual_compare and model_check(workflow,observed["baseline"],reference)
                   and model_check(candidate,observed["scenario"],new))
    factor=rng.randint(2,9)
    expected_rank=[]
    for t in workflow["tasks"]:
        target=-(-t["duration_ms"]//factor)
        hypothetical=copy.deepcopy(workflow)
        next(x for x in hypothetical["tasks"] if x["id"]==t["id"])["duration_ms"]=target
        end=oracle(hypothetical)["makespan_ms"]
        expected_rank.append({"id":t["id"],"target_duration_ms":target,"makespan_ms":end,
                              "time_saved_ms":reference["makespan_ms"]-end})
    expected_rank.sort(key=lambda row:(-row["time_saved_ms"],row["id"]))
    actual_rank=rank_speedups(workflow,factor)
    # Same topology; four independently chosen absolute/relative caps. Fraction provides exact ratio.
    policy={"max_makespan_ms":rng.randrange(40),"max_total_cost_microusd":rng.randrange(500),
            "max_makespan_increase_bps":rng.randrange(10001),"max_cost_increase_bps":rng.randrange(10001)}
    expected_checks={"topology":"PASS"}
    for name,metric,relative in [
        ("max_makespan_ms","makespan_ms",False),
        ("max_total_cost_microusd","total_cost_microusd",False),
        ("max_makespan_increase_bps","makespan_ms",True),
        ("max_cost_increase_bps","total_cost_microusd",True)]:
        old,after=reference[metric],new[metric]
        if after is None or (relative and old is None):
            status="BLOCKED"
        elif not relative:
            status="PASS" if after<=policy[name] else "FAIL"
        elif old==0:
            status="PASS" if after==0 else "FAIL"
        else:
            status="PASS" if Fraction(after,old)<=1+Fraction(policy[name],10000) else "FAIL"
        expected_checks[name]=status
    expected_status=next(s for s in ("FAIL","BLOCKED","PASS") if s in expected_checks.values())
    reg=check_regression(workflow,candidate,policy)
    actual_checks={c["name"]:c["status"] for c in reg["checks"]}
    regression_ok=(exact_rows(reg["checks"],"name",expected_checks) and reg["status"]==expected_status and actual_checks==expected_checks
                   and model_check(workflow,reg["baseline"],reference) and model_check(candidate,reg["candidate"],new))
    compare_diagnostics={} if comparison_ok else {"baseline":model_diagnostic(workflow,observed["baseline"],reference),"scenario":model_diagnostic(candidate,observed["scenario"],new)}
    regression_diagnostics={} if regression_ok else {"baseline":model_diagnostic(workflow,reg["baseline"],reference),"candidate":model_diagnostic(candidate,reg["candidate"],new),"actual_check_rows":reg["checks"]}
    return {"overrides":overrides,"candidate":candidate,"candidate_expected":new,
        "compare":{"expected":expected_compare,"actual":actual_compare,"match":comparison_ok,"mismatch_details":compare_diagnostics},
        "rank":{"factor":factor,"expected":expected_rank,"actual":actual_rank,"match":expected_rank==actual_rank},
        "regression":{"policy":policy,"expected_checks":expected_checks,"actual_checks":actual_checks,
                      "expected_status":expected_status,"actual_status":reg["status"],"match":regression_ok,"mismatch_details":regression_diagnostics}}

def generated(seed, count):
    rng=random.Random(seed)
    for index in range(count):
        size=rng.randint(1,8)
        tasks=[]
        for i in range(size):
            parents=[f"t{j}" for j in range(i) if rng.randrange(4)==0]
            task={"id":f"t{i}","duration_ms":rng.randrange(15),"depends_on":parents}
            if rng.randrange(4)!=0:
                task["cost_microusd"]=rng.randrange(100)
            rng.shuffle(task["depends_on"])
            tasks.append(task)
        rng.shuffle(tasks)
        yield {"id":f"seeded-{index:04d}","workflow":{"tasks":tasks}}

def fixed_case(case):
    expected=case["expected"]
    kind=case["kind"]
    if kind=="model":
        observed=projection(analyze(case["workflow"]),False)
        reference=oracle(case["workflow"])
        raw=analyze(case["workflow"])
        full_match=model_check(case["workflow"],raw,reference)
        match=observed==expected and full_match
        return {"fixture_id":case["id"],"kind":kind,"expected":expected,
                "actual":observed,"full_expected":reference,"full_actual":projection(raw),
                "representative_path":raw["representative_critical_path"],"path_oracle_match":full_match,"match":match,
                "mismatch_details":{} if full_match else model_diagnostic(case["workflow"],raw,reference)}
    if kind=="invalid":
        try:
            analyze(case["workflow"])
            observed={"status":"ACCEPTED"}
        except WorkflowError as exc:
            observed={"status":"INVALID", "reason_contains":expected.get("reason_contains") if expected.get("reason_contains", "") in str(exc) else str(exc)}
    elif kind=="regression":
        r=check_regression(case["baseline"],case["candidate"],case["policy"])
        observed={"status":r["status"],"checks":{c["name"]:c["status"] for c in r["checks"]}}
        exact=exact_rows(r["checks"],"name",expected["checks"])
        return {"fixture_id":case["id"],"kind":kind,"expected":expected,"actual":observed,
                "match":expected==observed and exact,
                "mismatch_details":{} if expected==observed and exact else {"actual_check_rows":r["checks"]}}
    else:
        raise ValueError("unknown fixture kind")
    return {"fixture_id":case["id"],"kind":kind,"expected":expected,
            "actual":observed,"match":expected==observed}

def run(seed=SEED,count=150,timing=False):
    start=time.perf_counter_ns()
    fixture_bytes=FIXTURES.read_bytes()
    fixed=[fixed_case(c) for c in json.loads(fixture_bytes)["cases"]]
    random_results=[]
    extra_rng=random.Random(seed ^ 0xBEE5)
    for case in generated(seed,count):
        expectation=oracle(case["workflow"])
        raw=analyze(case["workflow"])
        actual=projection(raw)
        extras=generated_extras(case["workflow"],expectation,extra_rng)
        ok=model_check(case["workflow"],raw,expectation)
        random_results.append({"fixture_id":case["id"],"workflow":case["workflow"],
                               "expected":expectation,"actual":actual,"representative_path":raw["representative_critical_path"],
                               "model_match":ok,"mismatch_details":{} if ok else model_diagnostic(case["workflow"],raw,expectation),"extras":extras,
                               "match":ok and all(extras[k]["match"] for k in ("compare","rank","regression"))})
    all_cases=fixed+random_results
    elapsed=time.perf_counter_ns()-start
    return {
        "schema_version":2,
        "classification":"synthetic model consistency, not production performance",
        "provenance":"AI-authored fixtures, hand-derived expectations and separately coded in-process path oracle; not independently authored or externally reproduced",
        "solver_source_sha256":{name:hashlib.sha256((ROOT.parent/"src/agent_workflow_doctor"/name).read_bytes()).hexdigest() for name in ["core.py","regression.py"]},
        "fixture_sha256":hashlib.sha256(fixture_bytes).hexdigest(),
        "seed":seed,"generated_count":count,"python_version":sys.version.split()[0],
        "fixed":fixed,"generated":random_results,
        "summary":{"checks":len(all_cases),"matches":sum(c["match"] for c in all_cases),
                   "mismatches":sum(not c["match"] for c in all_cases)},
        "measured":{"harness_wall_time_ns":elapsed if timing else None,
                    "scope":"one local harness invocation; timing opt-in, not comparable workflow latency or a throughput benchmark"},
        "unverified":["real execution latency","model quality","cost accuracy","production workloads","external reproducibility","retries or dynamic branch behavior"]
    }

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,default=SEED)
    parser.add_argument("--count",type=int,default=150)
    parser.add_argument("--timing",action="store_true",help="include local harness wall time (nondeterministic)")
    args=parser.parse_args()
    if not 0<=args.count<=MAX_GENERATED:
        parser.error("count must be between 0 and 1000")
    try:
        report=run(args.seed,args.count,args.timing)
    except (OSError,ValueError,KeyError):
        print("benchmark lab: invalid fixture or solver failure",file=sys.stderr)
        return 2
    print(json.dumps(report,indent=2,sort_keys=True,allow_nan=False))
    return 1 if report["summary"]["mismatches"] else 0

if __name__=="__main__":
    raise SystemExit(main())
