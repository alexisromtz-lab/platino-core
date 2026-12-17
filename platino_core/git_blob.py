"""Compute content identities for Git blobs in the SHA-1 object format."""

from __future__ import annotations

from hashlib import sha1

# HUELLA-PLATINO-CORE-GIT-BLOB-20261026


def sha1_git_blob_oid(data: bytes) -> str:
    """Return the full SHA-1 Git blob object ID for these exact bytes.

    This hashes the Git blob header and payload; it does not read a path,
    consult a repository, or apply Git clean filters.
    """
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")

    digest = sha1(f"blob {len(data)}\0".encode("ascii"), usedforsecurity=False)
    digest.update(data)
    return digest.hexdigest()
