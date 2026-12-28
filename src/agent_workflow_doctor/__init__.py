"""Offline workflow preflight analysis."""
from .core import analyze, compare, parse_workflow, rank_speedups, WorkflowError

__version__ = "0.1.0"
__all__ = ["analyze", "compare", "parse_workflow", "rank_speedups", "WorkflowError"]
