"""Shared data models, conflict resolvers, and chunked stream helpers for SFTP transfers."""

import time
import stat
import secrets
import posixpath
import threading
from dataclasses import dataclass
from typing import Any, Callable, Optional
import paramiko


class AuthChallengeCancelled(Exception):
    """Raised when the user cancels a host-key, password, or 2FA prompt."""


@dataclass
class RemoteEntry:
    name: str
    full_path: str
    is_dir: bool
    is_link: bool
    size: int
    mtime: float
    permissions: int
    rights_str: str
    uid: int
    gid: int


def format_permissions(mode: int, is_dir: bool = False, is_link: bool = False) -> str:
    """Formats UNIX permission bits into a fixed-width ls-style string."""
    prefix = "d" if is_dir else ("l" if is_link else "-")
    bits = [
        (stat.S_IRUSR, "r"), (stat.S_IWUSR, "w"), (stat.S_IXUSR, "x"),
        (stat.S_IRGRP, "r"), (stat.S_IWGRP, "w"), (stat.S_IXGRP, "x"),
        (stat.S_IROTH, "r"), (stat.S_IWOTH, "w"), (stat.S_IXOTH, "x"),
    ]
    return prefix + "".join(ch if (mode & flag) else "-" for flag, ch in bits)


def throttle_sleep(bytes_sent: int, window_start: float, speed_limit_kbps: int):
    """Enforces optional per-worker bandwidth ceiling cleanly without busy spinning."""
    if speed_limit_kbps <= 0:
        return
    max_bps = speed_limit_kbps * 1024.0
    expected_elapsed = bytes_sent / max_bps
    actual_elapsed = time.monotonic() - window_start
    if expected_elapsed > actual_elapsed:
        time.sleep(min(1.0, expected_elapsed - actual_elapsed))


def auto_rename_suffix(name: str, exists_fn: Callable[[str], bool]) -> str:
    """Generates a unique non-colliding filename suffix like 'report (1).pdf'."""
    stem, ext = posixpath.splitext(name)
    for i in range(1, 1000):
        cand = f"{stem} ({i}){ext}"
        if not exists_fn(cand):
            return cand
    return f"{stem}_{secrets.token_hex(3)}{ext}"


def decide_conflict_action(
    mode: str,
    direction: str,
    name: str,
    src_size: int,
    src_mtime: float,
    dst_size: int,
    dst_mtime: float,
    overwrite_prompt: Optional[Callable[[str, str, int, int], str]],
) -> str:
    """Resolves file overwrite policy uniformly across Upload and Download."""
    if mode == "skip":
        return "skip"
    if mode == "if_newer" and dst_mtime and dst_mtime >= src_mtime - 2:
        return "skip"
    if mode == "rename_auto":
        return "rename_auto"
    if mode == "ask" and overwrite_prompt:
        ans = overwrite_prompt(direction, name, src_size, dst_size)
        if ans == "cancel":
            raise InterruptedError(f"{direction} cancelled at overwrite prompt.")
        if ans in ("skip", "rename_auto", "overwrite"):
            return ans
    return "overwrite"


def load_private_key(key_path: str, passphrase: Optional[str] = None) -> paramiko.PKey:
    """Loads Ed25519, ECDSA, or RSA SSH private keys cleanly."""
    loaders = [paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.RSAKey]
    last_err: Optional[Exception] = None
    for cls in loaders:
        try:
            return cls.from_private_key_file(key_path, password=passphrase)
        except paramiko.PasswordRequiredException:
            raise
        except Exception as exc:
            last_err = exc
    raise ValueError(f"Unsupported or invalid private key '{key_path}': {last_err}")


def stream_transfer_chunks(
    src_stream: Any,
    dst_stream: Any,
    total_size: int,
    direction_label: str,
    chunk_size: int = 256 * 1024,
    speed_limit_kbps: int = 0,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    cancel_flag: Optional[threading.Event] = None,
    pause_event: Optional[threading.Event] = None,
) -> int:
    """Copies chunks between local and remote streams with pause, cancel, throttle, and progress hooks."""
    transferred = 0
    win_start = time.monotonic()
    throttled_bytes = 0

    while True:
        if cancel_flag and cancel_flag.is_set():
            raise InterruptedError(f"{direction_label} cancelled by user.")
        while pause_event and not pause_event.is_set():
            if cancel_flag and cancel_flag.is_set():
                raise InterruptedError(f"{direction_label} cancelled while paused.")
            pause_event.wait(0.2)
            win_start = time.monotonic()
            throttled_bytes = 0

        chunk = src_stream.read(chunk_size)
        if not chunk:
            break
        dst_stream.write(chunk)
        transferred += len(chunk)
        throttled_bytes += len(chunk)
        if speed_limit_kbps > 0:
            throttle_sleep(throttled_bytes, win_start, speed_limit_kbps)
        if progress_cb:
            progress_cb(transferred, total_size)

    if total_size == 0 and progress_cb:
        progress_cb(0, 0)
    return transferred
