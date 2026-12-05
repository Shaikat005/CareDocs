"""Worker-level failures."""


class RecoverableError(Exception):
    """A transient failure that may be retried with exponential backoff."""


class DiagnosticFailure(Exception):
    """A non-retryable infrastructure diagnostic failure.

    This is not a document-processing error.
    """
