import unittest
from typing import TypedDict
from importlib.util import find_spec
from unittest.mock import patch

from agent_workflow_doctor.core import WorkflowError, analyze
from agent_workflow_doctor.langgraph_adapter import from_langgraph


@unittest.skipUnless(find_spec("langgraph"), "optional LangGraph unavailable")
class RealLangGraphTests(unittest.TestCase):
    def setUp(self):
        from langgraph.graph import StateGraph, START, END
        self.START = START
        self.END = END
        class S(TypedDict):
            value: int
        self.S = S
        self.builder = StateGraph(S)
        self.calls = []
        def first(s):
            self.calls.append("first")
            return {"value": s["value"] + 1}
        def second(s):
            self.calls.append("second")
            return {"value": s["value"] * 2}
        self.builder.add_node("first", first)
        self.builder.add_node("second", second)
        self.builder.add_edge(START, "first")
        self.builder.add_edge("first", "second")
        self.builder.add_edge("second", END)
        self.tasks = [
            {"id":"second","depends_on":["first"],"duration_ms":30},
            {"id":"first","depends_on":[],"duration_ms":20,"cost_microusd":0},
        ]

    def convert(self):
        return from_langgraph(self.builder, self.tasks, assume_one_shot=True)

    def test_real_sequence(self):
        raw = self.convert()
        self.assertFalse(self.calls)
        self.assertEqual(raw["tasks"][0]["id"], "first")
        result = analyze(raw)
        self.assertEqual(result["makespan_ms"], 50)
        self.assertEqual(result["representative_critical_path"], ["first","second"])
        self.assertIsNone(result["total_cost_microusd"])
        self.assertEqual(result["unknown_cost_tasks"], ["second"])
        self.assertEqual(self.builder.compile().invoke({"value": 3}), {"value":8})
        self.assertEqual(self.calls, ["first", "second"])

    def test_requires_attestation(self):
        with self.assertRaises(WorkflowError):
            from_langgraph(self.builder, self.tasks)
        with self.assertRaises(WorkflowError):
            from_langgraph(self.builder, self.tasks, assume_one_shot=1)

    def test_version_gate(self):
        with patch("agent_workflow_doctor.langgraph_adapter.version", return_value="1.3.5"):
            with self.assertRaises(WorkflowError):
                self.convert()

    def test_compiled_builder_rejected(self):
        compiled = self.builder.compile()
        with self.assertRaises(WorkflowError):
            self.convert()
        with self.assertRaises(WorkflowError):
            from_langgraph(compiled, self.tasks, assume_one_shot=True)

    def test_conditional_branch(self):
        self.builder.add_conditional_edges("first", lambda s: "second", ["second"])
        with self.assertRaises(WorkflowError):
            self.convert()

    def test_waiting_edge(self):
        self.builder.add_edge(["first"], "second")
        with self.assertRaises(WorkflowError):
            self.convert()

    def test_extra_edge(self):
        self.builder.add_edge("first", self.END)
        with self.assertRaises(WorkflowError):
            self.convert()

    def test_cycle(self):
        self.builder.edges.remove(("second", self.END))
        self.builder.add_edge("second", "first")
        with self.assertRaises(WorkflowError):
            self.convert()

    def test_disconnected_cycle(self):
        self.builder.edges.clear()
        self.builder.edges.update({(self.START,self.END),("first","second"),("second","first")})
        with self.assertRaises(WorkflowError):
            self.convert()

    def test_retry_default(self):
        from langgraph.types import RetryPolicy
        self.builder.set_node_defaults(retry_policy=RetryPolicy())
        with self.assertRaises(WorkflowError):
            self.convert()

    def test_node_policy(self):
        from langgraph.graph import StateGraph
        from langgraph.types import RetryPolicy, CachePolicy, TimeoutPolicy
        async def work(s):
            return s
        for opts in ({"retry_policy":RetryPolicy()}, {"cache_policy":CachePolicy()},
                     {"defer":True}, {"destinations":("other",)}, {"timeout":TimeoutPolicy(run_timeout=3)}):
            with self.subTest(opts=opts):
                b = StateGraph(self.S)
                b.add_node("first", work, **opts)
                b.add_edge(self.START,"first")
                b.add_edge("first",self.END)
                with self.assertRaisesRegex(WorkflowError, "configured node policy"):
                    from_langgraph(b,[{"id":"first","depends_on":[],"duration_ms":20}], assume_one_shot=True)

    def test_direct_subgraph(self):
        from langgraph.graph import StateGraph
        inner = self.builder.compile()
        outer = StateGraph(self.S)
        outer.add_node("nested", inner)
        outer.add_edge(self.START, "nested")
        outer.add_edge("nested", self.END)
        with self.assertRaisesRegex(WorkflowError, "direct compiled subgraph"):
            from_langgraph(outer,[{"id":"nested","duration_ms":5,"depends_on":[]}], assume_one_shot=True)

    def test_exact_modeled_task_set(self):
        for tasks in (self.tasks[:1], self.tasks + [{"id":"ghost","duration_ms":1,"depends_on":[]}],
                      self.tasks + [self.tasks[0]]):
            with self.subTest(tasks=tasks), self.assertRaises(WorkflowError):
                from_langgraph(self.builder,tasks,assume_one_shot=True)

    def test_explicit_dependencies_required(self):
        for deps in ([], ["second"], ["first","first"]):
            rows = [dict(t) for t in self.tasks]
            rows[0]["depends_on"] = deps
            with self.subTest(deps=deps), self.assertRaises(WorkflowError):
                from_langgraph(self.builder, rows, assume_one_shot=True)
        rows = [dict(t) for t in self.tasks]
        del rows[1]["depends_on"]
        with self.assertRaises(WorkflowError):
            from_langgraph(self.builder,rows,assume_one_shot=True)

    def test_units_not_guessed(self):
        for value in (-1, 1.1, True, 10**13, "20", None):
            rows = [dict(t) for t in self.tasks]
            rows[0]["duration_ms"] = value
            with self.subTest(value=value), self.assertRaises(WorkflowError):
                from_langgraph(self.builder,rows,assume_one_shot=True)

    def test_inputs_unchanged(self):
        from copy import deepcopy
        before_tasks = deepcopy(self.tasks)
        before_edges = self.builder.edges.copy()
        raw = self.convert()
        raw["tasks"][1]["depends_on"].append("other")
        self.assertEqual(self.tasks, before_tasks)
        self.assertEqual(self.builder.edges, before_edges)
        self.assertFalse(self.builder.compiled)
        self.assertFalse(self.calls)


class DependencyAvailabilityTests(unittest.TestCase):
    def test_no_langgraph(self):
        from importlib.metadata import PackageNotFoundError
        with patch("agent_workflow_doctor.langgraph_adapter.version", side_effect=PackageNotFoundError("langgraph")):
            with self.assertRaises(WorkflowError):
                from_langgraph(object(),[],assume_one_shot=True)
