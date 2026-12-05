"""Mapped database models."""

from sqlalchemy.orm import configure_mappers

from app.models.invoices import (
    ExtractionRun,
    Invoice,
    InvoiceCorrection,
    InvoiceFieldEvidence,
    InvoiceLineItem,
    ReviewDecision,
    ValidationFinding,
    ValidationRun,
)
from app.models.reconciliation import (
    DocumentChunk,
    ExtractionDeferral,
    ReconciliationFinding,
    ReconciliationRun,
)
from app.models.records import (
    DispatchOutbox,
    Document,
    DocumentSegment,
    ProcessingAttempt,
    ProcessingJob,
    User,
    UserSession,
)

configure_mappers()

__all__ = [
    "DispatchOutbox",
    "Document",
    "DocumentChunk",
    "DocumentSegment",
    "ExtractionDeferral",
    "ExtractionRun",
    "Invoice",
    "InvoiceCorrection",
    "InvoiceFieldEvidence",
    "InvoiceLineItem",
    "ProcessingAttempt",
    "ReconciliationFinding",
    "ReconciliationRun",
    "ProcessingJob",
    "ReviewDecision",
    "User",
    "UserSession",
    "ValidationFinding",
    "ValidationRun",
]
