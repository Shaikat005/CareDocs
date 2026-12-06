"""OpenAI-compatible chat completions adapter.

The request uses the configured base URL, model, and key. There is no
fallback model. Token usage is stored when the response includes it. Cost is
left null unless the provider returns an explicit cost field.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

from app.core.config import Settings
from app.extraction.contracts import PROMPT_VERSION, InvoiceDraft
from app.extraction.exceptions import ExtractionSchemaError, ProviderFailure, ProviderUnavailable


def _prompt_text() -> str:
    filename = f"{PROMPT_VERSION}.md"
    here = Path(__file__).resolve()
    candidates = [here.parents[3] / "prompts" / "invoice_extraction" / filename]
    if len(here.parents) > 4:
        candidates.append(here.parents[4] / "prompts" / "invoice_extraction" / filename)
    for path in candidates:
        if path.is_file():
            return path.read_text(encoding="utf-8")
    raise ProviderFailure("The extraction prompt is not installed.", retryable=False)


def _provider_error(response: httpx.Response) -> str:
    """Return a status and error code. The body can contain request text, so it is not kept."""
    code: object = response.status_code
    try:
        error = response.json().get("error") or {}
        code = error.get("code") or error.get("type") or code
    except (json.JSONDecodeError, AttributeError, ValueError):
        code = response.status_code
    return f"HTTP {response.status_code} {code}"


class ConfiguredProvider:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.name = settings.llm_provider.strip() or "unconfigured"
        self.model = settings.llm_model.strip()
        self.input_tokens: int | None = None
        self.output_tokens: int | None = None

    def available(self) -> bool:
        settings = self._settings
        provider = settings.llm_provider.strip().lower()
        return bool(
            settings.extraction_enabled
            and settings.llm_allow_external_document_content
            and provider
            and settings.llm_model.strip()
            and settings.llm_api_key.get_secret_value()
            and (provider == "groq" or not settings.llm_free_tier_only)
            and not settings.llm_allow_paid_fallback
        )

    def extract(self, context: str) -> InvoiceDraft:
        if not self.available():
            raise ProviderUnavailable(
                "AI extraction is off until a provider is enabled "
                "and external document content is allowed."
            )
        from app.extraction.quota import reconcile_quota, reserve_quota

        prompt = _prompt_text()
        bounded = context[: self._settings.llm_max_input_chars]
        estimated = max(1, len(bounded) // 4)
        reserve_quota(self._settings, estimated_tokens=estimated)
        base = self._settings.llm_base_url.strip().rstrip("/")
        if not base:
            base = (
                "https://api.groq.com/openai/v1"
                if self._settings.llm_provider.strip().lower() == "groq"
                else "https://api.openai.com/v1"
            )
        payload = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": self._settings.llm_max_output_tokens,
            "response_format": _response_format(),
            "messages": [
                {"role": "system", "content": prompt},
                {
                    "role": "user",
                    "content": (
                        "Extract the invoice in this context.\n"
                        "<document>\n"
                        f"{bounded}\n"
                        "</document>"
                    ),
                },
            ],
        }
        try:
            response = httpx.post(
                f"{base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self._settings.llm_api_key.get_secret_value()}",
                    "User-Agent": "CareDocs/0.1",
                },
                json=payload,
                timeout=self._settings.llm_timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise ProviderFailure(
                "The model request timed out after it was sent. Reserved quota was kept.",
                retryable=True,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderFailure(
                "The model request failed after it was sent. Reserved quota was kept.",
                retryable=True,
            ) from exc
        if response.status_code == 429:
            raise ProviderFailure("The model provider rate limit was reached.", retryable=True)
        if response.status_code >= 500:
            raise ProviderFailure("The model provider returned an error.", retryable=True)
        if response.status_code >= 400:
            raise ProviderFailure(
                f"The model provider rejected the request ({_provider_error(response)}).",
                retryable=False,
            )
        draft = self._parse(response.json())
        actual = (self.input_tokens or 0) + (self.output_tokens or 0)
        reconcile_quota(
            self._settings,
            estimated_tokens=estimated,
            actual_tokens=actual or estimated,
        )
        return draft

    def _parse(self, body: dict[str, Any]) -> InvoiceDraft:
        usage = body.get("usage") or {}
        self.input_tokens = _int_or_none(usage.get("prompt_tokens"))
        self.output_tokens = _int_or_none(usage.get("completion_tokens"))
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ExtractionSchemaError("The model response did not include content.") from exc
        choice = body["choices"][0]
        if choice.get("finish_reason") == "length":
            raise ExtractionSchemaError("The model response was truncated.")
        if choice.get("finish_reason") in {"refusal", "content_filter"} or not content:
            raise ExtractionSchemaError("The model refused or returned an empty extraction.")
        try:
            parsed = json.loads(content) if isinstance(content, str) else content
        except json.JSONDecodeError as exc:
            raise ExtractionSchemaError("The model response was not JSON.") from exc
        if parsed.get("document_type") not in {
            "invoice",
            "receipt",
            "credit_note",
            "non_invoice",
            "unknown",
        }:
            parsed["document_type"] = "unknown"
        if not isinstance(parsed.get("warnings"), list):
            parsed["warnings"] = []
        try:
            draft = InvoiceDraft.model_validate(parsed)
        except ValueError as exc:
            raise ExtractionSchemaError() from exc
        draft.method = "llm"
        return draft


def _response_format() -> dict[str, object]:
    nullable_string = {"anyOf": [{"type": "string"}, {"type": "null"}]}
    line = {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "description",
            "item_identifier",
            "quantity",
            "unit_price",
            "discount",
            "tax",
            "line_amount",
        ],
        "properties": {name: nullable_string for name in (
            "description",
            "item_identifier",
            "quantity",
            "unit_price",
            "discount",
            "tax",
            "line_amount",
        )},
    }
    fields = [
        "document_type",
        "invoice_number",
        "invoice_date",
        "supplier_name",
        "customer_name",
        "subtotal",
        "tax",
        "total",
        "currency",
        "warnings",
    ]
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "invoice_extraction",
            "strict": True,
            "schema": {
                "type": "object",
                "additionalProperties": False,
                "required": [*fields, "line_items"],
                "properties": {
                    **{name: nullable_string for name in fields if name != "warnings"},
                    "warnings": {"type": "array", "items": {"type": "string"}},
                    "line_items": {"anyOf": [{"type": "array", "items": line}, {"type": "null"}]},
                },
            },
        },
    }


def _int_or_none(value: object) -> int | None:
    if isinstance(value, int):
        return value
    return None
