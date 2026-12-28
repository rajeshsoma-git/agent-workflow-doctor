import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from agent_workflow_doctor.otel import summarize, explicit_workflow
from agent_workflow_doctor.core import analyze, WorkflowError

ROOT = Path(__file__).resolve().parents[1]
class OTelTest(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads((ROOT/"examples/otel-synthetic.json").read_text())
        self.manifest = json.loads((ROOT/"examples/otel-manifest.json").read_text())
        self.spans = self.raw["resourceSpans"][0]["scopeSpans"][0]["spans"]

    def test_union_no_double_count(self):
        s = summarize(self.raw)["traces"][0]
        self.assertEqual(s["observed_envelope_ns"], "120000000")
        self.assertEqual(s["observed_interval_union_ns"], "110000000")
        self.assertEqual(s["observed_uncovered_ns"], "10000000")
        self.assertFalse(s["workflow_dependencies_inferred"])
        self.assertIsNone(s["total_cost_microusd"])
        self.assertEqual(s["completeness"], "unknown")

    def test_missing_duration_and_parent(self):
        self.spans[1].pop("endTimeUnixNano")
        self.spans[1]["parentSpanId"] = "bbbbbbbbbbbbbbbb"
        s = summarize(self.raw)["traces"][0]
        self.assertEqual(s["missing_interval_count"], 1)
        self.assertEqual(s["missing_parent_count"], 1)
        with self.assertRaises(WorkflowError):
            explicit_workflow(self.raw,self.manifest)

    def test_invalid_and_duplicate(self):
        self.spans.append(copy.deepcopy(self.spans[0]))
        with self.assertRaises(WorkflowError):
            summarize(self.raw)
        self.spans.pop()
        self.spans[0]["endTimeUnixNano"] = 1
        with self.assertRaises(WorkflowError):
            summarize(self.raw)
        self.spans[0]["endTimeUnixNano"] = True
        with self.assertRaises(WorkflowError):
            summarize(self.raw)

    def test_explicit_model_and_links_ignored(self):
        model = explicit_workflow(self.raw,self.manifest)
        self.assertEqual(model["tasks"][1]["depends_on"], [])
        self.assertEqual(analyze(model)["makespan_ms"], 55)
        self.assertIsNone(analyze(model)["total_cost_microusd"])

    def test_explicit_requirements(self):
        self.manifest["dependencies_are_finish_to_start"] = False
        with self.assertRaises(WorkflowError):
            explicit_workflow(self.raw,self.manifest)
        self.manifest["dependencies_are_finish_to_start"] = True
        self.manifest["tasks"][1]["depends_on"] = ["a"] # a and b overlap
        with self.assertRaises(WorkflowError):
            explicit_workflow(self.raw,self.manifest)
        self.manifest["tasks"][1]["depends_on"] = []
        self.manifest["tasks"].append({"id":"root","span_id":self.spans[0]["spanId"],"depends_on":[]})
        with self.assertRaises(WorkflowError):
            explicit_workflow(self.raw,self.manifest)

    def test_order_independent_and_opaque_attributes(self):
        self.spans[0]["attributes"] = [{"key":"secret", "value":{"stringValue":"DO_NOT_LEAK"}}]
        result = summarize(self.raw)
        self.spans.reverse()
        self.assertEqual(result,summarize(self.raw))
        self.assertNotIn("DO_NOT_LEAK", json.dumps(result))

    def test_parent_cycle_and_ancestry_missing(self):
        self.spans[0]["parentSpanId"] = self.spans[1]["spanId"]
        with self.assertRaises(WorkflowError):
            summarize(self.raw)
        self.spans[0]["parentSpanId"] = "eeeeeeeeeeeeeeee"
        self.assertEqual(summarize(self.raw)["traces"][0]["missing_parent_count"],1)
        with self.assertRaises(WorkflowError):
            explicit_workflow(self.raw,self.manifest)

    def test_missing_all_timestamps(self):
        for s in self.spans:
            s["startTimeUnixNano"] = "0"
        result = summarize(self.raw)["traces"][0]
        self.assertIsNone(result["observed_interval_union_ns"])
        self.assertEqual(result["missing_interval_count"],5)

    def test_cli(self):
        args = [sys.executable,"-m","agent_workflow_doctor.cli","otel-summary",str(ROOT/"examples/otel-synthetic.json")]
        result = subprocess.run(args, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["traces"][0]["span_count"],5)
        args[3] = "otel-workflow"
        args += ["--manifest",str(ROOT/"examples/otel-manifest.json")]
        result = subprocess.run(args, capture_output=True, text=True, check=True)
        self.assertEqual(analyze(json.loads(result.stdout))["makespan_ms"],55)

    def test_empty_missing_shape(self):
        for bad in [
            {}, {"resourceSpans":[]}, {"resourceSpans":[{}]},
            {"resourceSpans":[{"scope_spans":[]}]},
            {"resourceSpans":[{"scopeSpans":[{}]}]},
            {"resourceSpans":[{"scopeSpans":[{"spans":[]}]}]},
        ]:
            with self.subTest(bad=bad), self.assertRaises(WorkflowError):
                summarize(bad)

    def test_unselected_cycle_and_multiple_roots(self):
        a = copy.deepcopy(self.spans[0])
        b = copy.deepcopy(a)
        a["spanId"], b["spanId"] = "0000000000000010", "0000000000000011"
        a["parentSpanId"], b["parentSpanId"] = b["spanId"], a["spanId"]
        self.spans.extend([a,b])
        with self.assertRaises(WorkflowError):
            explicit_workflow(self.raw,self.manifest)
        self.spans.pop()
        a.pop("parentSpanId")
        self.assertEqual(summarize(self.raw)["traces"][0]["recorded_shape"],
                         "multiple_roots_nonconforming_or_ambiguous")
        with self.assertRaises(WorkflowError):
            explicit_workflow(self.raw,self.manifest)

    def test_linear_long_ancestry(self):
        start = self.spans[0]["startTimeUnixNano"]
        trace = self.spans[0]["traceId"]
        self.spans.clear()
        for i in range(1,5001):
            span = {"traceId":trace, "spanId":f"{i:016x}",
                    "startTimeUnixNano":start, "endTimeUnixNano":start}
            if i>1:
                span["parentSpanId"] = f"{i-1:016x}"
            self.spans.append(span)
        self.assertEqual(summarize(self.raw)["traces"][0]["span_count"],5000)
        self.manifest["tasks"]=[{"id":"last","span_id":f"{5000:016x}","depends_on":[]}]
        self.assertEqual(explicit_workflow(self.raw,self.manifest)["tasks"][0]["duration_ms"],0)
        self.spans[-1]["endTimeUnixNano"]=str(int(start)+1)
        self.assertEqual(explicit_workflow(self.raw,self.manifest)["tasks"][0]["duration_ms"],1)
        self.spans[0]["parentSpanId"]=self.spans[-1]["spanId"]
        with self.assertRaises(WorkflowError):
            summarize(self.raw)

    def test_generic_duplicate_key_error(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"bad.json"
            f.write_text('{"SENSITIVE_KEY":"a","SENSITIVE_KEY":"b"}')
            res=subprocess.run([sys.executable,"-m","agent_workflow_doctor.cli","otel-summary",str(f)],
                               capture_output=True,text=True)
            self.assertEqual(res.returncode,2)
            self.assertNotIn("SENSITIVE_KEY",res.stderr)
            self.assertIn("duplicate JSON key",res.stderr)
