"""
Strict TOFU (Trust On First Use) SSH Host-Key Manager.
Defends clients against Man-in-the-Middle (MITM) attacks:
  - Computes SHA-256 fingerprint of remote server key.
  - Verifies against client known_hosts store (~/.onesmarter_sftp/known_hosts).
  - Hard-blocks connections if a previously trusted host presents a CHANGED key!
"""

import os
import base64
import hashlib
from enum import Enum
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional
import paramiko


class HostKeyDecision(Enum):
    TRUSTED = "trusted"
    NEW_HOST = "new_host"
    MISMATCH = "mismatch"


class HostKeyMismatchError(SecurityError if hasattr(__builtins__, "SecurityError") else Exception):
    """Raised when remote host key differs from stored trusted key (possible MITM)."""

    def __init__(self, host_key_id: str, expected_fp: str, received_fp: str):
        self.host_key_id = host_key_id
        self.expected_fp = expected_fp
        self.received_fp = received_fp
        super().__init__(
            f"SECURITY ALERT: Host key changed for {host_key_id}! "
            f"Expected {expected_fp}, got {received_fp}."
        )


@dataclass
class HostVerificationResult:
    decision: HostKeyDecision
    host_id: str
    key_type: str
    fingerprint_sha256: str
    expected_fingerprint: Optional[str] = None


def get_key_sha256_fingerprint(pkey: paramiko.PKey) -> str:
    """Returns OpenSSH-compatible SHA256:... fingerprint for a Paramiko public key."""
    digest = hashlib.sha256(pkey.asbytes()).digest()
    b64 = base64.b64encode(digest).decode("ascii").rstrip("=")
    return f"SHA256:{b64}"


def default_client_data_dir() -> str:
    """Returns per-user secure configuration directory (~/.onesmarter_sftp) with fallback."""
    candidates = []
    env_dir = os.environ.get("ONESMARTER_SFTP_HOME")
    if env_dir:
        candidates.append(os.path.abspath(env_dir))
    candidates.append(os.path.join(os.path.expanduser("~"), ".onesmarter_sftp"))
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        candidates.append(os.path.join(local_app, "OneSmarterSFTP"))
    import tempfile
    candidates.append(os.path.join(tempfile.gettempdir(), "onesmarter_sftp"))

    for base in candidates:
        try:
            os.makedirs(base, exist_ok=True)
            return base
        except OSError:
            continue
    raise PermissionError("Unable to create a writable OneSmarter SFTP configuration directory.")


class HostKeyManager:
    """Manages strict TOFU SSH host key verification and known_hosts persistence."""

    def __init__(self, known_hosts_path: Optional[str] = None):
        if not known_hosts_path:
            known_hosts_path = os.path.join(default_client_data_dir(), "known_hosts")
        self.known_hosts_path = os.path.abspath(known_hosts_path)
        os.makedirs(os.path.dirname(self.known_hosts_path), exist_ok=True)

    @staticmethod
    def format_host_id(host: str, port: int) -> str:
        clean_host = host.strip().lower()
        return clean_host if int(port) == 22 else f"[{clean_host}]:{int(port)}"

    def load_known_hosts(self) -> paramiko.HostKeys:
        hk = paramiko.HostKeys()
        if os.path.exists(self.known_hosts_path):
            hk.load(self.known_hosts_path)
        return hk

    def inspect_host_key(self, host: str, port: int, server_key: paramiko.PKey) -> HostVerificationResult:
        """Checks remote server_key against stored known_hosts without auto-accepting unknown hosts."""
        host_id = self.format_host_id(host, port)
        key_type = server_key.get_name()
        fp = get_key_sha256_fingerprint(server_key)

        hk = self.load_known_hosts()
        entry = hk.lookup(host_id)
        if not entry or key_type not in entry:
            return HostVerificationResult(
                decision=HostKeyDecision.NEW_HOST,
                host_id=host_id,
                key_type=key_type,
                fingerprint_sha256=fp,
            )

        stored_key = entry[key_type]
        stored_fp = get_key_sha256_fingerprint(stored_key)
        if stored_key.asbytes() == server_key.asbytes():
            return HostVerificationResult(
                decision=HostKeyDecision.TRUSTED,
                host_id=host_id,
                key_type=key_type,
                fingerprint_sha256=fp,
                expected_fingerprint=stored_fp,
            )

        return HostVerificationResult(
            decision=HostKeyDecision.MISMATCH,
            host_id=host_id,
            key_type=key_type,
            fingerprint_sha256=fp,
            expected_fingerprint=stored_fp,
        )

    def trust_host_key(self, host: str, port: int, server_key: paramiko.PKey):
        """Persists user-approved host key to known_hosts with restricted file permissions."""
        host_id = self.format_host_id(host, port)
        hk = self.load_known_hosts()
        hk.add(host_id, server_key.get_name(), server_key)
        hk.save(self.known_hosts_path)
        try:
            os.chmod(self.known_hosts_path, 0o600)
        except OSError:
            pass

    def list_trusted_hosts(self) -> List[Dict[str, str]]:
        """Returns list of saved trusted hosts with algorithms and SHA-256 fingerprints."""
        hk = self.load_known_hosts()
        rows: List[Dict[str, str]] = []
        for host_id, key_map in hk.items():
            for key_type, pkey in key_map.items():
                rows.append({
                    "host_id": host_id,
                    "key_type": key_type,
                    "fingerprint": get_key_sha256_fingerprint(pkey),
                })
        return rows

    def remove_host_key(self, host_id: str, key_type: Optional[str] = None) -> bool:
        """Removes a trusted host key (used after legitimate cloud server key rotation)."""
        hk = self.load_known_hosts()
        if host_id not in hk:
            return False
        if key_type:
            sub = hk.get(host_id)
            if not sub or key_type not in sub:
                return False
            del sub[key_type]
            if not sub:
                del hk[host_id]
        else:
            del hk[host_id]
        hk.save(self.known_hosts_path)
        return True

    def verify_or_prompt(
        self,
        host: str,
        port: int,
        server_key: paramiko.PKey,
        prompt_callback: Optional[Callable[[HostVerificationResult], bool]] = None,
    ) -> HostVerificationResult:
        """
        Enforces strict host-key verification:
          - TRUSTED: proceeds silently.
          - MISMATCH: immediately raises HostKeyMismatchError (never auto-overrides).
          - NEW_HOST: invokes prompt_callback; saves & proceeds only if approved.
        """
        result = self.inspect_host_key(host, port, server_key)
        if result.decision == HostKeyDecision.TRUSTED:
            return result
        if result.decision == HostKeyDecision.MISMATCH:
            raise HostKeyMismatchError(
                result.host_id,
                result.expected_fingerprint or "",
                result.fingerprint_sha256,
            )
        approved = bool(prompt_callback(result)) if prompt_callback else False
        if not approved:
            raise PermissionError(f"User declined trusting SSH host key for {result.host_id} ({result.fingerprint_sha256}).")
        self.trust_host_key(host, port, server_key)
        return result
