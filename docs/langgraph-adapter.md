# Experimental LangGraph static sequence adapter

Prototype target: AWD 0.3.0a0 (unchanged 0.2.0 core), LangGraph Python **1.3.6 exactly**.
Optional dependency (requires Python 3.11+; locally tested on Python 3.12): install with `pip install ".[langgraph]"` from the checkout. No change to core runtime dependencies.
This adapter uses internal fields in the pinned LangGraph version, so version
changes are deliberately rejected pending fresh verification. It is not a
general LangGraph importer, nor a LangGraph-endorsed integration.

## Contract

Use only a trusted, exact, uncompiled Python `StateGraph` builder with a single
linear sequence from START to END, visiting every registered node once.
Call before compilation:

```python
from agent_workflow_doctor.langgraph_adapter import from_langgraph
from agent_workflow_doctor import analyze

model = from_langgraph(builder, [
    {"id":"prepare","depends_on":[],"duration_ms":20},
    {"id":"validate","depends_on":["prepare"],"duration_ms":30},
], assume_one_shot=True)
result = analyze(model)
```

The caller supplies model values, which are hypothetical/estimated unless the
caller has independently measured them. The adapter does not generate durations
or costs; omitted costs remain unknown. Every dependency, including the initial
empty list, must exactly match the builder topology. START and END are control
markers, not tasks. The adapter does not invoke, compile, mutate or import graph
code from a file. It produces ordinary AWD task input, without a runtime trace.

Caller attestation means *this modeled execution* is a successful one-shot
sequence, with ordinary state updates, no Command/Send, interrupts or resume,
hidden task retries, dynamic dispatch, caching, nested graphs, error handlers,
managed state effects, or other control-flow changes within a node. The adapter
does not inspect or prove node behavior. A malicious, faulty or later-mutated
builder, node or false attestation can invalidate the model. The caller must
review source/control flow and future compile/runtime configuration separately;
do not use the adapter on untrusted objects. Graph edge diagrams cannot prove
absence of runtime routing. It does not measure orchestration overhead,
super-step scheduling, network delays, failure paths or runtime costs.

Visible conditional branches, waiting edges, cycles, disconnected nodes, fan-in,
fan-out, direct compiled subgraphs, node routing destinations/defer, configured retry/cache/timeout/
error-handler/trace policies, and graph-wide node defaults are rejected. Base AWD
validation applies to modeled tasks. The output is a modeled sequential critical
path, not observed performance.

## Primary source references

Checked 2026-12-28:
- [LangGraph Graph API build checklist](https://docs.langchain.com/oss/python/langgraph/use-graph-api) distinguishes sequence, branching, loops, parallel paths, Command/Send and node options.
- [StateGraph builder reference](https://reference.langchain.com/python/langgraph/graph/state/StateGraph) identifies builder attributes and execution-via-compilation model.
- [add_edge](https://reference.langchain.com/python/langgraph/graph/state/StateGraph/add_edge) distinguishes single edge from wait-all multiple-input semantics.
- [add_node](https://reference.langchain.com/python/langgraph/graph/state/StateGraph/add_node) introduces rendering-only destinations and execution policies.
- [set_node_defaults](https://reference.langchain.com/python/langgraph/graph/state/StateGraph/set_node_defaults) documents graph-wide policy application.
- Python package source inspected from the actual PyPI wheel `langgraph-1.3.6-py3-none-any.whl` to validate node specification and graph defaults. Upstream main is not a version pin.

## Local verification

From the prototype root:
```sh
python -m pip install --no-compile --only-binary=:all: --target deps langgraph==1.3.6
PYTHONPATH=src:deps LANGSMITH_TRACING=false python -m unittest discover -s tests -v
PYTHONPATH=src:deps LANGSMITH_TRACING=false python examples/langgraph_sequence.py
```

The test suite includes real LangGraph construction, and invokes only a
standalone two-node synthetic arithmetic sequence to cross-check order, not
latency. No LLM, external provider, customer data or credentials are used.
A test run without the optional dependency skips real LangGraph tests and
cannot certify compatibility. CI, platform matrix and independent review
remain publication gates.
