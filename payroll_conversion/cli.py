"""Command-line front end, and the terminal half of Component 5.

Every command takes `--user`, because there is no anonymous write anywhere in
the prototype. Commands:

    ingest    accept a client file and report what was found
    match     suggest one column per template field
    review    walk the matches and approve, correct, or reject each one
    status    show where a file stands
    approve   write the approval record, if every match has been decided
    release   ask the Gate for the approved mapping
    demo      run the whole path end to end on the sample files
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .models import (
    ConversionError,
    Match,
    MatchStatus,
)
from .pipeline import DEFAULT_WORKSPACE, ConversionPipeline

RULE = "=" * 68


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="payroll-conversion",
        description="Epiuse legacy payroll data conversion prototype (CEN4010).",
    )
    parser.add_argument(
        "--workspace",
        default=str(DEFAULT_WORKSPACE),
        help="Where stored files, mappings, and logs live (default: .workspace).",
    )
    parser.add_argument("--user", help="Signed-in Epiuse user. Required for any write.")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="Accept a client file.")
    ingest.add_argument("path")
    ingest.add_argument("--project", default="DEMO-PROJECT", help="Client project code.")

    match = sub.add_parser("match", help="Suggest one column per template field.")
    match.add_argument("file_id")

    review = sub.add_parser("review", help="Approve, correct, or reject each match.")
    review.add_argument("file_id")

    status = sub.add_parser("status", help="Show where a file stands.")
    status.add_argument("file_id", nargs="?")

    approve = sub.add_parser("approve", help="Write the approval record.")
    approve.add_argument("file_id")

    release = sub.add_parser("release", help="Ask the Gate for the approved mapping.")
    release.add_argument("file_id")
    release.add_argument("--out", help="Write the released mapping to this JSON file.")

    demo = sub.add_parser("demo", help="Run the whole path on the sample files.")
    demo.add_argument(
        "--auto-approve",
        action="store_true",
        help="Approve every suggested match without asking. For the recorded demo only.",
    )
    return parser


# ----------------------------------------------------------------- printing


def print_file_record(record) -> None:
    print(f"\n  File ID      {record.file_id}")
    print(f"  Name         {record.original_name}")
    print(f"  Type         {record.file_type}")
    print(f"  Project      {record.client_project}")
    print(f"  Uploaded by  {record.uploaded_by} at {record.uploaded_at}")
    print(f"  Rows         {record.row_count}")
    print(f"  Columns      {len(record.columns)}")
    for name in record.columns:
        print(f"                 - {name}")
    print(f"  State        {record.state.value}")
    print(f"  SHA-256      {record.sha256[:16]}...")


def print_match(index: int, total: int, match: Match, sample: Optional[List[str]]) -> None:
    print(f"\n  [{index}/{total}]  {match.target_field}")
    if match.is_unmatched:
        print("    Suggested column: (no match found)")
    else:
        print(f"    Suggested column: {match.source_column}   (confidence {match.confidence:.0%})")
    print(f"    Why: {match.reason}")
    if sample:
        shown = ", ".join(str(v) for v in sample[:4] if str(v) != "")
        if shown:
            print(f"    Sample: {shown}")
    print(f"    Status: {match.status.value}")


def print_counts(counts: dict) -> None:
    print(
        f"  {counts['approved']} approved, {counts['rejected']} rejected, "
        f"{counts['suggested']} still undecided, {counts['unmatched']} unmatched "
        f"of {counts['total']} template fields."
    )


# ----------------------------------------------------------------- commands


def cmd_ingest(pipeline: ConversionPipeline, args) -> int:
    record = pipeline.ingest(args.path, args.user, args.project)
    print(f"\n{RULE}\n  Accepted: {record.original_name}\n{RULE}")
    print_file_record(record)
    print(f"\n  Next: payroll-conversion --user {args.user} match {record.file_id}\n")
    return 0


def cmd_match(pipeline: ConversionPipeline, args) -> int:
    matches = pipeline.match(args.file_id, actor=args.user)
    samples = pipeline.column_samples(args.file_id, actor=args.user)
    print(f"\n{RULE}\n  Suggested mapping for {args.file_id}\n{RULE}")
    for index, match in enumerate(matches, start=1):
        print_match(index, len(matches), match, samples.get(match.source_column or ""))
    print(f"\n{RULE}")
    print_counts(pipeline.counts(args.file_id))
    print("  Every match is 'suggested'. None of them can be used yet.")
    print(f"\n  Next: payroll-conversion --user {args.user} review {args.file_id}\n")
    return 0


def cmd_review(pipeline: ConversionPipeline, args) -> int:
    """Component 5 in the terminal. One match at a time, a person decides each."""
    samples = pipeline.column_samples(args.file_id, actor=args.user)
    headers = list(samples.keys())
    matches = pipeline.matches(args.file_id)
    undecided = [m for m in matches if m.status is MatchStatus.SUGGESTED]

    if not undecided:
        print("\n  Every match has already been decided.")
        print_counts(pipeline.counts(args.file_id))
        return 0

    print(f"\n{RULE}\n  Review — {len(undecided)} match(es) to decide\n{RULE}")
    print("  a = approve as suggested   c = correct the column   r = reject   q = stop\n")

    for index, match in enumerate(undecided, start=1):
        print_match(index, len(undecided), match, samples.get(match.source_column or ""))
        while True:
            choice = input("    Decision [a/c/r/q]: ").strip().lower()
            if choice == "q":
                print("\n  Stopped. Nothing further was changed.")
                print_counts(pipeline.counts(args.file_id))
                return 0
            if choice == "a":
                if match.is_unmatched:
                    print("    An unmatched field has no column to approve. Correct it or reject it.")
                    continue
                pipeline.approve_match(args.file_id, match.match_id, args.user)
                print("    Approved.")
                break
            if choice == "r":
                pipeline.reject_match(args.file_id, match.match_id, args.user)
                print("    Rejected.")
                break
            if choice == "c":
                for number, header in enumerate(headers, start=1):
                    print(f"      {number:>2}. {header}")
                raw = input("    Which column number? ").strip()
                if not raw.isdigit() or not (1 <= int(raw) <= len(headers)):
                    print("    Not a column number on the list.")
                    continue
                chosen = headers[int(raw) - 1]
                pipeline.approve_match(args.file_id, match.match_id, args.user, source_column=chosen)
                print(f"    Corrected to '{chosen}' and approved.")
                break
            print("    Enter a, c, r, or q.")

    print(f"\n{RULE}")
    print_counts(pipeline.counts(args.file_id))
    if pipeline.can_approve(args.file_id):
        print(f"\n  Next: payroll-conversion --user {args.user} approve {args.file_id}\n")
    return 0


def cmd_status(pipeline: ConversionPipeline, args) -> int:
    if not args.file_id:
        records = pipeline.files()
        if not records:
            print("\n  No files have been ingested into this workspace yet.\n")
            return 0
        print(f"\n{RULE}\n  Files in this workspace\n{RULE}")
        for record in records:
            counts = pipeline.counts(record.file_id)
            print(
                f"  {record.file_id}  {record.original_name:<34} "
                f"{record.state.value:<13} {counts['approved']}/{counts['total']} approved"
            )
        print()
        return 0

    record = pipeline.store.load_record(args.file_id, actor=args.user)
    print(f"\n{RULE}\n  {record.original_name}\n{RULE}")
    print_file_record(record)
    print()
    print_counts(pipeline.counts(args.file_id))
    approval = pipeline.gate.approval_record(args.file_id)
    if approval:
        print(f"  Approved by {approval.approver} at {approval.approved_at}.")
    else:
        print("  No approval record. The Gate will block any release.")
    print()
    return 0


def cmd_approve(pipeline: ConversionPipeline, args) -> int:
    record = pipeline.approve_mapping(args.file_id, args.user)
    print(f"\n{RULE}\n  Approval recorded\n{RULE}")
    print(f"  File      {record.file_id}")
    print(f"  Approver  {record.approver}")
    print(f"  At        {record.approved_at}")
    print(
        f"  Counts    {record.approved_count} approved, {record.rejected_count} rejected, "
        f"{record.unmatched_count} unmatched"
    )
    print(f"\n  Next: payroll-conversion --user {args.user} release {args.file_id}\n")
    return 0


def cmd_release(pipeline: ConversionPipeline, args) -> int:
    released = pipeline.release(args.file_id, requested_by=args.user)
    print(f"\n{RULE}\n  Mapping released\n{RULE}")
    print(f"  Approved by {released['approved_by']} at {released['approved_at']}")
    print(f"  Source file {released['original_name']}  (sha256 {released['source_sha256'][:16]}...)")
    print(f"\n  {'Template field':<24}{'Client column':<28}Decided by")
    print(f"  {'-' * 62}")
    for item in released["matches"]:
        print(
            f"  {item['target_field']:<24}{(item['source_column'] or '—'):<28}{item['changed_by']}"
        )
    if args.out:
        Path(args.out).write_text(json.dumps(released, indent=2), encoding="utf-8")
        print(f"\n  Written to {args.out}")
    print()
    return 0


def cmd_demo(pipeline: ConversionPipeline, args) -> int:
    """The runnable demonstration: normal path, then the exception paths."""
    from .demo import run_demo

    return run_demo(pipeline, args.user or "demo.user@epiuse.com", auto_approve=args.auto_approve)


COMMANDS = {
    "ingest": cmd_ingest,
    "match": cmd_match,
    "review": cmd_review,
    "status": cmd_status,
    "approve": cmd_approve,
    "release": cmd_release,
    "demo": cmd_demo,
}

WRITE_COMMANDS = {"ingest", "match", "review", "approve"}


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command in WRITE_COMMANDS and not args.user:
        print(
            f"\n  '{args.command}' changes stored data, so it needs a signed-in user.\n"
            f"  Add --user your.name@epiuse.com\n",
            file=sys.stderr,
        )
        return 2

    pipeline = ConversionPipeline(workspace=args.workspace)
    try:
        return COMMANDS[args.command](pipeline, args)
    except ConversionError as error:
        print(f"\n  Refused: {error}\n", file=sys.stderr)
        return 1
    except (FileNotFoundError, KeyError) as error:
        print(f"\n  Not found: {error}\n", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n  Stopped.\n", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
