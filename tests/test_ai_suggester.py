from __future__ import annotations

import io
import json

import pytest

from conftest import USER
from payroll_conversion.ai_suggester import (
    DEFAULT_BASE_URL,
    OpenAICompatibleSuggester,
)
from payroll_conversion.pipeline import ConversionPipeline


def _api_response(suggestions: dict[str, str]) -> io.BytesIO:
    content = json.dumps({"suggestions": suggestions})
    body = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
    return io.BytesIO(body)


def test_ai_is_disabled_without_an_api_key(monkeypatch, workspace):
    monkeypatch.delenv("PCA_AI_API_KEY", raising=False)
    pipe = ConversionPipeline(workspace=workspace)
    assert pipe.matcher.suggester is None


def test_configured_ai_receives_only_masked_sample_and_template_fields(
    monkeypatch, workspace, messy_file
):
    monkeypatch.setenv("PCA_AI_API_KEY", "test-secret")
    monkeypatch.setenv("PCA_AI_BASE_URL", "https://ai.example/v1")
    monkeypatch.setenv("PCA_AI_MODEL", "test-model")
    pipe = ConversionPipeline(workspace=workspace)
    captured = {}

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return _api_response(
            {
                "Hire Date": "Date of Joining",
                "Unknown Template Field": "PERNR",
                "Employee ID": "Not A Real Column",
            }
        )

    monkeypatch.setattr("payroll_conversion.ai_suggester.urlopen", fake_urlopen)
    matches = {
        match.target_field: match
        for match in pipe.match(messy_file.file_id, actor=USER)
    }

    assert matches["Hire Date"].source_column == "Date of Joining"
    assert "AI suggested" in matches["Hire Date"].reason
    assert matches["Employee ID"].source_column == "PERNR"
    request = captured["request"]
    body = json.loads(request.data)
    sent_sample = json.loads(body["messages"][1]["content"])
    assert request.full_url == "https://ai.example/v1/chat/completions"
    assert request.get_header("Authorization") == "Bearer test-secret"
    assert captured["timeout"] == 30
    assert "file_id" not in sent_sample
    assert "original_name" not in sent_sample
    assert "row_count" not in sent_sample
    assert sent_sample["template_fields"] == [field.name for field in pipe.fields]
    assert all(len(column["sample"]) <= 10 for column in sent_sample["columns"])
    assert not any(
        value.isdigit() and len(value) >= 9
        for column in sent_sample["columns"]
        for value in column["sample"]
    )

    outbound = pipe.store.outbound.entries()
    assert len(outbound) == 1
    assert outbound[0]["destination"] == "openai-compatible:ai.example/test-model"
    assert outbound[0]["payload"]["columns"] == sent_sample["columns"]


def test_invalid_ai_endpoint_is_rejected(monkeypatch, workspace):
    monkeypatch.setenv("PCA_AI_API_KEY", "test-secret")
    monkeypatch.setenv("PCA_AI_BASE_URL", "http://ai.example/v1")

    with pytest.raises(ValueError, match="HTTPS"):
        ConversionPipeline(workspace=workspace)


def test_ai_response_with_invalid_json_falls_back_to_name_matching(
    monkeypatch, workspace, messy_file
):
    monkeypatch.setenv("PCA_AI_API_KEY", "test-secret")
    pipe = ConversionPipeline(workspace=workspace)

    def fake_urlopen(request, timeout):
        body = json.dumps({"choices": [{"message": {"content": "not-json"}}]}).encode()
        return io.BytesIO(body)

    monkeypatch.setattr("payroll_conversion.ai_suggester.urlopen", fake_urlopen)
    matches = pipe.match(messy_file.file_id, actor=USER)

    assert len(matches) == len(pipe.fields)
    assert any("no match found" in match.reason for match in matches)
    assert any(
        entry["action"] == "ai_suggester_failed" and entry["outcome"] == "degraded"
        for entry in pipe.store.audit.entries()
    )


def test_provider_uses_default_openai_endpoint_when_not_overridden():
    suggester = OpenAICompatibleSuggester("test-secret")
    assert suggester.endpoint == f"{DEFAULT_BASE_URL}/chat/completions"
    assert "test-secret" not in suggester.name
