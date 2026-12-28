"""Offline workflow preflight analysis."""
from .core import analyze, compare, parse_workflow, rank_speedups, WorkflowError

from .regression import check_regression
from .report import render_report

__version__ = "0.3.0a0"
__all__ = ["analyze", "compare", "parse_workflow", "rank_speedups", "WorkflowError", "check_regression", "render_report"]
