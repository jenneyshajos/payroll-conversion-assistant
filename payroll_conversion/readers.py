"""File readers for the two accepted formats (FR-01).

Excel and CSV only. PDF is designed but not built, and `read_table` refuses it
by name rather than by falling through to a generic error, so the refusal
message tells the data miner what to do next.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from .models import UnsupportedFileError

ACCEPTED_SUFFIXES = {".csv", ".xlsx"}
DEFERRED_SUFFIXES = {".pdf"}


def detect_type(path: Path | str) -> str:
    """Return 'csv' or 'xlsx', or raise UnsupportedFileError."""
    suffix = Path(path).suffix.lower()
    if suffix in DEFERRED_SUFFIXES:
        raise UnsupportedFileError(
            f"PDF files are not accepted in this prototype. Only Excel (.xlsx) and "
            f"CSV (.csv) are accepted. PDF ingestion is designed (FR-01) but deferred. "
            f"Rejected: {Path(path).name}"
        )
    if suffix not in ACCEPTED_SUFFIXES:
        raise UnsupportedFileError(
            f"Only Excel (.xlsx) and CSV (.csv) files are accepted. "
            f"Rejected: {Path(path).name} ({suffix or 'no extension'})"
        )
    return suffix.lstrip(".")


def read_table(path: Path | str, limit: Optional[int] = None) -> Tuple[List[str], List[Sequence]]:
    """Read headers and rows from an accepted file.

    `limit` caps how many data rows are returned. The Document Store uses it to
    make sure it can never hand out more than the sample it is allowed to share.
    """
    file_type = detect_type(path)
    if file_type == "csv":
        return _read_csv(Path(path), limit)
    return _read_xlsx(Path(path), limit)


def count_rows(path: Path | str) -> int:
    """Count data rows without holding the whole file in memory."""
    file_type = detect_type(path)
    if file_type == "csv":
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.reader(handle)
            try:
                next(reader)
            except StopIteration:
                return 0
            return sum(1 for row in reader if any(str(cell).strip() for cell in row))

    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.worksheets[0]
        count = 0
        for index, row in enumerate(sheet.iter_rows(values_only=True)):
            if index == 0:
                continue
            if any(cell is not None and str(cell).strip() for cell in row):
                count += 1
        return count
    finally:
        workbook.close()


def _read_csv(path: Path, limit: Optional[int]) -> Tuple[List[str], List[Sequence]]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        try:
            headers = [h.strip() for h in next(reader)]
        except StopIteration:
            raise UnsupportedFileError(f"{path.name} is empty: no header row found.")
        rows: List[Sequence] = []
        for row in reader:
            if not any(str(cell).strip() for cell in row):
                continue
            rows.append([cell.strip() for cell in row])
            if limit is not None and len(rows) >= limit:
                break
    if not headers or all(h == "" for h in headers):
        raise UnsupportedFileError(f"{path.name} has no usable column headers.")
    return headers, rows


def _read_xlsx(path: Path, limit: Optional[int]) -> Tuple[List[str], List[Sequence]]:
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.worksheets[0]
        iterator = sheet.iter_rows(values_only=True)
        try:
            header_row = next(iterator)
        except StopIteration:
            raise UnsupportedFileError(f"{path.name} is empty: no header row found.")
        headers = [("" if h is None else str(h).strip()) for h in header_row]
        while headers and headers[-1] == "":
            headers.pop()
        if not headers:
            raise UnsupportedFileError(f"{path.name} has no usable column headers.")

        rows: List[Sequence] = []
        for row in iterator:
            if not any(cell is not None and str(cell).strip() for cell in row):
                continue
            rows.append(["" if cell is None else str(cell).strip() for cell in row[: len(headers)]])
            if limit is not None and len(rows) >= limit:
                break
        return headers, rows
    finally:
        workbook.close()
