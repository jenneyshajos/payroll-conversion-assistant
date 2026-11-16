"""Access log (NFR-02) and outbound log (NFR-07).

Two separate logs, because they answer two different questions.

* `audit.log` answers "who opened this file, and when".
* `outbound.log` answers "exactly what left the building toward the AI service".

Both are append-only JSON Lines. Nothing written here may contain an unmasked
account or ID number; `log_outbound` refuses the write if it does, so a bug in
the hiding rule fails loudly instead of leaking quietly.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .masking import contains_unmasked_secret
from .models import utc_now


class AuditLog:
    """Append-only record of every access to stored client data."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        action: str,
        actor: Optional[str],
        file_id: Optional[str] = None,
        detail: Optional[str] = None,
        outcome: str = "ok",
    ) -> Dict[str, Any]:
        entry = {
            "at": utc_now(),
            "action": action,
            "actor": actor or "anonymous",
            "file_id": file_id,
            "detail": detail,
            "outcome": outcome,
        }
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
        return entry

    def entries(self) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        with open(self.path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]


class OutboundLog:
    """Everything sent to an external AI service, recorded verbatim.

    Step 7 of the implementation plan reads this log to prove that only masked
    headers and ten sample rows ever left.
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, file_id: str, destination: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        serialized = json.dumps(payload, default=str)
        if contains_unmasked_secret(serialized):
            raise ValueError(
                "Refused to send: payload still contains a value that looks like a "
                "full account or ID number. The hiding rule did not run."
            )
        entry = {
            "at": utc_now(),
            "file_id": file_id,
            "destination": destination,
            "payload": payload,
        }
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, default=str) + "\n")
        return entry

    def entries(self) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        with open(self.path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
