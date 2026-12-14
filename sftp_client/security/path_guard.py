"""
Client-Side Path Traversal, Symlink & Integrity Guards.
Protects the user's local machine from malicious remote SFTP servers sending
crafted filenames (e.g. '../../Windows/System32/evil.dll', 'C:\\...', Windows device names).
"""

import os
import stat
import hashlib
import posixpath

_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_remote_entry_name(name: str) -> str:
    """
    Validates a single remote directory/file name before mapping to a local path.
    Raises ValueError on path traversal, drive letters, null bytes, or OS reserved device names.
    """
    if not isinstance(name, str) or not name:
        raise ValueError("Empty remote filename rejected.")
    if "\x00" in name:
        raise ValueError("Null byte in remote filename rejected.")
    if "/" in name or "\\" in name:
        raise ValueError(f"Path separator inside single entry name rejected: {name!r}")
    if name in (".", ".."):
        raise ValueError(f"Relative traversal entry rejected: {name!r}")
    if len(name) >= 2 and name[1] == ":" and name[0].isalpha():
        raise ValueError(f"Drive-prefixed filename rejected: {name!r}")

    stem = name.split(".", 1)[0].strip().upper()
    if stem in _WINDOWS_RESERVED_NAMES:
        raise ValueError(f"Windows reserved device name rejected: {name!r}")
    return name


def safe_local_join(local_base_dir: str, *entry_names: str) -> str:
    """
    Safely resolves local destination path inside local_base_dir, guaranteeing zero
    traversal outside local_base_dir even against malicious server responses.
    """
    base_abs = os.path.abspath(local_base_dir)
    current = base_abs
    for raw_name in entry_names:
        clean_name = sanitize_remote_entry_name(raw_name)
        current = os.path.join(current, clean_name)

    resolved = os.path.abspath(current)
    try:
        common = os.path.commonpath([base_abs, resolved])
    except ValueError as exc:
        raise ValueError(f"Cross-drive local target blocked: {resolved}") from exc

    if common != base_abs:
        raise ValueError(f"Local path traversal blocked: {resolved} escapes {base_abs}")
    return resolved


def sanitize_remote_path(remote_path: str) -> str:
    """Normalizes a remote POSIX SFTP path cleanly without null bytes or Windows backslashes."""
    if not remote_path:
        return "/"
    clean = remote_path.replace("\x00", "").replace("\\", "/")
    norm = posixpath.normpath(clean)
    if not norm.startswith("/"):
        norm = "/" + norm
    return norm


def is_safe_remote_type(st_mode: int) -> bool:
    """Rejects remote symlinks/devices/FIFOs during recursive transfer unless plain file or directory."""
    if st_mode is None:
        return True
    return stat.S_ISREG(st_mode) or stat.S_ISDIR(st_mode)


def compute_file_sha256(file_path: str, chunk_size: int = 1024 * 1024) -> str:
    """Computes SHA-256 hex digest streaming in bounded memory."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()
