"""Step 4 — Column Matching Service (FR-02).

Expected evidence from the plan: every template field has a record, and
unmatched ones say "no match found". No field is ever left blank.
"""

from __future__ import annotations

from conftest import USER, RecordingSuggester
from payroll_conversion.matcher import MATCH_THRESHOLD
from payroll_conversion.models import FileState, MatchStatus
from payroll_conversion.pipeline import ConversionPipeline


def test_every_template_field_gets_exactly_one_record(pipeline, messy_file):
    matches = pipeline.match(messy_file.file_id, actor=USER)
    field_names = [f.name for f in pipeline.fields]

    assert len(matches) == len(field_names)
    assert [m.target_field for m in matches] == field_names


def test_no_field_is_left_blank(pipeline, messy_file):
    for match in pipeline.match(messy_file.file_id, actor=USER):
        assert match.reason.strip(), f"{match.target_field} has no reason"
        if match.is_unmatched:
            assert "no match found" in match.reason


def test_every_suggestion_starts_as_suggested(pipeline, messy_file):
    matches = pipeline.match(messy_file.file_id, actor=USER)
    assert all(m.status is MatchStatus.SUGGESTED for m in matches)
    assert all(m.changed_by is None for m in matches)
    assert pipeline.counts(messy_file.file_id)["approved"] == 0


def test_a_client_column_is_never_given_to_two_fields(pipeline, messy_file):
    matches = pipeline.match(messy_file.file_id, actor=USER)
    used = [m.source_column for m in matches if not m.is_unmatched]
    assert len(used) == len(set(used))


def test_obvious_headers_are_placed_correctly(pipeline, messy_file):
    matches = {m.target_field: m for m in pipeline.match(messy_file.file_id, actor=USER)}

    assert matches["Last Name"].source_column == "Emp Surname"
    assert matches["First Name"].source_column == "Given Name"
    assert matches["Employee ID"].source_column == "PERNR"
    assert matches["Bank Account Number"].source_column == "Bank Acct #"
    assert matches["National ID"].source_column == "SSN"


def test_a_file_whose_headers_already_match_is_placed_in_full(pipeline, clean_file):
    matches = pipeline.match(clean_file.file_id, actor=USER)
    assert all(not m.is_unmatched for m in matches)
    assert all(m.confidence >= MATCH_THRESHOLD for m in matches)


def test_a_field_with_nothing_to_match_is_marked_unmatched(pipeline, messy_file):
    """The messy export has no employee email column, only a manager contact."""
    matches = {m.target_field: m for m in pipeline.match(messy_file.file_id, actor=USER)}
    assert matches["Work Email"].is_unmatched
    assert matches["Work Email"].confidence == 0.0


def test_leftover_client_columns_are_simply_not_used(pipeline, messy_file):
    matches = pipeline.match(messy_file.file_id, actor=USER)
    used = {m.source_column for m in matches if not m.is_unmatched}
    leftover = set(messy_file.columns) - used
    assert {"Legacy Union Code", "Badge Colour", "Locker No."} <= leftover


def test_matching_moves_the_file_to_under_review(pipeline, messy_file):
    pipeline.match(messy_file.file_id, actor=USER)
    assert pipeline.store.load_record(messy_file.file_id).state is FileState.UNDER_REVIEW


def test_every_reason_names_what_it_is_talking_about(pipeline, messy_file):
    """A reason a data miner cannot act on is the same as no reason at all."""
    for match in pipeline.match(messy_file.file_id, actor=USER):
        assert len(match.reason) > 15
        if match.is_unmatched:
            assert "no match found" in match.reason
        else:
            assert match.source_column in match.reason
            assert match.reason.rstrip().endswith((".", "%."))


# ----------------------------------------------------- the optional AI path


def test_an_ai_suggestion_for_a_column_that_does_not_exist_is_dropped(workspace, messy_file):
    """A suggester can name a column that is not in the file. It is not passed through."""
    suggester = RecordingSuggester({"Job Title": "A Column That Is Not There"})
    pipe = ConversionPipeline(workspace=workspace, suggester=suggester)
    matches = {m.target_field: m for m in pipe.match(messy_file.file_id, actor=USER)}
    assert matches["Job Title"].source_column != "A Column That Is Not There"


def test_an_ai_suggestion_for_a_real_column_is_used_and_labelled(workspace, messy_file):
    suggester = RecordingSuggester({"Hire Date": "Reference Date"})
    pipe = ConversionPipeline(workspace=workspace, suggester=suggester)
    matches = {m.target_field: m for m in pipe.match(messy_file.file_id, actor=USER)}

    assert matches["Hire Date"].source_column == "Reference Date"
    assert "AI suggested" in matches["Hire Date"].reason
    assert matches["Hire Date"].status is MatchStatus.SUGGESTED


def test_a_failing_ai_service_does_not_fail_the_run(workspace, messy_file):
    """Section 7.3: if the service is slow or down, name matching carries the run."""
    suggester = RecordingSuggester(fail=TimeoutError("no response in 30 seconds"))
    pipe = ConversionPipeline(workspace=workspace, suggester=suggester)

    matches = pipe.match(messy_file.file_id, actor=USER)
    assert len(matches) == len(pipe.fields)
    assert any(not m.is_unmatched for m in matches)

    degraded = [e for e in pipe.store.audit.entries() if e["outcome"] == "degraded"]
    assert len(degraded) == 1
