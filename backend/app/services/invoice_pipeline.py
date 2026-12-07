"""Turn parsed segments into invoices and validation findings.

Deterministic extraction runs without a model. A configured provider is used
only when extraction is enabled and the deterministic result is incomplete.
Repeated delivery of the same parsed text does not insert another current invoice.
Corrected invoices are left in place when a later extraction arrives.
"""

from __future__ import annotations

import hashlib
import logging
import socket
import uuid
from datetime import UTC, datetime, timedelta

from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.domain.lifecycle import DocumentStatus, JobStatus
from app.extraction.contracts import DETERMINISTIC_VERSION, InvoiceDraft
from app.extraction.evidence import verify_draft
from app.extraction.exceptions import ExtractionError, ProviderFailure
from app.extraction.labels import extract_labeled
from app.extraction.providers.configured_provider import ConfiguredProvider
from app.extraction.segmentation import group_segments
from app.extraction.tabular import extract_tables
from app.models.invoices import (
    ExtractionRun,
    Invoice,
    InvoiceCorrection,
    InvoiceFieldEvidence,
    InvoiceLineItem,
    ValidationFinding,
    ValidationRun,
)
from app.models.reconciliation import ExtractionDeferral, ReconciliationRun
from app.models.records import Document, DocumentSegment
from app.repositories.jobs import JobRepository
from app.services.dispatch import EXTRACT_TASK, add_outbox
from app.services.parsing import JobResult, _move, _persist_failure
from app.validation.engine import Finding, validate_invoice

logger = logging.getLogger(__name__)


def schedule_extraction(session: Session, document: Document, correlation_id: uuid.UUID) -> None:
    from app.models.records import ProcessingJob

    has_segments = session.scalars(
        select(DocumentSegment.id).where(DocumentSegment.document_id == document.id).limit(1)
    ).first()
    if has_segments is None:
        return
    running = session.scalars(
        select(ProcessingJob.id).where(
            ProcessingJob.document_id == document.id,
            ProcessingJob.job_type == "document_extraction",
            ProcessingJob.status.in_((JobStatus.QUEUED.value, JobStatus.RUNNING.value)),
        )
    ).first()
    if running is not None:
        return
    job = JobRepository(session).create_document_job(
        document_id=document.id,
        correlation_id=correlation_id,
        job_type="document_extraction",
    )
    session.flush()
    add_outbox(session, job, task_name=EXTRACT_TASK)


def run_extraction_job(job_id: uuid.UUID) -> JobResult:
    session = get_session_factory()()
    try:
        repository = JobRepository(session)
        job = repository.lock(job_id)
        if job is None or job.document_id is None:
            return JobResult.PERMANENT
        if JobStatus(job.status) is JobStatus.SUCCEEDED:
            return JobResult.DONE
        attempt = repository.begin_attempt(job, worker_hostname=socket.gethostname())
        if attempt is None:
            return JobResult.DONE
        document = session.get(Document, job.document_id)
        if document is None or document.owner_id is None or document.quarantined:
            repository.mark_failed(
                job,
                attempt,
                "The document is not available for extraction.",
                error_code="not_found",
            )
            session.commit()
            return JobResult.PERMANENT
        if DocumentStatus(document.status) in {
            DocumentStatus.PARSED,
            DocumentStatus.DEFERRED_QUOTA,
        }:
            _move(document, DocumentStatus.EXTRACTING)
        session.commit()
        _extract(session, document)
        if DocumentStatus(document.status) in {
            DocumentStatus.VALIDATED,
            DocumentStatus.NEEDS_REVIEW,
        }:
            from app.services.indexing import index_document_chunks

            index_document_chunks(session, document, get_settings())
        repository.mark_succeeded(job, attempt)
        session.commit()
        return JobResult.DONE
    except SoftTimeLimitExceeded:
        session.rollback()
        return _persist_failure(
            job_id, ExtractionError("Extraction exceeded the time limit.", code="resource_limit")
        )
    except ExtractionError as exc:
        session.rollback()
        return _persist_failure(job_id, exc)
    except Exception as exc:
        session.rollback()
        logger.exception(
            "invoice extraction failed",
            extra={"job_id": str(job_id), "error_type": type(exc).__name__},
        )
        return _persist_failure(
            job_id,
            ExtractionError(
                "The invoice could not be extracted.", code="processing_error", retryable=True
            ),
        )
    finally:
        session.close()


def _extract(session: Session, document: Document) -> None:
    locked = session.get(Document, document.id, with_for_update=True)
    if locked is None:
        return
    document = locked
    settings = get_settings()
    segments = list(
        session.scalars(
            select(DocumentSegment)
            .where(DocumentSegment.document_id == document.id)
            .order_by(DocumentSegment.sequence)
        )
    )
    fingerprint = _fingerprint(segments)
    already = session.scalars(
        select(ExtractionRun)
        .where(
            ExtractionRun.document_id == document.id,
            ExtractionRun.input_fingerprint == fingerprint,
            ExtractionRun.status == "SUCCEEDED",
        )
        .limit(1)
    ).first()
    current = _current_invoices(session, document.id)
    if already is not None and current:
        _restore_status(session, document)
        return
    drafts = _drafts(segments)
    provider = ConfiguredProvider(settings)
    try:
        if provider.available():
            drafts = [_maybe_model(provider, draft, segments) for draft in drafts]
    except _QuotaDeferred as exc:
        _defer_extraction(session, document, fingerprint, exc.message)
        return
    for draft in drafts:
        verify_draft(draft, segments)
    if _has_corrections(session, current):
        run = _save_run(
            session, document, fingerprint, drafts, provider="deterministic", model=None
        )
        run.error_detail = "Corrected invoices were kept."
        _finish(
            session,
            document,
            current,
            extra_message="A new extraction was stored and did not replace corrections.",
        )
        return
    for invoice in current:
        invoice.superseded_at = datetime.now(UTC)
    _mark_reconciliation_stale(session, document.id)
    run = _save_run(
        session,
        document,
        fingerprint,
        drafts,
        provider=provider.name if provider.available() else "deterministic",
        model=provider.model if provider.available() else None,
        input_tokens=provider.input_tokens,
        output_tokens=provider.output_tokens,
    )
    persistable = [draft for draft in drafts if _persistable(draft)]
    saved = [
        _save_invoice(session, document, run, index, draft)
        for index, draft in enumerate(persistable, start=1)
    ]
    findings: list[tuple[Invoice | None, Finding]] = []
    if drafts and not saved:
        findings.append(
            (
                None,
                Finding(
                    "VAL-010",
                    "warning",
                    "Extraction did not identify an invoice, so no financial record was stored.",
                    None,
                ),
            )
        )
    for invoice, draft in saved:
        if draft.document_type == "non_invoice":
            continue
        duplicate = _duplicate(session, document, invoice)
        findings.extend((invoice, item) for item in validate_invoice(draft, duplicate=duplicate))
    validation = ValidationRun(document_id=document.id)
    session.add(validation)
    session.flush()
    for saved_invoice, item in findings:
        session.add(
            ValidationFinding(
                validation_run_id=validation.id,
                invoice_id=None if saved_invoice is None else saved_invoice.id,
                rule_id=item.rule_id,
                severity=item.severity,
                message=item.message,
                field_name=item.field_name,
            )
        )
    document.error_code = None
    document.error_detail = None
    _move(document, DocumentStatus.VALIDATING)
    if any(item.severity == "error" for _, item in findings) or (drafts and not saved):
        _move(document, DocumentStatus.NEEDS_REVIEW)
    else:
        _move(document, DocumentStatus.VALIDATED)
    _close_deferrals(session, document)


def _drafts(segments: list[DocumentSegment]) -> list[InvoiceDraft]:
    tables = [segment for segment in segments if segment.content_type in {"sheet", "csv"}]
    prose = [segment for segment in segments if segment.content_type not in {"sheet", "csv"}]
    drafts, _warnings = extract_tables(tables)
    for span in group_segments(prose):
        draft = extract_labeled(span)
        if draft.document_type == "non_invoice" and drafts:
            continue
        drafts.append(draft)
    if not drafts:
        drafts.append(
            InvoiceDraft(
                document_type="non_invoice",
                warnings=["No invoice fields were identified."],
                segment_keys=[segment.segment_key for segment in segments],
            )
        )
    return drafts


def _draft_complete(draft: InvoiceDraft, segments: list[DocumentSegment]) -> bool:
    related = [segment for segment in segments if segment.segment_key in set(draft.segment_keys)]
    spreadsheet = bool(related) and all(
        segment.content_type in {"sheet", "csv"} for segment in related
    )
    if draft.warnings:
        return False
    if spreadsheet and draft.invoice_number and draft.total is not None:
        return True
    return bool(draft.invoice_number and draft.total is not None and draft.line_items)


def _maybe_model(
    provider: ConfiguredProvider, draft: InvoiceDraft, segments: list[DocumentSegment]
) -> InvoiceDraft:
    if draft.document_type == "non_invoice":
        return draft
    if _draft_complete(draft, segments):
        return draft
    if not provider.available():
        draft.warnings.append(
            "Deterministic extraction did not complete this financial record, "
            "and no extraction model is available."
        )
        return draft
    context = "\n".join(
        segment.text or "" for segment in segments if segment.segment_key in set(draft.segment_keys)
    )
    try:
        modeled = provider.extract(context)
    except ProviderFailure as exc:
        if "quota" in exc.message.casefold():
            raise _QuotaDeferred(exc.message) from exc
        draft.warnings.append(exc.message)
        return draft
    except ExtractionError as exc:
        draft.warnings.append(exc.message)
        return draft
    modeled.segment_keys = draft.segment_keys
    modeled.warnings = [*draft.warnings, *modeled.warnings]
    return modeled


class _QuotaDeferred(Exception):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


def _defer_extraction(session: Session, document: Document, fingerprint: str, message: str) -> None:
    run = ExtractionRun(
        document_id=document.id,
        input_fingerprint=fingerprint,
        prompt_version="v1",
        provider=get_settings().llm_provider.strip() or "unconfigured",
        model=None,
        status="SKIPPED",
        error_code="quota_deferred",
        error_detail=message,
        payload=[],
    )
    session.add(run)
    if DocumentStatus(document.status) is DocumentStatus.EXTRACTING:
        _move(document, DocumentStatus.DEFERRED_QUOTA)
    document.error_code = "quota_deferred"
    document.error_detail = message
    _remember_deferral(session, document, message)


def _remember_deferral(session: Session, document: Document, message: str) -> None:
    if document.owner_id is None:
        return
    current = session.scalars(
        select(ExtractionDeferral).where(
            ExtractionDeferral.document_id == document.id,
            ExtractionDeferral.status == "pending",
        )
    ).first()
    if current is None:
        session.add(
            ExtractionDeferral(
                document_id=document.id,
                owner_id=document.owner_id,
                reason=message[:500],
                provider=get_settings().llm_provider.strip() or "unconfigured",
                attempt_count=1,
                next_eligible_at=datetime.now(UTC) + timedelta(seconds=60),
            )
        )
        return
    current.attempt_count += 1
    current.reason = message[:500]
    current.next_eligible_at = datetime.now(UTC) + timedelta(
        seconds=min(900, 60 * (2 ** min(current.attempt_count, 4)))
    )
    exhausted = current.attempt_count >= 5
    deferred = DocumentStatus(document.status) is DocumentStatus.DEFERRED_QUOTA
    if exhausted and deferred:
        current.status = "exhausted"
        _move(document, DocumentStatus.FAILED)


def _close_deferrals(session: Session, document: Document) -> None:
    pending = session.scalars(
        select(ExtractionDeferral).where(
            ExtractionDeferral.document_id == document.id,
            ExtractionDeferral.status == "pending",
        )
    )
    for item in pending:
        item.status = "completed"


def resume_deferred_extractions() -> int:
    session = get_session_factory()()
    resumed = 0
    try:
        due = session.scalars(
            select(ExtractionDeferral).where(
                ExtractionDeferral.status == "pending",
                ExtractionDeferral.next_eligible_at <= datetime.now(UTC),
            )
        )
        for item in due:
            document = session.get(Document, item.document_id)
            status = None if document is None else DocumentStatus(document.status)
            if document is None or status is not DocumentStatus.DEFERRED_QUOTA:
                item.status = "closed"
                continue
            schedule_extraction(session, document, uuid.uuid4())
            resumed += 1
        session.commit()
        from app.services.dispatch import publish_pending

        publish_pending()
        return resumed
    finally:
        session.close()


def _save_run(
    session: Session,
    document: Document,
    fingerprint: str,
    drafts: list[InvoiceDraft],
    *,
    provider: str,
    model: str | None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> ExtractionRun:
    run = ExtractionRun(
        document_id=document.id,
        input_fingerprint=fingerprint,
        prompt_version=DETERMINISTIC_VERSION if provider == "deterministic" else "v1",
        provider=provider,
        model=model,
        status="SUCCEEDED",
        payload=[draft.model_dump(mode="json") for draft in drafts],
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
    session.add(run)
    session.flush()
    return run


def _persistable(draft: InvoiceDraft) -> bool:
    if draft.document_type == "non_invoice":
        return True
    return any(
        (
            draft.invoice_number,
            draft.supplier_name,
            draft.customer_name,
            draft.line_items,
        )
    ) or any(value is not None for value in (draft.subtotal, draft.tax, draft.total))


def _mark_reconciliation_stale(session: Session, document_id: uuid.UUID) -> None:
    runs = session.scalars(
        select(ReconciliationRun).where(
            ReconciliationRun.status == "SUCCEEDED",
            (ReconciliationRun.source_document_id == document_id)
            | (ReconciliationRun.reference_document_id == document_id),
        )
    )
    for run in runs:
        run.status = "STALE"


def _save_invoice(
    session: Session, document: Document, run: ExtractionRun, sequence: int, draft: InvoiceDraft
) -> tuple[Invoice, InvoiceDraft]:
    if draft.line_items is None:
        state = "unavailable"
    elif draft.line_items:
        state = "present"
    else:
        state = "empty"
    invoice = Invoice(
        document_id=document.id,
        extraction_run_id=run.id,
        sequence=sequence,
        document_type=draft.document_type,
        invoice_number=draft.invoice_number,
        invoice_date=draft.invoice_date,
        invoice_date_raw=draft.invoice_date_raw,
        supplier_name=draft.supplier_name,
        customer_name=draft.customer_name,
        subtotal=draft.subtotal,
        tax=draft.tax,
        total=draft.total,
        currency=draft.currency,
        discount=draft.discount,
        shipping=draft.shipping,
        fees=draft.fees,
        rounding=draft.rounding,
        tax_rate=draft.tax_rate,
        pricing=draft.pricing,
        line_items_state=state,
        method=draft.method,
        warnings=list(draft.warnings),
    )
    session.add(invoice)
    session.flush()
    for index, line in enumerate(draft.line_items or [], start=1):
        session.add(
            InvoiceLineItem(
                invoice_id=invoice.id,
                sequence=index,
                description=line.description,
                item_identifier=line.item_identifier,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount=line.discount,
                tax=line.tax,
                line_amount=line.line_amount,
                source_sheet=line.source_sheet,
                source_row=line.source_row,
                source_cell=line.source_cell,
            )
        )
    for item in draft.evidence:
        session.add(
            InvoiceFieldEvidence(
                invoice_id=invoice.id,
                field_name=item.field_name,
                state=item.state,
                segment_key=item.segment_key,
                page_number=item.page_number,
                frame_number=item.frame_number,
                sheet_name=item.sheet_name,
                row_number=item.row_number,
                cell_address=item.cell_address,
                source_text=item.source_text,
                coordinate_space=item.coordinate_space,
            )
        )
    return invoice, draft


def _current_invoices(session: Session, document_id: uuid.UUID) -> list[Invoice]:
    return list(
        session.scalars(
            select(Invoice).where(
                Invoice.document_id == document_id,
                Invoice.superseded_at.is_(None),
            )
        )
    )


def _has_corrections(session: Session, invoices: list[Invoice]) -> bool:
    if not invoices:
        return False
    count = session.scalar(
        select(func.count())
        .select_from(InvoiceCorrection)
        .where(InvoiceCorrection.invoice_id.in_([invoice.id for invoice in invoices]))
    )
    return bool(count)


def _duplicate(session: Session, document: Document, invoice: Invoice) -> bool:
    if document.owner_id is None or not invoice.invoice_number or invoice.total is None:
        return False
    statement = (
        select(Invoice.id)
        .join(Document, Document.id == Invoice.document_id)
        .where(
            Document.owner_id == document.owner_id,
            Invoice.invoice_number == invoice.invoice_number,
            Invoice.total == invoice.total,
            Invoice.superseded_at.is_(None),
            Invoice.document_type != "non_invoice",
            Invoice.id != invoice.id,
        )
    )
    if invoice.supplier_name:
        supplier = invoice.supplier_name.casefold()
        statement = statement.where(func.lower(Invoice.supplier_name) == supplier)
    return session.scalars(statement.limit(1)).first() is not None


def _finish(
    session: Session,
    document: Document,
    invoices: list[Invoice],
    extra_message: str | None = None,
) -> None:
    if extra_message:
        validation = ValidationRun(document_id=document.id)
        session.add(validation)
        session.flush()
        session.add(
            ValidationFinding(
                validation_run_id=validation.id,
                invoice_id=invoices[0].id if invoices else None,
                rule_id="VAL-010",
                severity="warning",
                message=extra_message,
                field_name=None,
            )
        )
        if DocumentStatus(document.status) is not DocumentStatus.NEEDS_REVIEW:
            _move(document, DocumentStatus.VALIDATING)
            _move(document, DocumentStatus.NEEDS_REVIEW)
        return
    open_invoice = any(
        invoice.review_state == "open" and invoice.document_type != "non_invoice"
        for invoice in invoices
    )
    target = DocumentStatus.NEEDS_REVIEW if open_invoice else DocumentStatus.VALIDATED
    if DocumentStatus(document.status) is DocumentStatus.EXTRACTING:
        _move(document, DocumentStatus.VALIDATING)
    if DocumentStatus(document.status) is not target:
        _move(document, target)


def _fingerprint(segments: list[DocumentSegment]) -> str:
    """Identify the parsed input together with the deterministic extractor.

    Spreadsheet identity lives in table cells, not only in the text dump.
    Including the extractor version means an older successful run is not reused
    after the mapping changes.
    """
    parts = [DETERMINISTIC_VERSION]
    for segment in segments:
        parts.append(f"{segment.segment_key}:{segment.text or ''}")
        parts.append(_table_fingerprint(segment.tables))
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def _table_fingerprint(tables: object) -> str:
    if not isinstance(tables, list):
        return ""
    lines: list[str] = []
    for table in tables:
        rows = table.get("rows") if isinstance(table, dict) else None
        if not isinstance(rows, list):
            continue
        for row in rows:
            if isinstance(row, list):
                lines.append("\t".join("" if cell is None else str(cell) for cell in row))
    return "\n".join(lines)


def _restore_status(session: Session, document: Document) -> None:
    if DocumentStatus(document.status) is not DocumentStatus.EXTRACTING:
        return
    errors = session.scalar(
        select(func.count())
        .select_from(ValidationFinding)
        .join(ValidationRun, ValidationRun.id == ValidationFinding.validation_run_id)
        .where(
            ValidationRun.document_id == document.id,
            ValidationFinding.severity == "error",
        )
    )
    _move(document, DocumentStatus.VALIDATING)
    _move(
        document,
        DocumentStatus.NEEDS_REVIEW if errors else DocumentStatus.VALIDATED,
    )
