"""Loads the Epiuse import template (used by Component 1, File Ingestion)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

from .models import TemplateField

DEFAULT_TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "templates" / "epiuse_payroll_template.json"
)


def load_template(path: Path | str | None = None) -> List[TemplateField]:
    """Read the template definition and return its fields in file order."""
    template_path = Path(path) if path else DEFAULT_TEMPLATE_PATH
    with open(template_path, encoding="utf-8") as handle:
        data = json.load(handle)
    return [TemplateField.from_dict(item) for item in data["fields"]]


def template_name(path: Path | str | None = None) -> str:
    template_path = Path(path) if path else DEFAULT_TEMPLATE_PATH
    with open(template_path, encoding="utf-8") as handle:
        return json.load(handle).get("template_name", "Epiuse template")
