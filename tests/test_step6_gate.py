"""Step 6 — the Approval Gate (FR-04, NFR-08).

Expected evidence from the plan: a release with no approval record is blocked
every time, and the attempt appears in the log. This is the highest-priority
test in the project; if it passes nothing else in the design holds.
"""

from __future__ import annotations

import inspect

import pytest

from conftest import USER
from payroll_conversion import approval as approval_module
from payroll_conversion.models import ApprovalRequiredError, FileState, MatchStatus


@pytest.fixture
def reviewed(pipeline, messy_file):
    """A file with every match decided, but not yet approved."""
    pipeline.match(messy_file.file_id, actor=USER)
    for match in pipeline.matches(messy_file.file_id):
        if match.is_unmatched:
            pipeline.reject_match(messy_file.file_id, match.match_id, USER)
        else:
            pipeline.approve_match(messy_file.file_id, match.match_id, USER)
    return messy_file


def test_release_is_blocked_without_an_approval_record(pipeline, reviewed):
    assert pipeline.gate.approval_record(reviewed.file_id) is None

    with pytest.raises(ApprovalRequiredError):
        pipeline.release(reviewed.file_id, requested_by=USER)


def test_release_is_blocked_every_single_time(pipeline, reviewed):
    """Not once. The plan says "blocked every time", so the test tries repeatedly."""
    for _ in range(5):
        with pytest.raises(ApprovalRequiredError):
            pipeline.release(reviewed.file_id, requested_by=USER)

    assert len(pipeline.gate.blocked_attempts()) == 5


def test_every_blocked_attempt_appears_in_the_log(pipeline, reviewed):
    with pytest.raises(ApprovalRequiredError):
        pipeline.release(reviewed.file_id, requested_by="project.lead@epiuse.test")

    blocked = pipeline.gate.blocked_attempts()
    assert len(blocked) == 1
    assert blocked[0]["actor"] == "project.lead@epiuse.test"
    assert blocked[0]["file_id"] == reviewed.file_id
    assert blocked[0]["outcome"] == "blocked"


def test_release_is_blocked_for_a_file_that_was_only_matched(pipeline, messy_file):
    pipeline.match(messy_file.file_id, actor=USER)
    with pytest.raises(ApprovalRequiredError):
        pipeline.release(messy_file.file_id)


def test_the_gate_has_no_override_parameter():
    """NFR-08 says the Gate has no override. A test that reads the signature is
    the only way to keep a future "force=True" from being added quietly."""
    signature = inspect.signature(approval_module.ApprovalGate.release)
    assert set(signature.parameters) == {"self", "file_id", "requested_by"}

    source = inspect.getsource(approval_module.ApprovalGate)
    for word in ("force", "override", "skip_approval", "bypass"):
        assert word not in source.lower(), f"the Gate mentions {word!r}"


def test_release_works_once_a_person_approves(pipeline, reviewed):
    pipeline.approve_mapping(reviewed.file_id, USER)
    released = pipeline.release(reviewed.file_id, requested_by=USER)

    assert released["approved_by"] == USER
    assert released["matches"]
    assert all(item["status"] == "approved" for item in released["matches"])


def test_a_rejected_match_is_not_released(pipeline, reviewed):
    rejected = [m for m in pipeline.matches(reviewed.file_id) if m.status is MatchStatus.REJECTED]
    assert rejected, "the messy export should leave at least one field with no column"

    pipeline.approve_mapping(reviewed.file_id, USER)
    released = pipeline.release(reviewed.file_id, requested_by=USER)

    released_fields = {item["target_field"] for item in released["matches"]}
    for match in rejected:
        assert match.target_field not in released_fields


def test_approval_moves_the_file_to_approved(pipeline, reviewed):
    pipeline.approve_mapping(reviewed.file_id, USER)
    assert pipeline.store.load_record(reviewed.file_id).state is FileState.APPROVED


def test_the_approval_record_names_a_person_and_a_time(pipeline, reviewed):
    record = pipeline.approve_mapping(reviewed.file_id, USER)
    assert record.approver == USER
    assert record.approved_at
    assert record.approved_count > 0


def test_nothing_in_the_prototype_loads_a_payroll_system(pipeline, reviewed):
    """NFR-08: the tool prepares, people decide. The released mapping is a
    description of a mapping and nothing more; it is not a load instruction."""
    pipeline.approve_mapping(reviewed.file_id, USER)
    released = pipeline.release(reviewed.file_id, requested_by=USER)

    assert set(released) == {
        "file_id",
        "original_name",
        "client_project",
        "source_sha256",
        "released_at",
        "approved_by",
        "approved_at",
        "matches",
    }
