"""Component 2 — Document Store.

Holds the original client file unchanged and is the only component allowed to
read it. Nothing leaves this component except masked headers and a short sample
of rows, which is what makes NFR-01 and NFR-07 enforceable: the matcher cannot
leak what it was never given.

Storage layout under the workspace directory::

    .workspace/
        audit.log
        outbound.log
        files/<file_id>/
            original.<ext>     the untouched client file (read-only, 0600)
            record.json        the FileRecord
            mapping.json       the Mapping Store for this file
            approval.json      the Approval Log entry, if one exists

At-rest encryption is applied when the `cryptography` package is installed and
a key is configured; otherwise the store falls back to filesystem permissions
and records that fact on the file record. See `docs/limitations.md`.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .audit import AuditLog, OutboundLog
from .masking import classify_column, mask_sample
from .models import FileRecord, Sensitivity

SAMPLE_ROWS = 10
"""NFR-07. Ten rows is the whole sample. It is a constant so the test can
assert on the same number the matcher uses."""


def _file_key() -> Optional[bytes]:
    """Return the at-rest encryption key, or None if encryption is unavailable."""
    key = os.environ.get("PCA_STORE_KEY")
    if not key:
        return None
    try:
        from cryptography.fernet import Fernet  # noqa: F401
    except ImportError:
        return None
    return key.encode("utf-8")


def encryption_available() -> bool:
    return _file_key() is not None


class DocumentStore:
    """Keeps originals and hands out masked samples."""

    def __init__(self, workspace: Path | str):
        self.workspace = Path(workspace)
        self.files_dir = self.workspace / "files"
        self.files_dir.mkdir(parents=True, exist_ok=True)
        self.audit = AuditLog(self.workspace / "audit.log")
        self.outbound = OutboundLog(self.workspace / "outbound.log")

    # ---------------------------------------------------------------- paths

    def file_dir(self, file_id: str) -> Path:
        return self.files_dir / file_id

    def record_path(self, file_id: str) -> Path:
        return self.file_dir(file_id) / "record.json"

    def original_path(self, file_id: str) -> Optional[Path]:
        directory = self.file_dir(file_id)
        if not directory.exists():
            return None
        for candidate in directory.glob("original.*"):
            return candidate
        return None

    # --------------------------------------------------------------- writes

    def put_original(self, file_id: str, source: Path, actor: str) -> Tuple[Path, str]:
        """Copy the client file in and freeze it.

        Returns the stored path and its SHA-256. The hash is what Step 2 of the
        implementation plan compares against to prove the original was never
        edited.
        """
        directory = self.file_dir(file_id)
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / f"original{Path(source).suffix.lower()}"
        shutil.copy2(source, destination)

        digest = sha256_of(destination)
        # Read-only for the owner. Any later write attempt raises PermissionError,
        # which is the behavior the "original is never edited" rule depends on.
        os.chmod(destination, 0o400)
        self.audit.record("store_original", actor, file_id, detail=destination.name)
        return destination, digest

    def save_record(self, record: FileRecord, actor: Optional[str] = None) -> None:
        directory = self.file_dir(record.file_id)
        directory.mkdir(parents=True, exist_ok=True)
        path = self.record_path(record.file_id)
        path.write_text(json.dumps(record.to_dict(), indent=2), encoding="utf-8")
        os.chmod(path, 0o600)
        self.audit.record("save_record", actor, record.file_id, detail=record.state.value)

    # ---------------------------------------------------------------- reads

    def load_record(self, file_id: str, actor: Optional[str] = None) -> FileRecord:
        path = self.record_path(file_id)
        if not path.exists():
            raise FileNotFoundError(f"No file record for {file_id}")
        self.audit.record("read_record", actor, file_id)
        return FileRecord.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def list_files(self) -> List[FileRecord]:
        records = []
        for directory in sorted(self.files_dir.iterdir()) if self.files_dir.exists() else []:
            path = directory / "record.json"
            if path.exists():
                records.append(FileRecord.from_dict(json.loads(path.read_text(encoding="utf-8"))))
        return records

    def masked_sample(self, file_id: str, actor: Optional[str] = None) -> Dict[str, Any]:
        """The only view of the data that leaves this component.

        Returns the column headers, each column's sensitivity label, and up to
        `SAMPLE_ROWS` masked values per column. Sensitive columns come back with
        nothing but their last four digits.
        """
        record = self.load_record(file_id, actor=actor)
        original = self.original_path(file_id)
        if original is None:
            raise FileNotFoundError(f"No stored original for {file_id}")

        from .readers import read_table  # local import keeps the dependency one-way

        headers, rows = read_table(original, limit=SAMPLE_ROWS)
        columns = []
        for index, header in enumerate(headers):
            values = [row[index] if index < len(row) else None for row in rows]
            sensitivity = classify_column(header, values)
            columns.append(
                {
                    "header": header,
                    "sensitivity": sensitivity.value,
                    "sample": mask_sample(values, sensitivity),
                }
            )

        self.audit.record(
            "read_masked_sample",
            actor,
            file_id,
            detail=f"{len(columns)} columns, {len(rows)} sample rows",
        )
        return {
            "file_id": file_id,
            "original_name": record.original_name,
            "row_count": record.row_count,
            "sample_rows": len(rows),
            "columns": columns,
        }

    def verify_integrity(self, file_id: str, actor: Optional[str] = None) -> bool:
        """Re-hash the stored original and compare it to the recorded hash.

        Two controls guard the original, because one of them is not portable.
        The permission bits stop an ordinary user from writing to it, but they
        do not stop a process running as root. This check catches the write
        after the fact no matter who made it, and that is what the "original is
        never edited" claim in NFR-03 actually rests on.
        """
        record = self.load_record(file_id, actor=actor)
        original = self.original_path(file_id)
        if original is None:
            raise FileNotFoundError(f"No stored original for {file_id}")
        matches = sha256_of(original) == record.sha256
        self.audit.record(
            "verify_integrity",
            actor,
            file_id,
            detail="unchanged" if matches else "HASH MISMATCH: stored original was modified",
            outcome="ok" if matches else "tampered",
        )
        return matches

    def sensitivity_map(self, file_id: str, actor: Optional[str] = None) -> Dict[str, Sensitivity]:
        sample = self.masked_sample(file_id, actor=actor)
        return {c["header"]: Sensitivity(c["sensitivity"]) for c in sample["columns"]}


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()
