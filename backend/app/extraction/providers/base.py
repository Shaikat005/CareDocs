"""Provider boundary. A missing provider is a result, not a guessed invoice."""

from __future__ import annotations

from typing import Protocol

from app.extraction.contracts import InvoiceDraft


class ExtractionProvider(Protocol):
    name: str
    model: str

    def available(self) -> bool: ...

    def extract(self, context: str) -> InvoiceDraft: ...
