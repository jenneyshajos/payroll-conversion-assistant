"""Step 7 — what reaches an external AI service (NFR-07).

Expected evidence from the plan: log what is sent to the AI service, and only
hidden headers and ten rows appear.
"""

from __future__ import annotations

import json

import pytest

from conftest import SAMPLES, USER, RecordingSuggester
from payroll_conversion.document_store import SAMPLE_ROWS
from payroll_conversion.masking import looks_sensitive
from payroll_conversion.pipeline import ConversionPipeline


@pytest.fixture
def with_suggester(workspace, messy_file):
    suggester = RecordingSuggester({"Hire Date": "Date of Joining"})
    pipe = ConversionPipeline(workspace=workspace, suggester=suggester)
    pipe.match(messy_file.file_id, actor=USER)
    return pipe, suggester, messy_file


def test_nothing_is_sent_when_no_suggester_is_configured(pipeline, messy_file):
    pipeline.match(messy_file.file_id, actor=USER)
    assert pipeline.store.outbound.entries() == []


def test_the_call_is_logged(with_suggester):
    pipe, suggester, _ = with_suggester
    entries = pipe.store.outbound.entries()
    assert len(entries) == 1
    assert entries[0]["destination"] == suggester.name


def test_at_most_ten_rows_per_column_are_sent(with_suggester):
    pipe, _, record = with_suggester
    payload = pipe.store.outbound.entries()[0]["payload"]

    assert record.row_count > SAMPLE_ROWS
    for column in payload["columns"]:
        assert len(column["sample"]) <= SAMPLE_ROWS


def test_the_sent_payload_contains_no_full_account_or_id_number(with_suggester):
    pipe, _, _ = with_suggester
    payload = pipe.store.outbound.entries()[0]["payload"]

    for column in payload["columns"]:
        for value in column["sample"]:
            assert not looks_sensitive(value), f"{column['header']} leaked {value!r}"


def test_the_sensitive_columns_are_sent_hidden(with_suggester):
    pipe, _, _ = with_suggester
    payload = pipe.store.outbound.entries()[0]["payload"]
    by_header = {c["header"]: c for c in payload["columns"]}

    assert by_header["Bank Acct #"]["sensitivity"] == "bank_account"
    assert all(v.startswith("*") for v in by_header["Bank Acct #"]["sample"])
    assert by_header["SSN"]["sensitivity"] == "government_id"


def test_the_suggester_itself_only_ever_sees_the_masked_sample(with_suggester):
    """The log and the suggester are given the same object, so a clean log
    cannot hide a dirty call."""
    pipe, suggester, _ = with_suggester
    assert suggester.received is not None
    assert not looks_sensitive(json.dumps(suggester.received))
    assert set(suggester.received) == {
        "file_id",
        "original_name",
        "row_count",
        "sample_rows",
        "columns",
    }


def test_the_whole_file_is_never_sent(with_suggester):
    pipe, _, record = with_suggester
    payload = pipe.store.outbound.entries()[0]["payload"]
    rows_sent = sum(len(c["sample"]) for c in payload["columns"])
    assert rows_sent < record.row_count * len(record.columns)


def test_the_outbound_log_refuses_a_payload_that_still_has_a_secret(pipeline, messy_file):
    """A bug in the hiding rule has to fail loudly, not leak quietly."""
    with pytest.raises(ValueError) as error:
        pipeline.store.outbound.record(
            messy_file.file_id,
            "some-service",
            {"columns": [{"header": "Bank Acct #", "sample": ["491820374651"]}]},
        )
    assert "Refused to send" in str(error.value)
    assert pipeline.store.outbound.entries() == []


def test_a_clean_file_sends_only_its_own_columns(workspace):
    suggester = RecordingSuggester()
    pipe = ConversionPipeline(workspace=workspace, suggester=suggester)
    record = pipe.ingest(SAMPLES / "clean_payroll.xlsx", USER, "TEST-01")
    pipe.match(record.file_id, actor=USER)

    payload = pipe.store.outbound.entries()[0]["payload"]
    assert [c["header"] for c in payload["columns"]] == record.columns
