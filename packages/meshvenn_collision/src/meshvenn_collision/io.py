"""Byte identity is external to the sidecar, avoiding circular hashes."""

import hashlib
import json
from pathlib import Path
from .contracts import sha256, validate_document

MAX_BYTES = 2 * 1024 * 1024
MAX_GLB_BYTES = 256 * 1024 * 1024


def canonical_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode(
        "utf-8"
    )


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def load_verified(path, asset_path, *, artifact_sha256, source):
    """Verify actual sidecar AND selected GLB bytes, then source-adapter metadata."""
    sha256(artifact_sha256)
    path = Path(path)
    if not 1 <= path.stat().st_size <= MAX_BYTES:
        raise ValueError("Collision sidecar byte budget exceeded")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != artifact_sha256:
        raise ValueError("Collision sidecar byte identity mismatch")
    if not 1 <= Path(asset_path).stat().st_size <= MAX_GLB_BYTES:
        raise ValueError("Selected GLB byte budget exceeded")
    if digest(asset_path) != source.identity["asset_sha256"]:
        raise ValueError("Selected GLB byte identity mismatch")
    value = json.loads(
        raw,
        object_pairs_hook=_unique_pairs,
        parse_constant=lambda value: (_ for _ in ()).throw(
            ValueError("Nonfinite JSON")
        ),
    )
    return validate_document(value, source)


def write_new(path, document, *, source):
    data = canonical_bytes(validate_document(document, source))
    if len(data) > MAX_BYTES:
        raise ValueError("Collision sidecar byte budget exceeded")
    with Path(path).open("xb") as stream:
        stream.write(data)
    return hashlib.sha256(data).hexdigest()
