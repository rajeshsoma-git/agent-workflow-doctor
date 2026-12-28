# From observed traces to explicit workflow models

Adapter-only v0.3.0a0 candidate. No separate GitHub Action or registry publishing workflow is included in this change. Public stable reference: v0.2.0 preview release.

## Reproduce the example

From the repository root, with Python 3.10 or newer (no API key):

    PYTHONPATH=src python -m agent_workflow_doctor.cli otel-summary examples/otel-synthetic.json
    PYTHONPATH=src python -m agent_workflow_doctor.cli otel-workflow examples/otel-synthetic.json --manifest examples/otel-manifest.json > model.json
    PYTHONPATH=src python -m agent_workflow_doctor.cli analyze model.json

Use a fresh working directory or output filename to avoid overwriting your own data. The example uses synthetic input. Expected values: 120 ms observed timestamp envelope, 110 ms interval union, 10 ms uncovered; 55 ms modeled makespan from explicit finish-to-start dependencies. These are different quantities, not a measured improvement from 120 to 55 ms.

```mermaid
flowchart LR
    T[Saved OTLP JSON] --> O[Observed timestamp summary]
    T --> M[Explicit span-to-task mapping]
    D[Caller-supplied dependencies] --> M
    M --> W[Validated DAG]
    W --> A[Modeled makespan and slack]
```

| Question | Timestamp summary | Explicit DAG model |
| --- | --- | --- |
| Input | Recorded span timestamps | Selected spans and caller-justified edges |
| Output | Envelope, union, gaps | Modeled makespan and slack |
| What is absent? | Causal critical path, completeness, cost | Runtime scheduling, retries, queues, workload quality |
| Trust boundary | Sanitized, authorized local JSON | Caller must independently justify task semantics |

## Optional LangGraph example

Python 3.11+; pinned LangGraph 1.3.6. The adapter supports only trusted uncompiled linear StateGraph builders. Follow [the contract](langgraph-adapter.md).

    python -m pip install '.[langgraph]'
    LANGSMITH_TRACING=false python examples/langgraph_sequence.py

## Review checklist

- No API or network requests in the base CLI; inspect optional dependencies separately.
- No inferred edges or cost from span ancestry, links, chronology or token attributes.
- Reject inconsistent explicit dependencies, incomplete selected ancestry and ambiguous roots.
- Treat input and output identifiers as potentially sensitive.
- Use version-pinned, trusted code and synthetic fixtures for reproduction.
- Do not treat internal test results as external adoption, production benchmarks or independent validation.

The separate experimental GitHub Action is not part of this candidate. Genuine cross-fork validation is still required before recommending it as a reusable integration.
