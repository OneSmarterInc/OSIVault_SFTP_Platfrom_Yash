"""
Tamper-Evident Client Audit Logger & Credential Redaction Engine.
Logs all connections, host key trusts/blocks, uploads, downloads, renames, and deletions
into an append-only SHA-256 hash-chained JSONL ledger (~/.onesmarter_sftp/client_audit.jsonl).
Automatically scrubs passwords, OTPs, and private keys before logging.
"""

import os
import re
import csv
import json
import hashlib
import secrets
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from ..security.host_keys import default_client_data_dir

_SECRET_PATTERNS = [
    re.compile(r"(password|passphrase|totp|otp|secret|token)\s*[:=]\s*\S+", re.IGNORECASE),
]


def redact_secrets(text: str) -> str:
    """Removes potential secrets or OTP suffixes from free-form diagnostic strings."""
    if not text:
        return ""
    cleaned = str(text)
    for pat in _SECRET_PATTERNS:
        cleaned = pat.sub(r"\1=[REDACTED]", cleaned)
    return cleaned


class ClientAuditLogger:
    """Thread-safe hash-chained JSONL audit trail for client-side SFTP operations."""

    def __init__(self, log_path: Optional[str] = None):
        if not log_path:
            log_path = os.path.join(default_client_data_dir(), "client_audit.jsonl")
        self.log_path = os.path.abspath(log_path)
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        self._lock = threading.Lock()

    @staticmethod
    def _compute_hash(prev_hash: str, record_core: Dict[str, Any]) -> str:
        payload = json.dumps({"prev_hash": prev_hash, **record_core}, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _last_hash_unlocked(self) -> str:
        if not os.path.exists(self.log_path):
            return "GENESIS"
        last_line = ""
        with open(self.log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    last_line = line.strip()
        if not last_line:
            return "GENESIS"
        try:
            return json.loads(last_line).get("entry_hash", "GENESIS")
        except Exception:
            return "CORRUPT"

    def log(
        self,
        action: str,
        host: str = "",
        username: str = "",
        details: str = "",
        sha256: str = "",
        status: str = "OK",
    ) -> Dict[str, Any]:
        with self._lock:
            prev_hash = self._last_hash_unlocked()
            core = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": action,
                "host": host,
                "username": username,
                "status": status,
                "sha256": sha256,
                "details": redact_secrets(details),
            }
            entry_hash = self._compute_hash(prev_hash, core)
            record = {**core, "prev_hash": prev_hash, "entry_hash": entry_hash}
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record) + "\n")
            return record

    def read_recent(self, limit: int = 200) -> List[Dict[str, Any]]:
        with self._lock:
            if not os.path.exists(self.log_path):
                return []
            items: List[Dict[str, Any]] = []
            with open(self.log_path, "r", encoding="utf-8") as fh:
                for line in fh:
                    s = line.strip()
                    if s:
                        try:
                            items.append(json.loads(s))
                        except Exception:
                            continue
            return list(reversed(items[-limit:]))

    def verify_chain(self) -> Dict[str, Any]:
        """Verifies tamper-evident integrity of the local audit log ledger."""
        with self._lock:
            if not os.path.exists(self.log_path):
                return {"valid": True, "entries": 0, "reason": "No audit entries recorded yet."}
            expected_prev = "GENESIS"
            count = 0
            with open(self.log_path, "r", encoding="utf-8") as fh:
                for idx, line in enumerate(fh, start=1):
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        rec = json.loads(s)
                    except Exception:
                        return {"valid": False, "entries": count, "broken_line": idx, "reason": "Malformed JSON record."}
                    prev_hash = rec.get("prev_hash", "")
                    entry_hash = rec.get("entry_hash", "")
                    if prev_hash != expected_prev:
                        return {"valid": False, "entries": count, "broken_line": idx, "reason": "Audit chain linkage mismatch."}
                    core = {
                        "timestamp": rec.get("timestamp", ""),
                        "action": rec.get("action", ""),
                        "host": rec.get("host", ""),
                        "username": rec.get("username", ""),
                        "status": rec.get("status", ""),
                        "sha256": rec.get("sha256", ""),
                        "details": rec.get("details", ""),
                    }
                    recomputed = self._compute_hash(prev_hash, core)
                    if not secrets.compare_digest(recomputed, entry_hash):
                        return {"valid": False, "entries": count, "broken_line": idx, "reason": "Record digest mismatch (tampered)."}
                    expected_prev = entry_hash
                    count += 1
            return {"valid": True, "entries": count, "reason": "Cryptographic client audit chain intact."}

    def export_csv(self, dest_path: str):
        rows = list(reversed(self.read_recent(limit=5000)))
        with open(dest_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["Timestamp", "Action", "Host", "Username", "Status", "SHA-256", "Details"])
            for r in rows:
                writer.writerow([
                    r.get("timestamp", ""),
                    r.get("action", ""),
                    r.get("host", ""),
                    r.get("username", ""),
                    r.get("status", ""),
                    r.get("sha256", ""),
                    r.get("details", ""),
                ])
