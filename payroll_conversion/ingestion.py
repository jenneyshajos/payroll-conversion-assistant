"""Component 1 — File Ingestion.

Checks the file type, assigns a file ID, reads the headers and row count, and
writes the file record. It returns a FileRecord or refuses with a reason; there
is no third outcome.
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from .document_store import DocumentStore, encryption_available
from .models import (
    FileRecord,
    FileState,
    NotAuthenticatedError,
    TemplateField,
    UnsupportedFileError,
    new_id,
    utc_now,
)
from .readers import count_rows, detect_type, read_table
from .template import load_template


class FileIngestion:
    def __init__(self, store: DocumentStore):
        self.store = store

    def ingest(
        self,
        path: Path | str,
        actor: str,
        client_project: str,
        template_path: Path | str | None = None,
    ) -> FileRecord:
        """Accept a client file, or raise UnsupportedFileError with the reason."""
        if not actor:
            self.store.audit.record(
                "ingest_refused",
                None,
                None,
                detail=f"no signed-in user for {Path(path).name}",
                outcome="refused",
            )
            raise NotAuthenticatedError("File ingestion requires a signed-in Epiuse user.")

        source = Path(path)
        if not source.exists():
            raise UnsupportedFileError(f"File not found: {source}")

        file_id = new_id("file")
        try:
            file_type = detect_type(source)
            headers, _ = read_table(source, limit=1)
            rows = count_rows(source)
        except UnsupportedFileError as error:
            # A refusal is still an event worth recording: NFR-02 asks for every
            # access to be logged, and a refused upload is an access attempt.
            self.store.audit.record(
                "ingest_refused", actor, file_id, detail=str(error), outcome="refused"
            )
            raise

        if rows == 0:
            error = UnsupportedFileError(f"{source.name} has headers but no data rows.")
            self.store.audit.record(
                "ingest_refused", actor, file_id, detail=str(error), outcome="refused"
            )
            raise error

        stored_path, digest = self.store.put_original(file_id, source, actor)
        record = FileRecord(
            file_id=file_id,
            original_name=source.name,
            file_type=file_type,
            uploaded_at=utc_now(),
            uploaded_by=actor,
            columns=headers,
            row_count=rows,
            state=FileState.UPLOADED,
            sha256=digest,
            client_project=client_project,
        )
        self.store.save_record(record, actor=actor)
        self.store.audit.record(
            "ingest_accepted",
            actor,
            file_id,
            detail=(
                f"{len(headers)} columns, {rows} rows, "
                f"at-rest encryption {'on' if encryption_available() else 'off'}"
            ),
        )
        return record

    @staticmethod
    def template_fields(template_path: Path | str | None = None) -> List[TemplateField]:
        return load_template(template_path)
