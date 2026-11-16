"""The hiding rule (NFR-01).

Bank account numbers and government ID numbers are never shown in full. Only
the last four digits survive, on screens, in logs, and in anything that leaves
the Document Store.

The rule runs on two signals, and either one is enough:

1. The column header looks like a bank or ID column.
2. The value itself looks like an account or ID number.

Checking the value as well as the header matters because client files arrive
with headers like "Field 7", and a header-only rule would leak those columns.
"""

from __future__ import annotations

import re
from typing import Iterable, List, Optional

from .models import Sensitivity

# Header words that mark a column as sensitive. Matched against a normalized
# header, so "Emp_Bank Acct #" and "bank account" both land here.
BANK_HEADER_WORDS = (
    "bank account",
    "bank acct",
    "account number",
    "acct number",
    "acct no",
    "iban",
    "routing",
    "sort code",
    "bank number",
)

ID_HEADER_WORDS = (
    "ssn",
    "social security",
    "national id",
    "government id",
    "tax id",
    "tin",
    "id number",
    "identity number",
    "passport",
)

# Value shapes. Deliberately narrow: a 9-to-18 digit run, or an SSN with
# separators, or an IBAN. A 4-digit year or a 5-digit zip does not match.
_DIGITS_ONLY = re.compile(r"^\d{9,18}$")
_SSN_LIKE = re.compile(r"^\d{3}[- ]\d{2}[- ]\d{4}$")
_IBAN_LIKE = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{10,30}$")

MASK_CHARACTER = "*"
VISIBLE_DIGITS = 4


def normalize_header(header: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", str(header).lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def classify_header(header: str) -> Sensitivity:
    """Decide a column's sensitivity from its header alone."""
    normalized = normalize_header(header)
    padded = f" {normalized} "
    for word in BANK_HEADER_WORDS:
        if f" {word} " in padded or normalized.startswith(word) or normalized.endswith(word):
            return Sensitivity.BANK_ACCOUNT
    for word in ID_HEADER_WORDS:
        if f" {word} " in padded or normalized.startswith(word) or normalized.endswith(word):
            return Sensitivity.GOVERNMENT_ID
    return Sensitivity.NONE


def looks_sensitive(value: object) -> bool:
    """Decide whether a single value looks like an account or ID number."""
    if value is None:
        return False
    text = str(value).strip()
    if not text:
        return False
    if _SSN_LIKE.match(text):
        return True
    if _IBAN_LIKE.match(text.replace(" ", "").upper()):
        return True
    compact = re.sub(r"[ \-]", "", text)
    return bool(_DIGITS_ONLY.match(compact))


def classify_column(header: str, values: Iterable[object]) -> Sensitivity:
    """Classify a column from its header, falling back to its values.

    A column is treated as sensitive on values alone when most of its non-empty
    values look like account or ID numbers. "Most" is the majority of what was
    sampled, so a single long order number does not hide a whole column.
    """
    by_header = classify_header(header)
    if by_header is not Sensitivity.NONE:
        return by_header

    present = [v for v in values if v is not None and str(v).strip() != ""]
    if not present:
        return Sensitivity.NONE
    hits = sum(1 for v in present if looks_sensitive(v))
    if hits > len(present) / 2:
        # Header gave nothing, so this is the conservative label: treat an
        # unnamed run of long digits as a bank account rather than as plain text.
        return Sensitivity.BANK_ACCOUNT
    return Sensitivity.NONE


def mask_value(value: object, visible: int = VISIBLE_DIGITS) -> str:
    """Return a value with everything but its last `visible` digits hidden.

    The length of the original is not preserved beyond the digits themselves,
    and the separators are dropped, so nothing about the account survives except
    the tail a reviewer needs to recognize the record.
    """
    if value is None:
        return ""
    digits = re.sub(r"\D", "", str(value))
    if not digits:
        return MASK_CHARACTER * 4
    if len(digits) <= visible:
        return MASK_CHARACTER * len(digits)
    return MASK_CHARACTER * (len(digits) - visible) + digits[-visible:]


def mask_sample(values: Iterable[object], sensitivity: Sensitivity) -> List[str]:
    """Apply the rule to a column's sample before it leaves the store."""
    if sensitivity is Sensitivity.NONE:
        return ["" if v is None else str(v) for v in values]
    return [mask_value(v) for v in values]


# Scans free text (JSON, a rendered page) for a value that still looks like a
# full account or ID number. The boundaries exclude letters as well as digits,
# so a run of digits inside a hex string such as a SHA-256 or a file ID is not
# mistaken for an account number.
_BOUNDARY = r"(?<![0-9A-Za-z])"
_END = r"(?![0-9A-Za-z])"
_SECRET_IN_TEXT = re.compile(
    rf"{_BOUNDARY}(?:"
    rf"\d{{9,18}}"  # a bare run of 9 to 18 digits
    rf"|\d{{3}}[- ]\d{{2}}[- ]\d{{4}}"  # an SSN with separators
    rf"|\d{{4}}([- ]\d{{4}}){{2,4}}"  # an account written in groups of four
    rf"|[A-Z]{{2}}\d{{2}}[A-Z0-9]{{10,30}}"  # an IBAN
    rf"){_END}"
)


def contains_unmasked_secret(text: Optional[str]) -> bool:
    """Guard used by the tests and the outbound logger.

    Returns True if anything in `text` still reads as a full account or ID
    number. The outbound logger calls this on every payload before it writes,
    so a bug in the hiding rule stops the send instead of recording the leak.
    """
    if not text:
        return False
    return bool(_SECRET_IN_TEXT.search(str(text)))
