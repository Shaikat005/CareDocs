"""Typed document-processing failures.

Messages are safe to show to a user. They do not include filesystem paths,
secrets, or stack traces.
"""

from __future__ import annotations


class ProcessingError(Exception):
    """A classified processing failure."""

    code = "processing_error"
    retryable = False

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class UnsupportedDocument(ProcessingError):
    code = "unsupported_type"


class SignatureMismatch(ProcessingError):
    code = "signature_mismatch"


class EmptyDocument(ProcessingError):
    code = "empty_file"


class OversizedDocument(ProcessingError):
    code = "file_too_large"


class CorruptedDocument(ProcessingError):
    code = "corrupted_document"


class EncryptedDocument(ProcessingError):
    code = "encrypted_document"


class ResourceLimitExceeded(ProcessingError):
    code = "resource_limit"


class PdfParserFailure(ProcessingError):
    code = "pdf_parser_failure"
    retryable = True


class OcrFailure(ProcessingError):
    code = "ocr_failure"
    retryable = True


class OcrTimeout(ProcessingError):
    code = "ocr_timeout"
    retryable = True


class ImageDecodeFailure(ProcessingError):
    code = "image_decode_failure"


class SpreadsheetParserFailure(ProcessingError):
    code = "spreadsheet_parser_failure"


class MalformedCsv(ProcessingError):
    code = "malformed_csv"


class StorageFailure(ProcessingError):
    code = "storage_failure"
    retryable = True


class QueueDispatchFailure(ProcessingError):
    code = "task_publish_failed"
    retryable = True
