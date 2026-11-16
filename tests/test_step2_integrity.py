"""Step 2 — the stored original is never edited (NFR-03).

Expected evidence from the plan: compare the stored file to the uploaded file
after a review, and the two are identical. This file also covers the second
half of traceability, that every match points back to a source column and the
file it came from.
"""

from __future__ import annotations

from conftest import SAMPLES, USER
from payroll_conversion.document_store import sha256_of


def test_the_stored_copy_matches_the_uploaded_file(pipeline, messy_file):
    stored = pipeline.store.original_path(messy_file.file_id)
    assert sha256_of(stored) == sha256_of(SAMPLES / "messy_legacy_export.csv")
    assert messy_file.sha256 == sha256_of(stored)


def test_the_original_is_unchanged_after_a_whole_review(pipeline, messy_file):
    before = sha256_of(pipeline.store.original_path(messy_file.file_id))

    pipeline.match(messy_file.file_id, actor=USER)
    for match in pipeline.matches(messy_file.file_id):
        if match.is_unmatched:
            pipeline.reject_match(messy_file.file_id, match.match_id, USER)
        else:
            pipeline.approve_match(messy_file.file_id, match.match_id, USER)
    pipeline.approve_mapping(messy_file.file_id, USER)
    pipeline.release(messy_file.file_id, requested_by=USER)

    after = sha256_of(pipeline.store.original_path(messy_file.file_id))
    assert before == after
    assert pipeline.store.verify_integrity(messy_file.file_id, actor=USER) is True


def test_the_original_is_marked_read_only(pipeline, messy_file):
    stored = pipeline.store.original_path(messy_file.file_id)
    mode = stored.stat().st_mode & 0o777
    assert mode & 0o200 == 0, "the stored original should not be writable"


def test_tampering_is_detected_and_logged(pipeline, messy_file):
    """The permission bits do not stop a privileged process, so the hash has to.

    This is the control the NFR-03 claim actually rests on.
    """
    stored = pipeline.store.original_path(messy_file.file_id)
    stored.chmod(0o600)
    with open(stored, "a", encoding="utf-8") as handle:
        handle.write("extra,row,that,was,not,there\n")

    assert pipeline.store.verify_integrity(messy_file.file_id, actor=USER) is False
    tampered = [e for e in pipeline.store.audit.entries() if e["outcome"] == "tampered"]
    assert len(tampered) == 1
    assert messy_file.file_id == tampered[0]["file_id"]


def test_every_match_carries_its_file_and_source_column(pipeline, messy_file):
    matches = pipeline.match(messy_file.file_id, actor=USER)
    for match in matches:
        assert match.file_id == messy_file.file_id
        if not match.is_unmatched:
            assert match.source_column in messy_file.columns


def test_a_released_mapping_names_the_file_it_came_from(pipeline, messy_file):
    pipeline.match(messy_file.file_id, actor=USER)
    for match in pipeline.matches(messy_file.file_id):
        if match.is_unmatched:
            pipeline.reject_match(messy_file.file_id, match.match_id, USER)
        else:
            pipeline.approve_match(messy_file.file_id, match.match_id, USER)
    pipeline.approve_mapping(messy_file.file_id, USER)

    released = pipeline.release(messy_file.file_id, requested_by=USER)
    assert released["source_sha256"] == messy_file.sha256
    assert released["original_name"] == "messy_legacy_export.csv"
    assert all(item["source_column"] for item in released["matches"])
