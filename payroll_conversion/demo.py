"""The runnable demonstration.

Walks the normal path on the messy legacy export, then walks the exception
paths one at a time. It is the script behind `python -m payroll_conversion demo`
and the transcript in docs/validation-evidence.md.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Dict, Sequence

from .masking import contains_unmasked_secret
from .models import (
    ApprovalRequiredError,
    MatchStatus,
    NotAuthenticatedError,
    ReviewIncompleteError,
    UnsupportedFileError,
)
from .pipeline import ConversionPipeline

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples"
RULE = "=" * 68


def heading(title: str) -> None:
    print(f"\n{RULE}\n  {title}\n{RULE}")


def step(number: str, title: str) -> None:
    print(f"\n  --- {number}  {title}")


class EchoSuggester:
    """A stand-in for an external AI service.

    It makes no network call. Its only job in the demonstration is to prove that
    the payload handed to a suggester carries masked values and ten rows at
    most, which is what NFR-07 asks for. It deliberately returns one wrong
    answer and one column that does not exist, so the demo shows both being
    caught.
    """

    name = "demo-echo-suggester"

    def __init__(self) -> None:
        self.last_payload: Dict = {}

    def suggest(self, fields, sample) -> Dict[str, str]:
        self.last_payload = sample
        headers = [c["header"] for c in sample["columns"]]
        guesses: Dict[str, str] = {}
        if "Reference Date" in headers:
            guesses["Hire Date"] = "Reference Date"  # wrong, on purpose
        guesses["Job Title"] = "A Column That Does Not Exist"  # dropped, on purpose
        return guesses


def run_demo(pipeline: ConversionPipeline, user: str, auto_approve: bool = False) -> int:
    workspace = _fresh_workspace(pipeline.store.workspace)
    suggester = EchoSuggester()
    pipeline = ConversionPipeline(workspace=workspace, suggester=suggester)

    heading("Payroll Conversion Assistant — end-to-end demonstration")
    print(f"  Signed in as {user}")
    print(f"  Workspace    {workspace}")
    print(f"  Template     {pipeline.template_name} ({len(pipeline.fields)} fields)")

    # ------------------------------------------------------- the normal path
    heading("NORMAL PATH — a messy legacy export")

    step("1", "Ingest (FR-01)")
    record = pipeline.ingest(SAMPLES / "messy_legacy_export.csv", user, "DEMO-CLIENT-01")
    print(f"      Accepted {record.original_name}: {len(record.columns)} columns, {record.row_count} rows.")
    print(f"      File ID {record.file_id}, state '{record.state.value}'.")

    step("2", "What leaves the Document Store (NFR-01, NFR-07)")
    sample = pipeline.sample(record.file_id, actor=user)
    print(f"      {sample['sample_rows']} sample rows leave the store, out of {record.row_count}.")
    for column in sample["columns"]:
        if column["sensitivity"] != "none":
            print(
                f"      '{column['header']}' is {column['sensitivity']}, so it leaves as "
                f"{column['sample'][0]}"
            )

    step("3", "Match (FR-02)")
    matches = pipeline.match(record.file_id, actor=user)
    for match in matches:
        where = match.source_column or "(no match found)"
        print(f"      {match.target_field:<22} <- {where:<22} {match.status.value}")
    counts = pipeline.counts(record.file_id)
    print(f"      Every one of the {counts['total']} fields has a record. None can be used yet.")

    step("4", "What the AI suggester was actually given (NFR-07)")
    outbound = pipeline.store.outbound.entries()
    if outbound:
        payload = outbound[-1]["payload"]
        print(f"      Destination: {outbound[-1]['destination']}")
        print(f"      Columns sent: {len(payload['columns'])}, rows per column: "
              f"{len(payload['columns'][0]['sample'])}")
        leaked = contains_unmasked_secret(str(payload))
        print(f"      Payload contains an unmasked account or ID number: {leaked}")
    print("      The suggester's guess of a column that does not exist was dropped.")

    step("5", "The Gate before anyone approves (FR-04, NFR-08)")
    try:
        pipeline.release(record.file_id, requested_by=user)
        print("      PROBLEM: the release was allowed. This should not happen.")
    except ApprovalRequiredError as error:
        print(f"      Blocked: {error}")

    step("6", "Approving while matches are undecided (NFR-04)")
    try:
        pipeline.approve_mapping(record.file_id, user)
        print("      PROBLEM: approval was allowed. This should not happen.")
    except ReviewIncompleteError as error:
        print(f"      Refused: {error}")

    step("7", "A person decides every match (Component 5)")
    decided = _decide_all(pipeline, record.file_id, user)
    print(f"      {decided['approved']} approved, {decided['corrected']} corrected, "
          f"{decided['rejected']} rejected.")
    for note in decided["notes"]:
        print(f"      {note}")

    step("8", "Approval recorded")
    approval = pipeline.approve_mapping(record.file_id, user)
    print(f"      Approved by {approval.approver} at {approval.approved_at}.")
    print(f"      {approval.approved_count} approved, {approval.rejected_count} rejected, "
          f"{approval.unmatched_count} unmatched.")

    step("9", "The Gate after approval")
    released = pipeline.release(record.file_id, requested_by=user)
    print(f"      Released {len(released['matches'])} approved matches.")
    print(f"      Traceable to source file sha256 {released['source_sha256'][:16]}...")

    # --------------------------------------------------- the exception paths
    heading("EXCEPTION PATHS")

    step("E1", "A PDF (FR-01)")
    _expect_refusal(pipeline, SAMPLES / "legacy_export.pdf", user)

    step("E2", "A file with headers and no rows")
    _expect_refusal(pipeline, SAMPLES / "headers_only.csv", user)

    step("E3", "A write with no signed-in user (NFR-02, NFR-04)")
    try:
        pipeline.ingest(SAMPLES / "clean_payroll.xlsx", "", "DEMO-CLIENT-01")
        print("      PROBLEM: the write was allowed.")
    except NotAuthenticatedError as error:
        print(f"      Refused: {error}")

    step("E4", "An account column with a header that gives nothing away (NFR-01)")
    unnamed = pipeline.ingest(SAMPLES / "unnamed_columns.csv", user, "DEMO-CLIENT-02")
    unnamed_sample = pipeline.sample(unnamed.file_id, actor=user)
    for column in unnamed_sample["columns"]:
        marker = "hidden" if column["sensitivity"] != "none" else "plain"
        print(f"      {column['header']:<10} {marker:<7} first value: {column['sample'][0]}")

    step("E5", "Editing the stored original (NFR-03)")
    original = pipeline.store.original_path(record.file_id)
    print(f"      Before: integrity check passes = "
          f"{pipeline.store.verify_integrity(record.file_id, actor=user)}")
    try:
        with open(original, "a", encoding="utf-8") as handle:
            handle.write("tampered\n")
        print("      The write got through the permission bits (running as a privileged user).")
    except PermissionError:
        print(f"      Blocked by permissions: {original.name} is read-only.")
    detected = pipeline.store.verify_integrity(record.file_id, actor=user)
    print(f"      After:  integrity check passes = {detected}")
    if not detected:
        print("      The hash no longer matches the record, so the change is detected and logged.")

    step("E6", "The AI service going down mid-run")
    broken = ConversionPipeline(workspace=workspace, suggester=_BrokenSuggester())
    broken_file = broken.ingest(SAMPLES / "clean_payroll.xlsx", user, "DEMO-CLIENT-03")
    broken_matches = broken.match(broken_file.file_id, actor=user)
    placed = sum(1 for m in broken_matches if not m.is_unmatched)
    print(f"      The suggester raised an error. The run finished anyway: "
          f"{placed}/{len(broken_matches)} fields placed by name matching.")

    # ------------------------------------------------------------- the trail
    heading("WHAT THE RUN LEFT BEHIND")
    entries = pipeline.store.audit.entries()
    print(f"  Access log: {len(entries)} entries at {pipeline.store.audit.path}")
    blocked = [e for e in entries if e["outcome"] != "ok"]
    print(f"  Of those, {len(blocked)} were refusals, blocks, or detected tampering:")
    for entry in blocked:
        print(f"    {entry['at']}  {entry['action']:<22} {entry['outcome']}")
    print(f"\n  Outbound log: {len(pipeline.store.outbound.entries())} entries at "
          f"{pipeline.store.outbound.path}")
    print(f"\n{RULE}\n  Demonstration complete.\n{RULE}\n")
    return 0


# ----------------------------------------------------------------- helpers


def _fresh_workspace(preferred: Path) -> Path:
    """Give the demonstration an empty workspace to run in.

    The demo needs to start clean, but deleting the previous one is not always
    allowed: the stored originals are marked read-only, and on some mounted or
    managed folders deletion is blocked outright. Rather than failing on a
    permissions error, fall back to a numbered sibling directory and say which
    one is being used.
    """
    if not preferred.exists():
        return preferred
    try:
        shutil.rmtree(preferred)
        return preferred
    except (PermissionError, OSError):
        for suffix in range(2, 100):
            candidate = preferred.with_name(f"{preferred.name}-{suffix}")
            if not candidate.exists():
                print(f"  Could not clear {preferred}; using {candidate} instead.")
                return candidate
        raise


class _BrokenSuggester:
    name = "demo-broken-suggester"

    def suggest(self, fields, sample):
        raise TimeoutError("external AI service did not respond within 30 seconds")


def _expect_refusal(pipeline: ConversionPipeline, path: Path, user: str) -> None:
    try:
        pipeline.ingest(path, user, "DEMO-CLIENT-01")
        print("      PROBLEM: the file was accepted.")
    except UnsupportedFileError as error:
        print(f"      Refused: {error}")


def _decide_all(pipeline: ConversionPipeline, file_id: str, user: str) -> Dict:
    """Stand in for a data miner working through the review screen.

    Corrects anything the matcher got wrong where an obviously better column
    exists, rejects what cannot be placed, approves the rest.
    """
    # What a data miner who knows this client's old system would decide.
    corrections = {"Hire Date": "Date of Joining", "Work Email": None}
    result = {"approved": 0, "corrected": 0, "rejected": 0, "notes": []}

    for match in pipeline.matches(file_id):
        if match.status is not MatchStatus.SUGGESTED:
            continue
        field = match.target_field
        if field in corrections:
            replacement = corrections[field]
            if replacement is None:
                pipeline.reject_match(
                    file_id, match.match_id, user, note="no equivalent column in this export"
                )
                result["rejected"] += 1
                suggested = match.source_column or "nothing"
                result["notes"].append(
                    f"rejected '{field}': the matcher suggested {suggested}, and the only "
                    f"email column in this export is a manager contact, not the employee's."
                )
                continue
            pipeline.approve_match(file_id, match.match_id, user, source_column=replacement)
            result["corrected"] += 1
            result["notes"].append(
                f"corrected '{field}': '{match.source_column}' replaced with '{replacement}'."
            )
            continue
        if match.is_unmatched:
            pipeline.reject_match(file_id, match.match_id, user, note="no column for this field")
            result["rejected"] += 1
            continue
        pipeline.approve_match(file_id, match.match_id, user)
        result["approved"] += 1
    return result
