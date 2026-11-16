"""Component 3 — Column Matching Service.

Produces exactly one Match record per template field, always with status
`suggested`, and always with a reason a data miner can read. A field the
matcher cannot place still gets a record, marked unmatched, because FR-02 says
no template field may be left blank.

The service runs on deterministic name matching by default. An external AI
suggester is optional and is only ever handed masked headers and the ten-row
sample (NFR-07). If the suggester is slow or unavailable, the remaining fields
are written as "no suggestion" and the data miner matches them by hand; the run
never fails because of it.
"""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Dict, List, Optional, Protocol, Sequence

from .document_store import DocumentStore
from .masking import normalize_header
from .models import Match, MatchStatus, TemplateField, new_id

AI_TIMEOUT_SECONDS = 30
"""Section 7.3: an AI call has a 30-second limit."""

EXACT_CONFIDENCE = 1.0
ALIAS_CONFIDENCE = 0.95
CONTAINS_CONFIDENCE = 0.7
MATCH_THRESHOLD = 0.6
"""Below this, the field is left unmatched rather than guessed at. A wrong
suggestion costs a data miner more than a blank one, because a plausible wrong
match is the one most likely to be approved without looking."""


class Suggester(Protocol):
    """What an external AI suggester has to provide.

    `sample` is the masked payload from the Document Store and is the only thing
    that may be passed out of the system.
    """

    name: str

    def suggest(self, fields: Sequence[TemplateField], sample: Dict) -> Dict[str, str]:
        """Return {template field name: client column header} for what it can place."""


class ColumnMatchingService:
    def __init__(self, store: DocumentStore, suggester: Optional[Suggester] = None):
        self.store = store
        self.suggester = suggester

    def match(
        self,
        file_id: str,
        fields: Sequence[TemplateField],
        actor: Optional[str] = None,
    ) -> List[Match]:
        sample = self.store.masked_sample(file_id, actor=actor)
        headers = [column["header"] for column in sample["columns"]]

        ai_suggestions: Dict[str, str] = {}
        ai_note = ""
        if self.suggester is not None:
            ai_suggestions, ai_note = self._ask_suggester(file_id, fields, sample)

        scored = self._score_all(fields, headers)
        assignments = self._assign(fields, scored, ai_suggestions, headers)

        matches: List[Match] = []
        for field in fields:
            source_column, confidence, reason = assignments[field.name]
            if ai_note and source_column is None:
                reason = f"{reason} {ai_note}".strip()
            matches.append(
                Match(
                    match_id=new_id("match"),
                    file_id=file_id,
                    target_field=field.name,
                    source_column=source_column,
                    reason=reason,
                    status=MatchStatus.SUGGESTED,
                    changed_by=None,
                    changed_at=None,
                    confidence=round(confidence, 3),
                )
            )
        self.store.audit.record(
            "match_columns",
            actor,
            file_id,
            detail=f"{sum(1 for m in matches if not m.is_unmatched)}/{len(matches)} fields placed",
        )
        return matches

    # ------------------------------------------------------------- internals

    def _ask_suggester(self, file_id: str, fields, sample) -> tuple[Dict[str, str], str]:
        """Call the external suggester, logging exactly what was sent.

        Any failure is absorbed: the matcher keeps its deterministic results and
        notes on the affected fields that the AI service did not answer.
        """
        payload = {
            "template_fields": [f.name for f in fields],
            "columns": sample["columns"],  # masked headers and ten masked rows
            "timeout_seconds": AI_TIMEOUT_SECONDS,
        }
        try:
            self.store.outbound.record(file_id, self.suggester.name, payload)
            return self.suggester.suggest(fields, sample), ""
        except Exception as error:  # noqa: BLE001 - a suggester must never break a run
            self.store.audit.record(
                "ai_suggester_failed",
                None,
                file_id,
                detail=f"{type(error).__name__}: {error}",
                outcome="degraded",
            )
            return {}, "(AI service did not answer; name matching only.)"

    def _score_all(self, fields, headers) -> Dict[str, List[tuple]]:
        """For each field, every header scored, best first."""
        scored: Dict[str, List[tuple]] = {}
        for field in fields:
            ranked = []
            for header in headers:
                confidence, reason = score_pair(field, header)
                if confidence > 0:
                    ranked.append((header, confidence, reason))
            ranked.sort(key=lambda item: item[1], reverse=True)
            scored[field.name] = ranked
        return scored

    def _assign(self, fields, scored, ai_suggestions, headers):
        """Give each field at most one column, and each column to at most one field.

        Fields are settled in order of how confident their best candidate is, so
        an obvious match claims its column before a weaker field can take it.
        """
        assignments: Dict[str, tuple] = {}
        taken: set = set()

        # An AI suggestion is honored only when the column actually exists in
        # the file. A hallucinated column name is dropped, not passed through.
        for field_name, header in ai_suggestions.items():
            if header in headers and header not in taken and field_name not in assignments:
                assignments[field_name] = (
                    header,
                    0.9,
                    f"AI suggested '{header}' for '{field_name}'; confirm against the sample.",
                )
                taken.add(header)

        order = sorted(
            (f for f in fields if f.name not in assignments),
            key=lambda f: scored[f.name][0][1] if scored[f.name] else 0.0,
            reverse=True,
        )
        for field in order:
            placed = False
            for header, confidence, reason in scored[field.name]:
                if header in taken:
                    continue
                if confidence < MATCH_THRESHOLD:
                    break
                assignments[field.name] = (header, confidence, reason)
                taken.add(header)
                placed = True
                break
            if not placed:
                assignments[field.name] = (
                    None,
                    0.0,
                    "no match found: no client column resembles this field.",
                )

        for field in fields:
            assignments.setdefault(
                field.name, (None, 0.0, "no match found: no client column resembles this field.")
            )
        return assignments


def score_pair(field: TemplateField, header: str) -> tuple[float, str]:
    """Score one template field against one client column header.

    Returns the confidence and the human-readable reason that travels with the
    match into the review screen.
    """
    normalized_header = normalize_header(header)
    normalized_field = normalize_header(field.name)
    if not normalized_header:
        return 0.0, ""

    if normalized_header == normalized_field:
        return EXACT_CONFIDENCE, f"exact name match: '{header}' is '{field.name}'."

    for alias in field.aliases:
        if normalized_header == normalize_header(alias):
            return (
                ALIAS_CONFIDENCE,
                f"known alias: '{header}' is a common name for '{field.name}'.",
            )

    field_tokens = set(normalized_field.split())
    header_tokens = set(normalized_header.split())
    shared = field_tokens & header_tokens
    if shared and (field_tokens <= header_tokens or header_tokens <= field_tokens):
        return (
            CONTAINS_CONFIDENCE,
            f"'{header}' contains every word of '{field.name}' ({', '.join(sorted(shared))}).",
        )

    for alias in field.aliases:
        alias_tokens = set(normalize_header(alias).split())
        if alias_tokens and (alias_tokens <= header_tokens or header_tokens <= alias_tokens):
            return (
                CONTAINS_CONFIDENCE,
                f"'{header}' matches the known alias '{alias}' for '{field.name}'.",
            )

    ratio = SequenceMatcher(None, normalized_header, normalized_field).ratio()
    best_alias_ratio, best_alias = 0.0, ""
    for alias in field.aliases:
        alias_ratio = SequenceMatcher(None, normalized_header, normalize_header(alias)).ratio()
        if alias_ratio > best_alias_ratio:
            best_alias_ratio, best_alias = alias_ratio, alias

    if best_alias_ratio > ratio:
        return (
            best_alias_ratio,
            f"'{header}' is {best_alias_ratio:.0%} similar to the alias '{best_alias}'.",
        )
    return ratio, f"'{header}' is {ratio:.0%} similar to '{field.name}'."
