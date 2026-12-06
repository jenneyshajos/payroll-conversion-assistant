"""Step 1 — File Ingestion and Document Store (FR-01).

Expected evidence from the Assignment 2 plan: a PDF is refused with a message
saying only Excel and CSV are accepted, and an accepted file reports columns
and a row count that match the original.
"""

from __future__ import annotations

import csv

import pytest

from conftest import SAMPLES, USER
from payroll_conversion.models import FileState, NotAuthenticatedError, UnsupportedFileError


def test_pdf_is_refused_with_a_reason(pipeline):
    with pytest.raises(UnsupportedFileError) as error:
        pipeline.ingest(SAMPLES / "legacy_export.pdf", USER, "TEST-01")

    message = str(error.value)
    assert "PDF" in message
    assert ".xlsx" in message and ".csv" in message
    assert pipeline.files() == []


def test_refused_upload_is_still_logged(pipeline):
    with pytest.raises(UnsupportedFileError):
        pipeline.ingest(SAMPLES / "legacy_export.pdf", USER, "TEST-01")

    refusals = [e for e in pipeline.store.audit.entries() if e["action"] == "ingest_refused"]
    assert len(refusals) == 1
    assert refusals[0]["actor"] == USER
    assert refusals[0]["outcome"] == "refused"


def test_csv_columns_and_row_count_match_the_original(pipeline, messy_file):
    with open(SAMPLES / "messy_legacy_export.csv", newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))

    assert messy_file.columns == [h.strip() for h in rows[0]]
    assert messy_file.row_count == len(rows) - 1
    assert messy_file.state is FileState.UPLOADED
    assert messy_file.file_type == "csv"


def test_xlsx_columns_and_row_count_are_read(pipeline, clean_file):
    assert clean_file.file_type == "xlsx"
    assert clean_file.row_count == 40
    assert "Bank Account Number" in clean_file.columns
    assert len(clean_file.columns) == 14


def test_a_file_with_no_rows_is_refused(pipeline):
    with pytest.raises(UnsupportedFileError) as error:
        pipeline.ingest(SAMPLES / "headers_only.csv", USER, "TEST-01")
    assert "no data rows" in str(error.value)


def test_a_missing_file_is_refused(pipeline, tmp_path):
    with pytest.raises(UnsupportedFileError):
        pipeline.ingest(tmp_path / "does_not_exist.csv", USER, "TEST-01")


def test_ingestion_requires_a_signed_in_user(pipeline):
    with pytest.raises(NotAuthenticatedError):
        pipeline.ingest(SAMPLES / "clean_payroll.xlsx", "", "TEST-01")
    assert pipeline.files() == []


def test_every_ingested_file_gets_its_own_id(pipeline):
    first = pipeline.ingest(SAMPLES / "clean_payroll.xlsx", USER, "TEST-01")
    second = pipeline.ingest(SAMPLES / "clean_payroll.xlsx", USER, "TEST-02")
    assert first.file_id != second.file_id
    assert {f.file_id for f in pipeline.files()} == {first.file_id, second.file_id}


def test_store_key_does_not_claim_to_encrypt_files(pipeline, monkeypatch):
    monkeypatch.setenv("PCA_STORE_KEY", "test-key")
    source = SAMPLES / "messy_legacy_export.csv"

    record = pipeline.ingest(source, USER, "TEST-01")

    stored = pipeline.store.original_path(record.file_id)
    assert stored is not None
    assert stored.read_bytes() == source.read_bytes()
    accepted = [
        event
        for event in pipeline.store.audit.entries()
        if event["action"] == "ingest_accepted"
    ]
    assert "encryption on" not in accepted[-1]["detail"]
