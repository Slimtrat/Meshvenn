"""Engine-independent, opt-in source-authored collision sidecars."""

from .contracts import SourceSnapshot, validate_document, select_present
from .io import canonical_bytes, digest, load_verified, write_new
from .feasibility import union_separation_bound

__all__ = [
    "SourceSnapshot",
    "validate_document",
    "select_present",
    "canonical_bytes",
    "digest",
    "load_verified",
    "write_new",
    "union_separation_bound",
]
