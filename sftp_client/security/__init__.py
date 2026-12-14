"""Security primitives for OneSmarter SFTP Client: TOFU host keys and traversal guards."""

from .host_keys import HostKeyManager, HostKeyDecision, HostKeyMismatchError
from .path_guard import (
    sanitize_remote_entry_name,
    safe_local_join,
    sanitize_remote_path,
    compute_file_sha256,
    is_safe_remote_type,
)

__all__ = [
    "HostKeyManager",
    "HostKeyDecision",
    "HostKeyMismatchError",
    "sanitize_remote_entry_name",
    "safe_local_join",
    "sanitize_remote_path",
    "compute_file_sha256",
    "is_safe_remote_type",
]
