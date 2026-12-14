"""
OneSmarter SFTP Protocol Engine (Paramiko SSH2 Transport + SFTP Subsystem).
Supports:
  - Strict TOFU host-key verification + MITM mismatch blocking
  - Ed25519, ECDSA, and RSA SSH private key authentication
  - Keyboard-Interactive MFA (Password + RFC 6238 TOTP) & inline Password:OTP fallback
  - Thread-safe per-channel SFTP operations, atomic downloads (.osipart), SHA-256 verification
  - Directory listing, mkdir, rmdir, unlink, rename, chmod, statvfs quota telemetry, text preview/edit
"""

import os
import stat
import socket
import fnmatch
import hashlib
import secrets
import posixpath
import threading
from typing import Callable, Dict, List, Optional, Tuple, Any
import paramiko

from ..security.host_keys import HostKeyManager, HostVerificationResult
from ..security.path_guard import (
    compute_file_sha256,
    is_safe_remote_type,
    safe_local_join,
    sanitize_remote_path,
)
from .audit_logger import ClientAuditLogger
from .transfer_helpers import (
    AuthChallengeCancelled,
    RemoteEntry,
    auto_rename_suffix as _auto_rename_suffix,
    decide_conflict_action as _decide_conflict_action,
    format_permissions,
    load_private_key as _load_private_key,
    stream_transfer_chunks,
    throttle_sleep as _throttle_sleep,
)


class SFTPClientSession:
    """Thread-safe SFTP client session backed by Paramiko SSH2 Transport."""

    def __init__(
        self,
        host: str,
        port: int = 2222,
        username: str = "",
        host_key_mgr: Optional[HostKeyManager] = None,
        audit_logger: Optional[ClientAuditLogger] = None,
    ):
        self.host = host.strip()
        self.port = int(port)
        self.username = username.strip()
        self.host_key_mgr = host_key_mgr or HostKeyManager()
        self.audit = audit_logger or ClientAuditLogger()
        self.transport: Optional[paramiko.Transport] = None
        self.sftp: Optional[paramiko.SFTPClient] = None
        self.server_banner: str = ""
        self.host_fingerprint: str = ""
        self.auth_method_used: str = ""
        self._op_lock = threading.Lock()

    @property
    def is_connected(self) -> bool:
        return bool(self.transport and self.transport.is_active() and self.sftp)

    def get_transport_cipher(self) -> str:
        """Returns active SSH2 cipher info for status lock display."""
        if not self.transport or not self.transport.is_active():
            return "Disconnected"
        cipher = getattr(self.transport, "remote_cipher", None) or getattr(self.transport, "local_cipher", None)
        return str(cipher or "SSH2 Encrypted").upper()

    def connect(
        self,
        password: Optional[str] = None,
        totp_code: Optional[str] = None,
        key_path: Optional[str] = None,
        key_passphrase: Optional[str] = None,
        host_key_prompt: Optional[Callable[[HostVerificationResult], bool]] = None,
        kbdint_prompt: Optional[Callable[[str, str, List[Tuple[str, bool]]], Optional[List[str]]]] = None,
        key_passphrase_prompt: Optional[Callable[[str], Optional[str]]] = None,
        timeout: float = 15.0,
        keepalive_sec: int = 30,
    ):
        """Establishes SSH2 transport, verifies host key strictly, authenticates, and opens SFTP."""
        self.disconnect()
        sock = socket.create_connection((self.host, self.port), timeout=timeout)
        transport = paramiko.Transport(sock)
        try:
            transport.set_keepalive(max(5, int(keepalive_sec)))
            transport.start_client(timeout=timeout)
            self.server_banner = str(getattr(transport, "remote_version", "") or "SSH-2.0")

            server_key = transport.get_remote_server_key()
            if server_key is None:
                raise RuntimeError("Remote server did not present an SSH host key.")

            verification = self.host_key_mgr.verify_or_prompt(
                self.host,
                self.port,
                server_key,
                prompt_callback=host_key_prompt,
            )
            self.host_fingerprint = verification.fingerprint_sha256
            if verification.decision.value == "new_host":
                self.audit.log(
                    "HOST_KEY_TRUSTED",
                    host=f"{self.host}:{self.port}",
                    username=self.username,
                    details=f"Trusted new {verification.key_type} key ({verification.fingerprint_sha256})",
                )

            self._authenticate(
                transport,
                password=password,
                totp_code=totp_code,
                key_path=key_path,
                key_passphrase=key_passphrase,
                kbdint_prompt=kbdint_prompt,
                key_passphrase_prompt=key_passphrase_prompt,
            )

            sftp = paramiko.SFTPClient.from_transport(transport)
            if sftp is None:
                raise RuntimeError("Failed to open SFTP subsystem channel.")
            self.transport = transport
            self.sftp = sftp
            self.audit.log(
                "CLIENT_CONNECTED",
                host=f"{self.host}:{self.port}",
                username=self.username,
                details=f"Auth={self.auth_method_used}, HostFP={self.host_fingerprint}",
            )
        except Exception as exc:
            self.audit.log(
                "CLIENT_CONNECT_FAILED",
                host=f"{self.host}:{self.port}",
                username=self.username,
                details=str(exc),
                status="FAIL",
            )
            try:
                transport.close()
            except Exception:
                pass
            raise

    def _authenticate(
        self,
        transport: paramiko.Transport,
        password: Optional[str],
        totp_code: Optional[str],
        key_path: Optional[str],
        key_passphrase: Optional[str],
        kbdint_prompt: Optional[Callable[[str, str, List[Tuple[str, bool]]], Optional[List[str]]]],
        key_passphrase_prompt: Optional[Callable[[str], Optional[str]]],
    ):
        allowed_methods: List[str] = []

        # 1. Try Public Key auth if key_path provided
        if key_path and os.path.isfile(key_path):
            try:
                pkey = _load_private_key(key_path, passphrase=key_passphrase)
            except paramiko.PasswordRequiredException:
                if key_passphrase_prompt:
                    entered = key_passphrase_prompt(key_path)
                    if entered is None:
                        raise AuthChallengeCancelled("Private key passphrase prompt cancelled.")
                    pkey = _load_private_key(key_path, passphrase=entered)
                else:
                    raise
            try:
                allowed_methods = transport.auth_publickey(self.username, pkey)
                if transport.is_authenticated():
                    self.auth_method_used = "SSH_PUBLIC_KEY"
                    return
            except paramiko.BadAuthenticationType as exc:
                allowed_methods = list(exc.allowed_types or [])
            except paramiko.AuthenticationException:
                if not password and not kbdint_prompt:
                    raise

        # 2. Try Keyboard-Interactive (Password + RFC 6238 TOTP MFA) when supported
        if "keyboard-interactive" in allowed_methods or not allowed_methods or totp_code or kbdint_prompt:
            def _kbd_handler(title: str, instructions: str, prompt_list: List[Tuple[str, bool]]):
                if not prompt_list:
                    return []
                # Auto-fill if password & totp_code were pre-supplied cleanly
                lowered = [p[0].lower() for p in prompt_list]
                if len(prompt_list) == 2 and password is not None and totp_code:
                    if "password" in lowered[0] and ("totp" in lowered[1] or "otp" in lowered[1] or "code" in lowered[1]):
                        return [password, totp_code.strip()]
                if len(prompt_list) == 2 and password is not None and "password" in lowered[0] and kbdint_prompt:
                    answers = kbdint_prompt(title, instructions, prompt_list[1:])
                    if answers is None:
                        raise AuthChallengeCancelled("Authentication prompt cancelled by user.")
                    return [password, *answers]
                if len(prompt_list) == 1 and password is not None and "password" in lowered[0]:
                    return [password]
                if kbdint_prompt:
                    answers = kbdint_prompt(title, instructions, prompt_list)
                    if answers is None:
                        raise AuthChallengeCancelled("Authentication prompt cancelled by user.")
                    return answers
                raise paramiko.AuthenticationException("Interactive authentication callback required.")

            try:
                transport.auth_interactive(self.username, _kbd_handler)
                if transport.is_authenticated():
                    self.auth_method_used = "KEYBOARD_INTERACTIVE_MFA"
                    return
            except AuthChallengeCancelled:
                raise
            except paramiko.BadAuthenticationType as exc:
                allowed_methods = list(exc.allowed_types or [])
            except paramiko.AuthenticationException as exc:
                if password is None and not kbdint_prompt:
                    raise exc

        # 3. Password / inline Password:OTP fallback
        effective_pw = password or ""
        if totp_code and ":" not in effective_pw and "@" not in effective_pw[-7:]:
            effective_pw = f"{effective_pw}:{totp_code.strip()}"
        if effective_pw:
            transport.auth_password(self.username, effective_pw)
            if transport.is_authenticated():
                self.auth_method_used = "PASSWORD_INLINE_MFA" if totp_code else "PASSWORD"
                return

        raise paramiko.AuthenticationException("All authentication methods failed.")

    def open_worker_sftp(self) -> paramiko.SFTPClient:
        """Opens an independent SFTP channel over the active SSH transport for concurrent workers."""
        if not self.transport or not self.transport.is_active():
            raise RuntimeError("SFTP session is not connected.")
        ch = paramiko.SFTPClient.from_transport(self.transport)
        if ch is None:
            raise RuntimeError("Failed to open worker SFTP channel.")
        return ch

    def disconnect(self):
        with self._op_lock:
            if self.sftp:
                try:
                    self.sftp.close()
                except Exception:
                    pass
                self.sftp = None
            if self.transport:
                try:
                    self.transport.close()
                except Exception:
                    pass
                self.transport = None
            if self.host and self.username and self.auth_method_used:
                self.audit.log("CLIENT_DISCONNECTED", host=f"{self.host}:{self.port}", username=self.username)
                self.auth_method_used = ""

    def list_dir(self, remote_path: str = "/") -> List[RemoteEntry]:
        clean = sanitize_remote_path(remote_path)
        with self._op_lock:
            if not self.sftp:
                raise RuntimeError("Not connected.")
            attrs = self.sftp.listdir_attr(clean)

        entries: List[RemoteEntry] = []
        for a in attrs:
            name = a.filename
            if name in (".", ".."):
                continue
            mode = int(a.st_mode or 0)
            is_dir = stat.S_ISDIR(mode)
            is_link = stat.S_ISLNK(mode)
            entries.append(
                RemoteEntry(
                    name=name,
                    full_path=sanitize_remote_path(posixpath.join(clean, name)),
                    is_dir=is_dir,
                    is_link=is_link,
                    size=int(a.st_size or 0),
                    mtime=float(a.st_mtime or 0),
                    permissions=mode,
                    rights_str=format_permissions(mode, is_dir=is_dir, is_link=is_link),
                    uid=int(a.st_uid or 0),
                    gid=int(a.st_gid or 0),
                )
            )
        entries.sort(key=lambda e: (not e.is_dir, e.name.lower()))
        return entries

    def statvfs_summary(self, remote_path: str = "/") -> Optional[Dict[str, int]]:
        clean = sanitize_remote_path(remote_path)
        with self._op_lock:
            if not self.sftp:
                return None
            try:
                st = self.sftp.statvfs(clean)
            except Exception:
                return None
        frsize = int(getattr(st, "f_frsize", 0) or getattr(st, "f_bsize", 4096) or 4096)
        total = int(st.f_blocks) * frsize
        avail = int(st.f_bavail) * frsize
        used = max(0, total - avail)
        return {"total_bytes": total, "free_bytes": avail, "used_bytes": used}

    def mkdir(self, remote_path: str):
        clean = sanitize_remote_path(remote_path)
        with self._op_lock:
            if not self.sftp:
                raise RuntimeError("Not connected.")
            self.sftp.mkdir(clean)
        self.audit.log("REMOTE_MKDIR", host=f"{self.host}:{self.port}", username=self.username, details=clean)

    def ensure_remote_dirs(self, remote_dir: str):
        """Creates nested remote directories safely (mkdir -p semantics)."""
        clean = sanitize_remote_path(remote_dir)
        if clean == "/":
            return
        with self._op_lock:
            if not self.sftp:
                raise RuntimeError("Not connected.")
            parts = [p for p in clean.split("/") if p]
            cur = ""
            for part in parts:
                cur = f"{cur}/{part}"
                try:
                    st = self.sftp.stat(cur)
                    if not stat.S_ISDIR(int(st.st_mode or 0)):
                        raise FileExistsError(f"Remote path conflicts with existing file: {cur}")
                except FileNotFoundError:
                    self.sftp.mkdir(cur)
                except OSError:
                    try:
                        self.sftp.mkdir(cur)
                    except OSError:
                        st2 = self.sftp.stat(cur)
                        if not stat.S_ISDIR(int(st2.st_mode or 0)):
                            raise

    def walk_remote_tree(self, remote_dir: str, max_depth: int = 16) -> Tuple[List[List[str]], List[Tuple[str, List[str], int]]]:
        """
        Safely walks a remote directory tree for recursive download.
        Rejects symlinks & traversal entry names at every level.
        Returns (rel_dir_parts_list, [(remote_file_path, rel_file_parts, size_bytes), ...]).
        """
        from ..security.path_guard import sanitize_remote_entry_name

        base_clean = sanitize_remote_path(remote_dir)
        dirs_out: List[List[str]] = []
        files_out: List[Tuple[str, List[str], int]] = []
        visited = set()

        def _walk(cur_remote: str, rel_parts: List[str], depth: int):
            if depth > max_depth or cur_remote in visited:
                return
            visited.add(cur_remote)
            for entry in self.list_dir(cur_remote):
                if entry.is_link or not is_safe_remote_type(entry.permissions):
                    continue
                clean_name = sanitize_remote_entry_name(entry.name)
                next_parts = [*rel_parts, clean_name]
                if entry.is_dir:
                    dirs_out.append(next_parts)
                    _walk(entry.full_path, next_parts, depth + 1)
                else:
                    files_out.append((entry.full_path, next_parts, entry.size))

        _walk(base_clean, [], 0)
        return dirs_out, files_out

    def rename(self, old_path: str, new_path: str):
        c_old = sanitize_remote_path(old_path)
        c_new = sanitize_remote_path(new_path)
        with self._op_lock:
            if not self.sftp:
                raise RuntimeError("Not connected.")
            try:
                self.sftp.posix_rename(c_old, c_new)
            except Exception:
                self.sftp.rename(c_old, c_new)
        self.audit.log("REMOTE_RENAME", host=f"{self.host}:{self.port}", username=self.username, details=f"{c_old} -> {c_new}")

    def delete_path(self, remote_path: str, is_dir: bool = False, recursive: bool = False):
        clean = sanitize_remote_path(remote_path)
        if clean == "/":
            raise ValueError("Refusing to delete remote root '/'.")
        with self._op_lock:
            if not self.sftp:
                raise RuntimeError("Not connected.")
            if not is_dir:
                self.sftp.remove(clean)
            elif not recursive:
                self.sftp.rmdir(clean)
            else:
                self._rmdir_recursive_unlocked(clean)
        self.audit.log("REMOTE_DELETE", host=f"{self.host}:{self.port}", username=self.username, details=clean)

    def _rmdir_recursive_unlocked(self, remote_dir: str, depth: int = 0):
        if depth > 24:
            raise RuntimeError(f"Maximum delete recursion depth exceeded at {remote_dir}")
        for attr in self.sftp.listdir_attr(remote_dir):
            name = attr.filename
            if name in (".", ".."):
                continue
            child = sanitize_remote_path(posixpath.join(remote_dir, name))
            mode = int(attr.st_mode or 0)
            if stat.S_ISLNK(mode):
                self.sftp.remove(child)
            elif stat.S_ISDIR(mode):
                self._rmdir_recursive_unlocked(child, depth + 1)
            else:
                self.sftp.remove(child)
        self.sftp.rmdir(remote_dir)

    def create_empty_remote_file(self, remote_path: str):
        clean = sanitize_remote_path(remote_path)
        with self._op_lock:
            if not self.sftp:
                raise RuntimeError("Not connected.")
            with self.sftp.open(clean, "wb"):
                pass
        self.audit.log("REMOTE_TOUCH", host=f"{self.host}:{self.port}", username=self.username, details=clean)

    def duplicate_remote_file(self, src_path: str, dst_path: str):
        c_src = sanitize_remote_path(src_path)
        c_dst = sanitize_remote_path(dst_path)
        with self._op_lock:
            if not self.sftp:
                raise RuntimeError("Not connected.")
            st = self.sftp.lstat(c_src)
            if stat.S_ISDIR(int(st.st_mode or 0)) or stat.S_ISLNK(int(st.st_mode or 0)):
                raise ValueError("Only regular remote files can be duplicated directly.")
            with self.sftp.open(c_src, "rb") as rf, self.sftp.open(c_dst, "wb") as wf:
                while True:
                    chunk = rf.read(256 * 1024)
                    if not chunk:
                        break
                    wf.write(chunk)
        self.audit.log("REMOTE_DUPLICATE", host=f"{self.host}:{self.port}", username=self.username, details=f"{c_src} -> {c_dst}")

    def compute_remote_sha256(self, remote_path: str) -> str:
        clean = sanitize_remote_path(remote_path)
        h = hashlib.sha256()
        with self._op_lock:
            if not self.sftp:
                raise RuntimeError("Not connected.")
            with self.sftp.open(clean, "rb") as rf:
                while True:
                    chunk = rf.read(256 * 1024)
                    if not chunk:
                        break
                    h.update(chunk)
        return h.hexdigest()

    def find_files(self, remote_dir: str = "/", name_pattern: str = "*", min_size: int = 0, max_depth: int = 16) -> List[RemoteEntry]:
        """Recursively searches remote directories safely without following symlinks."""
        pat = (name_pattern or "*").strip() or "*"
        if "*" not in pat and "?" not in pat:
            pat = f"*{pat}*"
        pat_low = pat.lower()
        base_clean = sanitize_remote_path(remote_dir)
        matches: List[RemoteEntry] = []
        visited = set()

        def _search(cur: str, depth: int):
            if depth > max_depth or cur in visited:
                return
            visited.add(cur)
            for ent in self.list_dir(cur):
                if ent.is_link or not is_safe_remote_type(ent.permissions):
                    continue
                if ent.is_dir:
                    _search(ent.full_path, depth + 1)
                elif ent.size >= min_size and fnmatch.fnmatch(ent.name.lower(), pat_low):
                    matches.append(ent)

        _search(base_clean, 0)
        return matches

    def chmod(self, remote_path: str, mode_octal: int):
        clean = sanitize_remote_path(remote_path)
        with self._op_lock:
            if not self.sftp:
                raise RuntimeError("Not connected.")
            self.sftp.chmod(clean, mode_octal)
        self.audit.log("REMOTE_CHMOD", host=f"{self.host}:{self.port}", username=self.username, details=f"{clean} ({oct(mode_octal)})")

    def read_text_preview(self, remote_path: str, max_bytes: int = 512 * 1024) -> Tuple[str, bool]:
        """Reads up to max_bytes of UTF-8 text from remote file for safe built-in inspection/edit."""
        clean = sanitize_remote_path(remote_path)
        with self._op_lock:
            if not self.sftp:
                raise RuntimeError("Not connected.")
            with self.sftp.open(clean, "rb") as rf:
                raw = rf.read(max_bytes + 1)
        truncated = len(raw) > max_bytes
        if truncated:
            raw = raw[:max_bytes]
        if b"\x00" in raw:
            raise ValueError("Binary file cannot be opened in text editor.")
        return raw.decode("utf-8", errors="replace"), truncated

    def write_text_file(self, remote_path: str, content: str):
        clean = sanitize_remote_path(remote_path)
        payload = content.encode("utf-8")
        with self._op_lock:
            if not self.sftp:
                raise RuntimeError("Not connected.")
            with self.sftp.open(clean, "wb") as wf:
                wf.write(payload)
        self.audit.log("REMOTE_EDIT", host=f"{self.host}:{self.port}", username=self.username, details=f"Saved {clean} ({len(payload)} bytes)")

    def upload_file(
        self,
        local_path: str,
        remote_dir: str,
        remote_filename: Optional[str] = None,
        progress_cb: Optional[Callable[[int, int], None]] = None,
        cancel_flag: Optional[threading.Event] = None,
        pause_event: Optional[threading.Event] = None,
        sftp_channel: Optional[paramiko.SFTPClient] = None,
        overwrite_mode: str = "overwrite",
        speed_limit_kbps: int = 0,
        preserve_mtime: bool = True,
        overwrite_prompt: Optional[Callable[[str, str, int, int], str]] = None,
    ) -> str:
        """Uploads a local file with overwrite policy, optional speed limit, mtime preservation & SHA-256."""
        if not os.path.isfile(local_path):
            raise FileNotFoundError(local_path)
        fname = remote_filename or os.path.basename(local_path)
        clean_rdir = sanitize_remote_path(remote_dir)
        clean_remote = sanitize_remote_path(posixpath.join(clean_rdir, fname))
        src_st = os.stat(local_path)
        total_size = src_st.st_size
        local_sha = compute_file_sha256(local_path)

        ch = sftp_channel or self.open_worker_sftp()
        own_ch = sftp_channel is None
        try:
            def _remote_exists(candidate_name: str) -> bool:
                try:
                    ch.lstat(sanitize_remote_path(posixpath.join(clean_rdir, candidate_name)))
                    return True
                except OSError:
                    return False

            if overwrite_mode in ("ask", "skip", "if_newer", "rename_auto"):
                try:
                    dst_st = ch.lstat(clean_remote)
                    action = _decide_conflict_action(
                        overwrite_mode,
                        "UPLOAD",
                        fname,
                        total_size,
                        src_st.st_mtime,
                        int(dst_st.st_size or 0),
                        float(dst_st.st_mtime or 0),
                        overwrite_prompt,
                    )
                    if action == "skip":
                        if progress_cb:
                            progress_cb(total_size, total_size)
                        self.audit.log("FILE_UPLOAD_SKIPPED", host=f"{self.host}:{self.port}", username=self.username, sha256=local_sha, details=f"Skipped existing {clean_remote}")
                        return local_sha
                    if action == "rename_auto":
                        fname = _auto_rename_suffix(fname, _remote_exists)
                        clean_remote = sanitize_remote_path(posixpath.join(clean_rdir, fname))
                except OSError:
                    pass

            with open(local_path, "rb") as src_f, ch.open(clean_remote, "wb") as dst_f:
                dst_f.set_pipelined(True)
                stream_transfer_chunks(
                    src_f,
                    dst_f,
                    total_size,
                    "Upload",
                    speed_limit_kbps=speed_limit_kbps,
                    progress_cb=progress_cb,
                    cancel_flag=cancel_flag,
                    pause_event=pause_event,
                )
            if preserve_mtime:
                try:
                    ch.utime(clean_remote, (src_st.st_atime, src_st.st_mtime))
                except Exception:
                    pass
            self.audit.log(
                "FILE_UPLOAD",
                host=f"{self.host}:{self.port}",
                username=self.username,
                sha256=local_sha,
                details=f"{local_path} -> {clean_remote} ({total_size} bytes)",
            )
            return local_sha
        except Exception as exc:
            self.audit.log(
                "FILE_UPLOAD_FAIL",
                host=f"{self.host}:{self.port}",
                username=self.username,
                details=f"{clean_remote}: {exc}",
                status="FAIL",
            )
            raise
        finally:
            if own_ch:
                try:
                    ch.close()
                except Exception:
                    pass

    def download_file(
        self,
        remote_path: str,
        local_dest_dir: str,
        local_filename: Optional[str] = None,
        progress_cb: Optional[Callable[[int, int], None]] = None,
        cancel_flag: Optional[threading.Event] = None,
        pause_event: Optional[threading.Event] = None,
        sftp_channel: Optional[paramiko.SFTPClient] = None,
        overwrite_mode: str = "overwrite",
        speed_limit_kbps: int = 0,
        preserve_mtime: bool = True,
        overwrite_prompt: Optional[Callable[[str, str, int, int], str]] = None,
    ) -> Tuple[str, str]:
        """
        Safely downloads a remote file into local_dest_dir using:
          1. Traversal defense (safe_local_join rejects '..' / drive prefixes / reserved names)
          2. Regular-file validation (rejects symlinks/devices)
          3. Overwrite policy enforcement (overwrite / ask / skip / if_newer / rename_auto)
          4. Atomic temp file (.osipart) renamed only upon clean completion
          5. Local SHA-256 verification logged into audit trail
        Returns (final_local_path, sha256_hex).
        """
        clean_remote = sanitize_remote_path(remote_path)
        entry_name = local_filename or posixpath.basename(clean_remote)
        target_path = safe_local_join(local_dest_dir, entry_name)
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        part_path = f"{target_path}.{secrets.token_hex(4)}.osipart"

        ch = sftp_channel or self.open_worker_sftp()
        own_ch = sftp_channel is None
        received = 0
        try:
            st = ch.lstat(clean_remote)
            if not is_safe_remote_type(int(st.st_mode or 0)) or stat.S_ISDIR(int(st.st_mode or 0)):
                raise ValueError(f"Unsafe or non-regular remote file rejected: {clean_remote}")
            total_size = int(st.st_size or 0)
            remote_mtime = float(getattr(st, "st_mtime", 0) or 0)

            if os.path.exists(target_path):
                dst_st = os.stat(target_path)
                action = _decide_conflict_action(
                    overwrite_mode,
                    "DOWNLOAD",
                    entry_name,
                    total_size,
                    remote_mtime,
                    dst_st.st_size,
                    dst_st.st_mtime,
                    overwrite_prompt,
                )
                if action == "skip":
                    existing_sha = compute_file_sha256(target_path) if os.path.isfile(target_path) else ""
                    if progress_cb:
                        progress_cb(total_size, total_size)
                    self.audit.log("FILE_DOWNLOAD_SKIPPED", host=f"{self.host}:{self.port}", username=self.username, sha256=existing_sha, details=f"Skipped existing {target_path}")
                    return target_path, existing_sha
                if action == "rename_auto":
                    renamed = _auto_rename_suffix(
                        entry_name,
                        lambda cand: os.path.exists(safe_local_join(local_dest_dir, cand)),
                    )
                    target_path = safe_local_join(local_dest_dir, renamed)
                    part_path = f"{target_path}.{secrets.token_hex(4)}.osipart"

            with ch.open(clean_remote, "rb") as src_f, open(part_path, "wb") as dst_f:
                received = stream_transfer_chunks(
                    src_f,
                    dst_f,
                    total_size,
                    "Download",
                    speed_limit_kbps=speed_limit_kbps,
                    progress_cb=progress_cb,
                    cancel_flag=cancel_flag,
                    pause_event=pause_event,
                )
            file_sha = compute_file_sha256(part_path)
            os.replace(part_path, target_path)
            if preserve_mtime and remote_mtime > 0:
                try:
                    os.utime(target_path, (remote_mtime, remote_mtime))
                except OSError:
                    pass
            self.audit.log(
                "FILE_DOWNLOAD",
                host=f"{self.host}:{self.port}",
                username=self.username,
                sha256=file_sha,
                details=f"{clean_remote} -> {target_path} ({received} bytes)",
            )
            return target_path, file_sha
        except Exception as exc:
            if os.path.exists(part_path):
                try:
                    os.remove(part_path)
                except Exception:
                    pass
            self.audit.log(
                "FILE_DOWNLOAD_FAIL",
                host=f"{self.host}:{self.port}",
                username=self.username,
                details=f"{clean_remote}: {exc}",
                status="FAIL",
            )
            raise
        finally:
            if own_ch:
                try:
                    ch.close()
                except Exception:
                    pass

    def compare_directories(self, local_dir: str, remote_dir: str) -> Dict[str, List[Dict[str, Any]]]:
        """Compares local_dir and remote_dir for WinSCP-style Sync Preview."""
        local_files: Dict[str, Tuple[int, float]] = {}
        for name in os.listdir(local_dir):
            full = os.path.join(local_dir, name)
            if os.path.isfile(full):
                st = os.stat(full)
                local_files[name] = (st.st_size, st.st_mtime)

        remote_entries = {e.name: e for e in self.list_dir(remote_dir) if not e.is_dir}
        to_upload: List[Dict[str, Any]] = []
        to_download: List[Dict[str, Any]] = []
        identical: List[str] = []

        for name, (lsize, lmtime) in local_files.items():
            re_entry = remote_entries.get(name)
            if not re_entry:
                to_upload.append({"name": name, "reason": "Missing on server", "size": lsize})
            elif re_entry.size != lsize or lmtime > re_entry.mtime + 2:
                to_upload.append({"name": name, "reason": "Local newer / size changed", "size": lsize})
            else:
                identical.append(name)

        for name, re_entry in remote_entries.items():
            if name not in local_files:
                to_download.append({"name": name, "reason": "Missing locally", "size": re_entry.size})

        return {"to_upload": to_upload, "to_download": to_download, "identical": identical}
