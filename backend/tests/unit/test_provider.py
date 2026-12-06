"""Mocked Groq-compatible provider behavior. These tests do not call Groq."""

from __future__ import annotations

import json

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.extraction.exceptions import ExtractionSchemaError, ProviderFailure, ProviderUnavailable
from app.extraction.providers.configured_provider import ConfiguredProvider


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "extraction_enabled": True,
        "llm_provider": "groq",
        "llm_model": "openai/gpt-oss-120b",
        "llm_api_key": SecretStr("test-key"),
        "llm_allow_external_document_content": True,
        "llm_base_url": "https://api.groq.com/openai/v1",
    }
    values.update(overrides)
    return Settings.model_validate(values)


def test_prompt_is_available_without_calling_the_model() -> None:
    from app.extraction.providers.configured_provider import _prompt_text

    text = _prompt_text()
    assert "untrusted data" in text


def test_provider_is_unavailable_until_external_content_is_allowed() -> None:
    provider = ConfiguredProvider(_settings(llm_allow_external_document_content=False))
    assert provider.available() is False
    with pytest.raises(ProviderUnavailable):
        provider.extract("Invoice INV-1")


def test_paid_fallback_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _settings(llm_allow_paid_fallback=True)


def test_structured_response_is_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.extraction.quota.reserve_quota", lambda *args, **kwargs: None)
    monkeypatch.setattr("app.extraction.quota.reconcile_quota", lambda *args, **kwargs: None)
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: _response(_body("stop")))
    draft = ConfiguredProvider(_settings()).extract("Invoice INV-1 Total 10.00")
    assert draft.method == "llm"
    assert draft.invoice_number == "INV-1"
    assert str(draft.total) == "10.00"


def test_refusal_truncation_and_auth_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.extraction.quota.reserve_quota", lambda *args, **kwargs: None)
    monkeypatch.setattr("app.extraction.quota.release_quota", lambda *args, **kwargs: None)
    provider = ConfiguredProvider(_settings())
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: _response(_body("refusal")))
    with pytest.raises(ExtractionSchemaError):
        provider.extract("Invoice")
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: _response(_body("length")))
    with pytest.raises(ExtractionSchemaError):
        provider.extract("Invoice")
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: _status(401))
    with pytest.raises(ProviderFailure) as captured:
        provider.extract("Invoice")
    assert captured.value.retryable is False


def _body(finish_reason: str) -> dict[str, object]:
    content = {
        "document_type": "invoice",
        "invoice_number": "INV-1",
        "invoice_date": None,
        "supplier_name": "Northwind",
        "customer_name": None,
        "subtotal": "10.00",
        "tax": None,
        "total": "10.00",
        "currency": "USD",
        "warnings": [],
        "line_items": None,
    }
    return {
        "choices": [
            {"finish_reason": finish_reason, "message": {"content": json.dumps(content)}}
        ],
        "usage": {"prompt_tokens": 12, "completion_tokens": 8},
    }


class _response:
    def __init__(self, body: dict[str, object]) -> None:
        self.status_code = 200
        self._body = body

    def json(self) -> dict[str, object]:
        return self._body


class _status:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code

    def json(self) -> dict[str, object]:
        return {}
