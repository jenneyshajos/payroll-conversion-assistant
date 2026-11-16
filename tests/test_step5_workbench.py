"""Step 5 — Human Review Workbench and the status rules (NFR-04).

Expected evidence from the plan: leave one match "suggested", try to approve,
and the approve action is refused with a count of what is still undecided.
"""

from __future__ import annotations

import pytest

from conftest import USER
from payroll_conversion.mapping_store import IllegalTransitionError
from payroll_conversion.models import (
    MatchStatus,
    NotAuthenticatedError,
    ReviewIncompleteError,
)


@pytest.fixture
def matched(pipeline, messy_file):
    pipeline.match(messy_file.file_id, actor=USER)
    return messy_file


def decide_all_but_one(pipeline, file_id):
    """Approve or reject everything except the last match, which stays suggested."""
    matches = pipeline.matches(file_id)
    for match in matches[:-1]:
        if match.is_unmatched:
            pipeline.reject_match(file_id, match.match_id, USER)
        else:
            pipeline.approve_match(file_id, match.match_id, USER)
    return matches[-1]


def test_approval_is_refused_while_one_match_is_undecided(pipeline, matched):
    left_over = decide_all_but_one(pipeline, matched.file_id)

    with pytest.raises(ReviewIncompleteError) as error:
        pipeline.approve_mapping(matched.file_id, USER)

    message = str(error.value)
    assert "1 match" in message
    assert left_over.target_field in message
    assert pipeline.gate.approval_record(matched.file_id) is None


def test_the_count_of_undecided_matches_is_reported(pipeline, matched):
    assert pipeline.can_approve(matched.file_id) is False
    counts = pipeline.counts(matched.file_id)
    assert counts["suggested"] == counts["total"]

    decide_all_but_one(pipeline, matched.file_id)
    assert pipeline.counts(matched.file_id)["suggested"] == 1


def test_a_status_change_records_who_and_when(pipeline, matched):
    match = pipeline.matches(matched.file_id)[0]
    updated = pipeline.approve_match(matched.file_id, match.match_id, USER)

    assert updated.status is MatchStatus.APPROVED
    assert updated.changed_by == USER
    assert updated.changed_at


def test_a_status_change_with_no_signed_in_user_is_rejected(pipeline, matched):
    match = pipeline.matches(matched.file_id)[0]

    with pytest.raises(NotAuthenticatedError):
        pipeline.approve_match(matched.file_id, match.match_id, "")

    assert pipeline.matches(matched.file_id)[0].status is MatchStatus.SUGGESTED
    refused = [
        e for e in pipeline.store.audit.entries() if e["action"] == "status_change_refused"
    ]
    assert len(refused) == 1


def test_a_decided_match_cannot_be_decided_again(pipeline, matched):
    match = pipeline.matches(matched.file_id)[0]
    pipeline.approve_match(matched.file_id, match.match_id, USER)

    with pytest.raises(IllegalTransitionError):
        pipeline.reject_match(matched.file_id, match.match_id, USER)


def test_a_correction_keeps_the_original_suggestion_on_the_record(pipeline, matched):
    match = next(m for m in pipeline.matches(matched.file_id) if m.target_field == "Cost Center")
    original_column = match.source_column
    assert original_column == "Dept Code"

    corrected = pipeline.approve_match(
        matched.file_id, match.match_id, USER, source_column="Legacy Union Code"
    )

    assert corrected.source_column == "Legacy Union Code"
    assert corrected.status is MatchStatus.APPROVED
    assert corrected.changed_by == USER
    assert "corrected by" in corrected.reason
    assert original_column in corrected.reason
    assert "Original suggestion" in corrected.reason


def test_an_unmatched_field_can_be_corrected_to_a_real_column(pipeline, matched):
    match = next(m for m in pipeline.matches(matched.file_id) if m.target_field == "Work Email")
    assert match.is_unmatched

    corrected = pipeline.approve_match(
        matched.file_id, match.match_id, USER, source_column="Contact"
    )
    assert corrected.source_column == "Contact"
    assert "no match found" in corrected.reason


def test_decisions_survive_being_reloaded(pipeline, matched, workspace):
    from payroll_conversion.pipeline import ConversionPipeline

    match = pipeline.matches(matched.file_id)[0]
    pipeline.approve_match(matched.file_id, match.match_id, USER)

    reopened = ConversionPipeline(workspace=workspace)
    reloaded = next(
        m for m in reopened.matches(matched.file_id) if m.match_id == match.match_id
    )
    assert reloaded.status is MatchStatus.APPROVED
    assert reloaded.changed_by == USER


def test_approval_succeeds_once_every_match_is_decided(pipeline, matched):
    for match in pipeline.matches(matched.file_id):
        if match.is_unmatched:
            pipeline.reject_match(matched.file_id, match.match_id, USER)
        else:
            pipeline.approve_match(matched.file_id, match.match_id, USER)

    assert pipeline.can_approve(matched.file_id) is True
    record = pipeline.approve_mapping(matched.file_id, USER)
    assert record.approver == USER
    assert record.approved_count + record.rejected_count == len(pipeline.fields)
