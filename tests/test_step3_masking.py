"""Step 3 — the hiding rule for bank and ID numbers (NFR-01).

Expected evidence from the plan: upload the CSV with fake bank numbers, and
only the last four digits appear on the screen and in the outbound log.
"""

from __future__ import annotations

import csv

import pytest

from conftest import SAMPLES, USER
from payroll_conversion.masking import (
    classify_column,
    classify_header,
    contains_unmasked_secret,
    looks_sensitive,
    mask_value,
)
from payroll_conversion.models import Sensitivity, new_id


@pytest.mark.parametrize(
    "header,expected",
    [
        ("Bank Acct #", Sensitivity.BANK_ACCOUNT),
        ("bank_account_number", Sensitivity.BANK_ACCOUNT),
        ("IBAN", Sensitivity.BANK_ACCOUNT),
        ("Routing", Sensitivity.BANK_ACCOUNT),
        ("SSN", Sensitivity.GOVERNMENT_ID),
        ("Social Security Number", Sensitivity.GOVERNMENT_ID),
        ("National ID", Sensitivity.GOVERNMENT_ID),
        ("Last Name", Sensitivity.NONE),
        ("Annual Salary", Sensitivity.NONE),
        ("Cost Center", Sensitivity.NONE),
    ],
)
def test_headers_are_classified(header, expected):
    assert classify_header(header) is expected


@pytest.mark.parametrize(
    "value,expected",
    [
        ("123456789012", True),
        ("123-45-6789", True),
        ("GB82WEST12345698765432", True),
        ("1999", False),
        ("33101", False),
        ("Okafor", False),
        ("", False),
        ("85000.00", False),
    ],
)
def test_values_are_recognized(value, expected):
    assert looks_sensitive(value) is expected


def test_mask_keeps_only_the_last_four_digits():
    assert mask_value("123456789012") == "********9012"
    assert mask_value("123-45-6789") == "*****6789"
    assert mask_value("12") == "**"


def test_a_column_with_an_uninformative_header_is_caught_by_its_values():
    """Real exports arrive with headers like "Field 7"; a header-only rule leaks those."""
    values = ["491820374651", "118273645019", "774619283746"]
    assert classify_column("Field 7", values) is Sensitivity.BANK_ACCOUNT


def test_an_ordinary_column_is_not_hidden_by_mistake():
    assert classify_column("Cost Center", ["CC-1100", "CC-1200"]) is Sensitivity.NONE
    assert classify_column("Annual Salary", ["85000.00", "92000.00"]) is Sensitivity.NONE


def test_only_the_last_four_digits_leave_the_document_store(pipeline, messy_file):
    sample = pipeline.sample(messy_file.file_id, actor=USER)
    hidden = {c["header"]: c for c in sample["columns"] if c["sensitivity"] != "none"}

    assert "Bank Acct #" in hidden
    assert "SSN" in hidden

    with open(SAMPLES / "messy_legacy_export.csv", newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    real_first_account = rows[0]["Bank Acct #"]

    shown = hidden["Bank Acct #"]["sample"][0]
    assert shown.endswith(real_first_account[-4:])
    assert shown.startswith("*")
    assert real_first_account not in shown


def test_no_sample_value_anywhere_is_a_full_account_number(pipeline, messy_file):
    sample = pipeline.sample(messy_file.file_id, actor=USER)
    for column in sample["columns"]:
        for value in column["sample"]:
            assert not looks_sensitive(value), f"{column['header']} leaked {value!r}"


def test_the_sample_never_exceeds_ten_rows(pipeline, messy_file):
    sample = pipeline.sample(messy_file.file_id, actor=USER)
    assert messy_file.row_count > 10
    for column in sample["columns"]:
        assert len(column["sample"]) <= 10


def test_the_unnamed_account_column_is_hidden_end_to_end(pipeline):
    record = pipeline.ingest(SAMPLES / "unnamed_columns.csv", USER, "TEST-01")
    sample = pipeline.sample(record.file_id, actor=USER)
    by_header = {c["header"]: c for c in sample["columns"]}

    assert by_header["Field 7"]["sensitivity"] == "bank_account"
    assert by_header["Field 2"]["sensitivity"] == "none"
    assert all(v.startswith("*") for v in by_header["Field 7"]["sample"])


def test_the_guard_catches_an_unmasked_value_in_free_text():
    assert contains_unmasked_secret("account 491820374651 on file") is True
    assert contains_unmasked_secret("account ********4651 on file") is False


def test_generated_ids_are_not_mistaken_for_sensitive_numbers(monkeypatch):
    class NumericUUID:
        hex = "123456789012"

    monkeypatch.setattr("payroll_conversion.models.uuid.uuid4", lambda: NumericUUID())

    assert not contains_unmasked_secret(new_id("file"))
    assert not contains_unmasked_secret(new_id("match"))
