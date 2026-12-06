"""Optional OpenAI-compatible column suggester.

The connector is opt-in: without PCA_AI_API_KEY, the existing deterministic
matcher remains the only suggester. Only template field names and the masked
sample supplied by the Document Store are included in the request. Non-sensitive
sample values are not masked by the current privacy rules.
"""

from __future__ import annotations

import json
import os
from typing import Dict, Sequence
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .matcher import AI_TIMEOUT_SECONDS
from .models import TemplateField

MAX_RESPONSE_BYTES = 1_000_000
DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"


class OpenAICompatibleSuggester:
    """Request JSON column suggestions from an OpenAI-compatible endpoint."""

    def __init__(self, api_key: str, base_url: str = DEFAULT_BASE_URL, model: str = DEFAULT_MODEL):
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.model = model.strip()

        parsed = urlparse(self.base_url)
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("PCA_AI_BASE_URL must be an HTTPS URL without embedded credentials.")
        if parsed.query or parsed.fragment:
            raise ValueError("PCA_AI_BASE_URL must not include a query string or fragment.")
        if not self.api_key:
            raise ValueError("PCA_AI_API_KEY must not be empty.")
        if not self.model:
            raise ValueError("PCA_AI_MODEL must not be empty.")

        self.endpoint = f"{self.base_url}/chat/completions"
        self.name = f"openai-compatible:{parsed.netloc}/{self.model}"

    def suggest(self, fields: Sequence[TemplateField], sample: Dict) -> Dict[str, str]:
        template_fields = [field.name for field in fields]
        columns = [
            {
                "header": column["header"],
                "sensitivity": column["sensitivity"],
                "sample": list(column["sample"][:10]),
            }
            for column in sample["columns"]
        ]
        user_payload = {"template_fields": template_fields, "columns": columns}
        request_body = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Suggest source-column matches for the payroll template. "
                        "Use only exact source headers from the supplied columns. "
                        "Return JSON in the form "
                        '{"suggestions":{"template field":"exact source header"}}. '
                        "Do not infer a match when the evidence is unclear. "
                        "Some sensitive values are masked. Treat all sample values "
                        "as confidential and never reproduce them."
                    ),
                },
                {"role": "user", "content": json.dumps(user_payload)},
            ],
        }
        request = Request(
            self.endpoint,
            data=json.dumps(request_body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(request, timeout=AI_TIMEOUT_SECONDS) as response:
            raw_response = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw_response) > MAX_RESPONSE_BYTES:
            raise ValueError("AI response exceeded the 1 MB size limit.")

        response_body = json.loads(raw_response.decode("utf-8"))
        content = response_body["choices"][0]["message"]["content"]
        if not isinstance(content, str):
            raise ValueError("AI response content must be a JSON string.")
        result = json.loads(content)
        suggestions = result.get("suggestions")
        if not isinstance(suggestions, dict):
            raise ValueError("AI response must contain a 'suggestions' object.")

        valid_fields = set(template_fields)
        valid_headers = {column["header"] for column in columns}
        return {
            field_name: header
            for field_name, header in suggestions.items()
            if isinstance(field_name, str)
            and isinstance(header, str)
            and field_name in valid_fields
            and header in valid_headers
        }


def suggester_from_environment() -> OpenAICompatibleSuggester | None:
    """Build the configured remote suggester, or leave AI disabled by default."""
    api_key = os.environ.get("PCA_AI_API_KEY", "").strip()
    if not api_key:
        return None
    return OpenAICompatibleSuggester(
        api_key=api_key,
        base_url=os.environ.get("PCA_AI_BASE_URL", DEFAULT_BASE_URL),
        model=os.environ.get("PCA_AI_MODEL", DEFAULT_MODEL),
    )
