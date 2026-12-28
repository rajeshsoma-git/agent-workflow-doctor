"""Restricted, version-pinned static model adapter for trusted LangGraph builders.

Neither this adapter nor its output verifies runtime behavior. The caller must
attest the modeled execution is an ordinary successful one-shot sequence.
"""
from importlib.metadata import PackageNotFoundError, version

from .core import ID, MAX_NODES, WorkflowError, parse_workflow


SUPPORTED_LANGGRAPH_VERSION = "1.3.6"


def from_langgraph(builder, modeled_tasks, *, assume_one_shot=False):
    """Convert a trusted, uncompiled StateGraph linear sequence into AWD input.

    modeled_tasks is a list of AWD task objects, including explicit depends_on
    even for the first node. The builder is inspected but not compiled or invoked.
    This function does not inspect node functions, prove the assumption, or
    measure latency/cost. It is not suitable for untrusted Python objects.
    """
    if assume_one_shot is not True:
        raise WorkflowError("explicit assume_one_shot=True is required; verify trusted node behavior")
    try:
        installed = version("langgraph")
    except PackageNotFoundError as exc:
        raise WorkflowError("LangGraph is not installed; optional adapter unavailable") from exc
    if installed != SUPPORTED_LANGGRAPH_VERSION:
        raise WorkflowError(f"unsupported LangGraph version {installed}; expected {SUPPORTED_LANGGRAPH_VERSION}")
    try:
        from langgraph.graph import END, START, StateGraph
        from langgraph.pregel import Pregel
    except ImportError as exc:
        raise WorkflowError("LangGraph could not be imported") from exc
    if type(builder) is not StateGraph:
        raise WorkflowError("expected exact uncompiled LangGraph StateGraph builder")
    try:
        if builder.compiled:
            raise WorkflowError("compiled builders are unsupported")
        if builder.branches or builder.waiting_edges or builder.managed:
            raise WorkflowError("conditional branches, waiting edges and managed state are unsupported")
        defaults = builder._node_defaults  # private, version-pinned
        if any(getattr(defaults, option) is not None for option in (
            "retry_policy", "cache_policy", "error_handler", "timeout"
        )):
            raise WorkflowError("configured node defaults are unsupported")
        nodes = builder.nodes
        if not 1 <= len(nodes) <= MAX_NODES or any(
            not isinstance(node, str) or not ID.fullmatch(node) or node in (START, END)
            for node in nodes
        ):
            raise WorkflowError("invalid or unsupported node identifiers/count")
        for node, spec in nodes.items():
            if isinstance(spec.runnable, Pregel):
                raise WorkflowError(f"{node}: direct compiled subgraph is unsupported")
            if (spec.ends or spec.defer or spec.is_error_handler
                    or any(getattr(spec, option) is not None for option in (
                        "retry_policy", "cache_policy", "error_handler_node", "timeout", "trace_policy"
                    ))):
                raise WorkflowError(f"{node}: configured node policy, defer, handler or routing destination unsupported")
        edges = builder.edges
        universe = {START, END, *nodes}
        if len(edges) != len(nodes) + 1:
            raise WorkflowError("only a single linear START-to-END sequence is supported")
        predecessor, successor = {}, {}
        for source, target in edges:
            if source not in universe or target not in universe or source == END or target == START:
                raise WorkflowError("invalid endpoint in sequence")
            if source in successor or target in predecessor:
                raise WorkflowError("fan-out and fan-in are unsupported")
            successor[source] = target
            predecessor[target] = source
        visited = set()
        current = successor.get(START)
        while current is not None and current != END:
            if current in visited:
                raise WorkflowError("cycle in sequence")
            visited.add(current)
            current = successor.get(current)
        if current != END or visited != set(nodes):
            raise WorkflowError("sequence must visit every node once before END")
    except (AttributeError, TypeError, KeyError) as exc:
        raise WorkflowError("unsupported LangGraph builder shape") from exc
    # Enforce exact modeled task coverage; do not infer/insert durations,
    # dependencies or costs. Core validation enforces bounded integer units.
    if not isinstance(modeled_tasks, list) or any(
        not isinstance(task, dict) or "depends_on" not in task for task in modeled_tasks
    ):
        raise WorkflowError("modeled tasks must include explicit dependencies")
    tasks = parse_workflow({"tasks": modeled_tasks})
    if {task.id for task in tasks} != set(nodes):
        raise WorkflowError("modeled tasks must match all and only the builder nodes")
    for task in tasks:
        expected = () if predecessor[task.id] == START else (predecessor[task.id],)
        if task.depends_on != expected:
            raise WorkflowError(f"{task.id}: modeled dependencies do not match sequence")
    result = []
    for task in tasks:
        item = {"id": task.id, "duration_ms": task.duration_ms, "depends_on": list(task.depends_on)}
        if task.cost_microusd is not None:
            item["cost_microusd"] = task.cost_microusd
        result.append(item)
    return {"tasks": result}
