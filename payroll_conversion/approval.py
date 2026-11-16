"""Component 6 — Approval Log and Gate.

The Gate is the control the whole design rests on (FR-04, NFR-08): a mapping is
released only when an approval record exists for that file. There is no
override parameter, no force flag, and no admin path around it. Every blocked
attempt is written to the audit log for the project lead.

`approve` is the only way to create an approval record, and it refuses while
any match is still `suggested` (NFR-04).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .document_store import DocumentStore
from .mapping_store import MappingStore
from .models import (
    ApprovalRecord,
    ApprovalRequiredError,
    FileState,
    MatchStatus,
    NotAuthenticatedError,
    ReviewIncompleteError,
    utc_now,
)


class ApprovalGate:
    def __init__(self, store: DocumentStore, mappings: MappingStore):
        self.store = store
        self.mappings = mappings

    def path(self, file_id: str) -> Path:
        return self.store.file_dir(file_id) / "approval.json"

    # ------------------------------------------------------------- approval

    def approve(self, file_id: str, actor: Optional[str]) -> ApprovalRecord:
        if not actor:
            self.store.audit.record(
                "approval_refused", None, file_id, detail="no signed-in user", outcome="refused"
            )
            raise NotAuthenticatedError("Approval requires a signed-in Epiuse user.")

        undecided = self.mappings.undecided(file_id)
        if undecided:
            names = ", ".join(m.target_field for m in undecided[:5])
            more = "" if len(undecided) <= 5 else f", and {len(undecided) - 5} more"
            self.store.audit.record(
                "approval_refused",
                actor,
                file_id,
                detail=f"{len(undecided)} matches still suggested",
                outcome="refused",
            )
            raise ReviewIncompleteError(
                f"{len(undecided)} match(es) are still undecided: {names}{more}. "
                f"Decide every match before approving."
            )

        counts = self.mappings.counts(file_id)
        record = ApprovalRecord(
            file_id=file_id,
            approver=actor,
            approved_at=utc_now(),
            approved_count=counts["approved"],
            rejected_count=counts["rejected"],
            unmatched_count=counts["unmatched"],
        )
        path = self.path(file_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record.to_dict(), indent=2), encoding="utf-8")

        file_record = self.store.load_record(file_id, actor=actor)
        file_record.state = FileState.APPROVED
        self.store.save_record(file_record, actor=actor)

        self.store.audit.record(
            "approval_recorded",
            actor,
            file_id,
            detail=f"{record.approved_count} approved, {record.rejected_count} rejected",
        )
        return record

    def approval_record(self, file_id: str) -> Optional[ApprovalRecord]:
        path = self.path(file_id)
        if not path.exists():
            return None
        return ApprovalRecord.from_dict(json.loads(path.read_text(encoding="utf-8")))

    # ----------------------------------------------------------------- gate

    def release(self, file_id: str, requested_by: Optional[str] = None) -> Dict[str, Any]:
        """Hand out the approved mapping, or refuse.

        This is what a downstream component (Validation, Export) would call. It
        is the single door out of the prototype, and it has no key.
        """
        record = self.approval_record(file_id)
        if record is None:
            self.store.audit.record(
                "release_blocked",
                requested_by,
                file_id,
                detail="no approval record exists",
                outcome="blocked",
            )
            raise ApprovalRequiredError(
                f"Release blocked: no approval record exists for {file_id}. "
                f"A data miner must approve the mapping first."
            )

        approved = [
            m for m in self.mappings.load(file_id) if m.status is MatchStatus.APPROVED
        ]
        file_record = self.store.load_record(file_id, actor=requested_by)
        self.store.audit.record(
            "release_granted",
            requested_by,
            file_id,
            detail=f"{len(approved)} approved matches released",
        )
        return {
            "file_id": file_id,
            "original_name": file_record.original_name,
            "client_project": file_record.client_project,
            "source_sha256": file_record.sha256,
            "released_at": utc_now(),
            "approved_by": record.approver,
            "approved_at": record.approved_at,
            "matches": [
                {
                    "target_field": m.target_field,
                    "source_column": m.source_column,
                    "reason": m.reason,
                    "status": m.status.value,
                    "changed_by": m.changed_by,
                    "changed_at": m.changed_at,
                }
                for m in approved
            ],
        }

    def blocked_attempts(self) -> List[Dict[str, Any]]:
        return [e for e in self.store.audit.entries() if e["action"] == "release_blocked"]
