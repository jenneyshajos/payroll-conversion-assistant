"""Core data structures for the payroll conversion prototype.

Every record in the prototype carries the file ID and the source column it came
from. That is what makes NFR-03 (source traceability) hold: nothing in the
mapping can exist without a pointer back to the client file it came out of.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


def utc_now() -> str:
    """One timestamp format for the whole prototype, so logs sort correctly."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}-x{uuid.uuid4().hex[:12]}"


class FileState(str, Enum):
    """The four states from Section 7.4, plus the dead end for a refused file."""

    UPLOADED = "uploaded"
    MATCHING = "matching"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REFUSED = "refused"


class MatchStatus(str, Enum):
    """NFR-04. A match is usable only once a person has moved it to APPROVED."""

    SUGGESTED = "suggested"
    APPROVED = "approved"
    REJECTED = "rejected"


class Sensitivity(str, Enum):
    """Drives the hiding rule in masking.py (NFR-01)."""

    NONE = "none"
    BANK_ACCOUNT = "bank_account"
    GOVERNMENT_ID = "government_id"


@dataclass
class TemplateField:
    """One column the Epiuse import template expects."""

    name: str
    description: str
    required: bool
    expected_format: str
    sensitivity: Sensitivity = Sensitivity.NONE
    aliases: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["sensitivity"] = self.sensitivity.value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TemplateField":
        return cls(
            name=data["name"],
            description=data.get("description", ""),
            required=bool(data.get("required", False)),
            expected_format=data.get("expected_format", "text"),
            sensitivity=Sensitivity(data.get("sensitivity", "none")),
            aliases=list(data.get("aliases", [])),
        )


@dataclass
class FileRecord:
    """What File Ingestion produces for an accepted client file."""

    file_id: str
    original_name: str
    file_type: str
    uploaded_at: str
    uploaded_by: str
    columns: List[str]
    row_count: int
    state: FileState
    sha256: str
    client_project: str
    refusal_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["state"] = self.state.value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FileRecord":
        data = dict(data)
        data["state"] = FileState(data["state"])
        return cls(**data)


@dataclass
class Match:
    """One template field paired with one client column.

    `source_column` is None when the matcher found nothing. The field still gets
    a record, because FR-02 says no template field may be left blank.
    """

    match_id: str
    file_id: str
    target_field: str
    source_column: Optional[str]
    reason: str
    status: MatchStatus
    changed_by: Optional[str]
    changed_at: Optional[str]
    confidence: float = 0.0

    @property
    def is_unmatched(self) -> bool:
        return self.source_column is None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Match":
        data = dict(data)
        data["status"] = MatchStatus(data["status"])
        return cls(**data)


@dataclass
class ApprovalRecord:
    """Written once, when a data miner approves a whole mapping."""

    file_id: str
    approver: str
    approved_at: str
    approved_count: int
    rejected_count: int
    unmatched_count: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ApprovalRecord":
        return cls(**data)


class ConversionError(Exception):
    """Base class for every refusal the prototype raises on purpose."""


class UnsupportedFileError(ConversionError):
    """FR-01. The file is not .xlsx or .csv, or it has no readable rows."""


class NotAuthenticatedError(ConversionError):
    """NFR-02 / NFR-04. No signed-in user was supplied for a write."""


class ApprovalRequiredError(ConversionError):
    """FR-04 / NFR-08. The Gate refused to release an unapproved mapping."""


class ReviewIncompleteError(ConversionError):
    """NFR-04. Approval was attempted while matches were still 'suggested'."""
