"""Shared fixtures.

Every test gets its own temporary workspace, so nothing a test writes can be
read by another one. Tests only ever touch the synthetic files in data/samples.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payroll_conversion.pipeline import ConversionPipeline  # noqa: E402

SAMPLES = ROOT / "data" / "samples"
USER = "test.miner@epiuse.test"


@pytest.fixture
def workspace(tmp_path) -> Path:
    return tmp_path / "workspace"


@pytest.fixture
def pipeline(workspace) -> ConversionPipeline:
    return ConversionPipeline(workspace=workspace)


@pytest.fixture
def messy_file(pipeline):
    """The realistic case: odd headers, unmatched columns, misleading names."""
    return pipeline.ingest(SAMPLES / "messy_legacy_export.csv", USER, "TEST-01")


@pytest.fixture
def clean_file(pipeline):
    """The easy case: every column already uses a template field name."""
    return pipeline.ingest(SAMPLES / "clean_payroll.xlsx", USER, "TEST-01")


class RecordingSuggester:
    """Stands in for an external AI service and keeps what it was handed.

    No network call. The tests use it to inspect the exact payload that would
    have left the system.
    """

    name = "recording-test-suggester"

    def __init__(self, answers: Dict[str, str] | None = None, fail: Exception | None = None):
        self.answers = answers or {}
        self.fail = fail
        self.received = None

    def suggest(self, fields, sample):
        self.received = sample
        if self.fail is not None:
            raise self.fail
        return self.answers
