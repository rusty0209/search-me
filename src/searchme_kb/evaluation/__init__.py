"""Repeatable offline evaluation for Search Me retrieval and answer quality."""

from .baseline import compare_to_baseline, load_baseline, write_baseline
from .models import DatasetError, EvaluationDataset, load_dataset
from .report import render_markdown
from .runner import run_evaluation

__all__ = [
    "DatasetError",
    "EvaluationDataset",
    "compare_to_baseline",
    "load_baseline",
    "load_dataset",
    "render_markdown",
    "run_evaluation",
    "write_baseline",
]
