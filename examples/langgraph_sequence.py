"""Synthetic example, model units are hand-entered, not measured."""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from agent_workflow_doctor import analyze
from agent_workflow_doctor.langgraph_adapter import from_langgraph

class State(TypedDict):
    value: int

def prepare(state: State):
    return {"value": state["value"] + 1}

def validate(state: State):
    return {"value": state["value"] * 2}

builder = StateGraph(State)
builder.add_node("prepare", prepare)
builder.add_node("validate", validate)
builder.add_edge(START, "prepare")
builder.add_edge("prepare", "validate")
builder.add_edge("validate", END)
modeled = [
    {"id": "prepare", "depends_on": [], "duration_ms": 20},
    {"id": "validate", "depends_on": ["prepare"], "duration_ms": 30},
]
print(analyze(from_langgraph(builder, modeled, assume_one_shot=True)))
