"""Security helpers: token hashing, validation."""

import hashlib

def hash_token(token: str) -> str:
    """SHA-256 hash a token for storage."""
    return hashlib.sha256(token.encode()).hexdigest()
