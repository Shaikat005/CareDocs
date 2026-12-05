"""Extraction failures that are safe to show to a user."""

from __future__ import annotations


class ExtractionError(Exception):
    def __init__(self, message: str, *, code: str, retryable: bool = False) -> None:
        self.message = message
        self.code = code
        self.retryable = retryable
        super().__init__(message)


class ProviderUnavailable(ExtractionError):
    def __init__(self, message: str = "AI extraction is not configured.") -> None:
        super().__init__(message, code="extraction_unavailable", retryable=False)


class ProviderFailure(ExtractionError):
    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message, code="provider_error", retryable=retryable)


class ExtractionSchemaError(ExtractionError):
    def __init__(
        self, message: str = "The model response did not match the invoice schema."
    ) -> None:
        super().__init__(message, code="extraction_schema", retryable=False)
