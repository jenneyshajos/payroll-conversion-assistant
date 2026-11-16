"""Component 4 — Mapping Store.

Holds every match with its status and its link back to the source column.

The one rule this component exists to enforce (NFR-04): a status moves only
from `suggested` to `approved` or `rejected`, only through a signed-in person,
and every change records who made it and when. The matcher writes suggestions;
it cannot approve them.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from .document_store import DocumentStore
from .models import (
    Match,
    MatchStatus,
    NotAuthenticatedError,
    utc_now,
)

ALLOWED_TRANSITIONS: Dict[MatchStatus, set] = {
    MatchStatus.SUGGESTED: {MatchStatus.APPROVED, MatchStatus.REJECTED},
    MatchStatus.APPROVED: set(),
    MatchStatus.REJECTED: set(),
}
"""Once decided, a match is final for this run. Re-deciding would quietly
discard the record of what the reviewer first said, which NFR-03 relies on."""


class IllegalTransitionError(Exception):
    """A status change that ALLOWED_TRANSITIONS does not permit."""


class MappingStore:
    def __init__(self, store: DocumentStore):
        self.store = store

    def path(self, file_id: str) -> Path:
        return self.store.file_dir(file_id) / "mapping.json"

    # --------------------------------------------------------------- writes

    def save(self, file_id: str, matches: List[Match], actor: Optional[str] = None) -> None:
        payload = {"file_id": file_id, "saved_at": utc_now(), "matches": [m.to_dict() for m in matches]}
        path = self.path(file_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        self.store.audit.record("save_mapping", actor, file_id, detail=f"{len(matches)} matches")

    def set_status(
        self,
        file_id: str,
        match_id: str,
        status: MatchStatus,
        actor: Optional[str],
        source_column: Optional[str] = None,
        correction_note: Optional[str] = None,
    ) -> Match:
        """Approve, correct, or reject one match.

        `source_column` is how a correction is expressed: the data miner approves
        the field against a different column than the one that was suggested. The
        original suggestion stays visible in the reason, so the correction is on
        the record rather than overwriting history.
        """
        if not actor:
            self.store.audit.record(
                "status_change_refused", None, file_id, detail=match_id, outcome="refused"
            )
            raise NotAuthenticatedError(
                "A status change requires a signed-in Epiuse user. Nothing was changed."
            )

        matches = self.load(file_id)
        target = next((m for m in matches if m.match_id == match_id), None)
        if target is None:
            raise KeyError(f"No match {match_id} on file {file_id}")

        if status not in ALLOWED_TRANSITIONS[target.status]:
            raise IllegalTransitionError(
                f"Cannot move '{target.target_field}' from {target.status.value} to {status.value}."
            )

        if source_column is not None and source_column != target.source_column:
            previous = target.source_column or "no match found"
            target.reason = (
                f"corrected by {actor}: '{source_column}' replaces '{previous}'. "
                f"Original suggestion: {target.reason}"
            )
            target.source_column = source_column
            target.confidence = 1.0
            if correction_note:
                target.reason += f" Note: {correction_note}"

        target.status = status
        target.changed_by = actor
        target.changed_at = utc_now()

        self.save(file_id, matches, actor=actor)
        self.store.audit.record(
            "status_change",
            actor,
            file_id,
            detail=f"{target.target_field} -> {status.value}",
        )
        return target

    # ---------------------------------------------------------------- reads

    def load(self, file_id: str) -> List[Match]:
        path = self.path(file_id)
        if not path.exists():
            return []
        payload = json.loads(path.read_text(encoding="utf-8"))
        return [Match.from_dict(item) for item in payload["matches"]]

    def undecided(self, file_id: str) -> List[Match]:
        return [m for m in self.load(file_id) if m.status is MatchStatus.SUGGESTED]

    def counts(self, file_id: str) -> Dict[str, int]:
        matches = self.load(file_id)
        return {
            "total": len(matches),
            "suggested": sum(1 for m in matches if m.status is MatchStatus.SUGGESTED),
            "approved": sum(1 for m in matches if m.status is MatchStatus.APPROVED),
            "rejected": sum(1 for m in matches if m.status is MatchStatus.REJECTED),
            "unmatched": sum(1 for m in matches if m.is_unmatched),
        }
