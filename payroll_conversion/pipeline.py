"""The one object the CLI and the web workbench both talk to.

It wires the six built components together and exposes the end-to-end path:
ingest -> match -> review -> approve -> release. Keeping the wiring here is
what lets the two front ends behave identically, which matters because the
tests exercise the pipeline, not the screens.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .approval import ApprovalGate
from .ai_suggester import suggester_from_environment
from .document_store import DocumentStore
from .ingestion import FileIngestion
from .mapping_store import MappingStore
from .matcher import ColumnMatchingService, Suggester
from .models import (
    ApprovalRecord,
    FileRecord,
    FileState,
    Match,
    MatchStatus,
    TemplateField,
)
from .template import load_template, template_name

DEFAULT_WORKSPACE = Path(".workspace")


class ConversionPipeline:
    def __init__(
        self,
        workspace: Path | str = DEFAULT_WORKSPACE,
        template_path: Path | str | None = None,
        suggester: Optional[Suggester] = None,
    ):
        self.store = DocumentStore(workspace)
        self.ingestion = FileIngestion(self.store)
        self.mappings = MappingStore(self.store)
        self.matcher = ColumnMatchingService(
            self.store,
            suggester=suggester if suggester is not None else suggester_from_environment(),
        )
        self.gate = ApprovalGate(self.store, self.mappings)
        self.template_path = template_path
        self.fields: List[TemplateField] = load_template(template_path)
        self.template_name = template_name(template_path)

    # ------------------------------------------------------------ the path

    def ingest(self, path: Path | str, actor: str, client_project: str) -> FileRecord:
        return self.ingestion.ingest(path, actor, client_project, self.template_path)

    def match(self, file_id: str, actor: Optional[str] = None) -> List[Match]:
        matches = self.matcher.match(file_id, self.fields, actor=actor)
        self.mappings.save(file_id, matches, actor=actor)
        record = self.store.load_record(file_id, actor=actor)
        record.state = FileState.UNDER_REVIEW
        self.store.save_record(record, actor=actor)
        return matches

    def approve_match(
        self,
        file_id: str,
        match_id: str,
        actor: str,
        source_column: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Match:
        return self.mappings.set_status(
            file_id, match_id, MatchStatus.APPROVED, actor, source_column, note
        )

    def reject_match(self, file_id: str, match_id: str, actor: str, note: Optional[str] = None) -> Match:
        return self.mappings.set_status(
            file_id, match_id, MatchStatus.REJECTED, actor, correction_note=note
        )

    def approve_mapping(self, file_id: str, actor: str) -> ApprovalRecord:
        return self.gate.approve(file_id, actor)

    def release(self, file_id: str, requested_by: Optional[str] = None) -> Dict[str, Any]:
        return self.gate.release(file_id, requested_by)

    # ------------------------------------------------------------- queries

    def files(self) -> List[FileRecord]:
        return self.store.list_files()

    def matches(self, file_id: str) -> List[Match]:
        return self.mappings.load(file_id)

    def counts(self, file_id: str) -> Dict[str, int]:
        return self.mappings.counts(file_id)

    def sample(self, file_id: str, actor: Optional[str] = None) -> Dict[str, Any]:
        return self.store.masked_sample(file_id, actor=actor)

    def column_samples(self, file_id: str, actor: Optional[str] = None) -> Dict[str, Sequence[str]]:
        """{client column header: its masked sample values} for the review screen."""
        sample = self.sample(file_id, actor=actor)
        return {c["header"]: c["sample"] for c in sample["columns"]}

    def can_approve(self, file_id: str) -> bool:
        return not self.mappings.undecided(file_id)
