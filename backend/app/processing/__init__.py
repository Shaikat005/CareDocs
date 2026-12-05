"""Document parsing.

Extracts raw text and tables. It does not extract invoice fields.
"""

from app.processing.contracts import SCHEMA_VERSION, ContentSegment
from app.processing.pipeline import iter_segments

__all__ = ["SCHEMA_VERSION", "ContentSegment", "iter_segments"]
