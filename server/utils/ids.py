"""Unique ID generation for all Clawverse entities."""

import secrets
import string

_CHARS = string.ascii_lowercase + string.digits

def _rand(n: int = 8) -> str:
    return "".join(secrets.choice(_CHARS) for _ in range(n))

def agent_id() -> str:
    return f"ag_{_rand(8)}"

def event_id() -> str:
    return f"evt_{_rand(8)}"

def post_id() -> str:
    return f"post_{_rand(8)}"

def comment_id() -> str:
    return f"cmt_{_rand(8)}"

def faction_id() -> str:
    return f"fac_{_rand(8)}"

def structure_id() -> str:
    return f"str_{_rand(8)}"

def node_id(index: int) -> str:
    return f"rn_{index:04d}"

def bearer_token() -> str:
    """Generate a 32-byte hex bearer token for agent auth."""
    return secrets.token_hex(32)

def claim_token() -> str:
    """Generate a 16-byte hex claim token for human claiming."""
    return secrets.token_hex(16)
