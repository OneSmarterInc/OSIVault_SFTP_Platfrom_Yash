"""Path-safe manifest loader and artifact resolver for OneSmarter SFTP Desktop Client."""

import hmac
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from django.conf import settings

ALLOWED_PLATFORMS = ("windows", "macos", "linux")

PLATFORM_DETAILS: Dict[str, Dict[str, Any]] = {
    "windows": {
        "short_name": "Windows",
        "arch": "x64 Standalone Native EXE",
        "requirements": "Windows 10 / 11 (64-bit) — No Python required",
        "verify_cmd": "Get-FileHash .\\OneSmarter-SFTP-Client.exe -Algorithm SHA256",
        "install_steps": [
            "Download OneSmarter-SFTP-Client.exe from the button above.",
            "Optionally verify the SHA-256 digest in PowerShell.",
            "Double-click OneSmarter-SFTP-Client.exe to launch immediately.",
        ],
    },
    "macos": {
        "short_name": "macOS",
        "arch": "Apple Silicon & Intel (.tar.gz + .app builder)",
        "requirements": "macOS 12+ with Python 3.10+ for native .app bundle build",
        "verify_cmd": "shasum -a 256 OneSmarter-SFTP-Client-macOS.tar.gz",
        "install_steps": [
            "Extract: tar -xzf OneSmarter-SFTP-Client-macOS.tar.gz && cd OneSmarter-SFTP-Client",
            "Run ./sftp_client/packaging/build_macos.sh for native .app bundle.",
            "Or launch directly: pip3 install -r sftp_client/requirements.txt && python3 -m sftp_client",
        ],
    },
    "linux": {
        "short_name": "Linux",
        "arch": "Ubuntu / Debian / RHEL (.tar.gz + binary builder)",
        "requirements": "Linux x86_64/ARM64 + Python 3.10+ & python3-tk",
        "verify_cmd": "sha256sum OneSmarter-SFTP-Client-Linux.tar.gz",
        "install_steps": [
            "Extract: tar -xzf OneSmarter-SFTP-Client-Linux.tar.gz && cd OneSmarter-SFTP-Client",
            "Run ./sftp_client/packaging/build_linux.sh to build standalone executable.",
            "Or launch directly: pip3 install -r sftp_client/requirements.txt && python3 -m sftp_client",
        ],
    },
}


def _human_size(num: int) -> str:
    val = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024 or unit == "GB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{val:.1f} GB"


def load_release_manifest() -> Dict[str, Any]:
    rel_dir = Path(settings.SFTP_CLIENT_RELEASES_DIR).resolve()
    manifest_file = rel_dir / "manifest.json"
    if not manifest_file.is_file():
        return {"version": "1.0.0", "company": "OneSmarter", "website": "https://www.onesmarter.com/", "platforms": {}}
    with open(manifest_file, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return data if isinstance(data, dict) else {"platforms": {}}


def get_release_catalog(download_counts: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    raw = load_release_manifest()
    counts = download_counts or {}
    platforms_out: List[Dict[str, Any]] = []
    rel_dir = Path(settings.SFTP_CLIENT_RELEASES_DIR).resolve()

    for key in ALLOWED_PLATFORMS:
        spec = (raw.get("platforms") or {}).get(key)
        if not isinstance(spec, dict):
            continue
        fn = os.path.basename(str(spec.get("filename") or ""))
        file_path = (rel_dir / fn).resolve()
        available = bool(fn and file_path.is_file() and os.path.commonpath([str(rel_dir), str(file_path)]) == str(rel_dir))
        size_bytes = file_path.stat().st_size if available else int(spec.get("size_bytes") or 0)
        extra = PLATFORM_DETAILS[key]
        platforms_out.append(
            {
                "platform": key,
                "short_name": extra["short_name"],
                "os_label": spec.get("os_label", extra["short_name"]),
                "arch": extra["arch"],
                "package_type": spec.get("package_type", ""),
                "filename": fn,
                "size_bytes": size_bytes,
                "size_human": _human_size(size_bytes),
                "sha256": str(spec.get("sha256") or ""),
                "launch_hint": str(spec.get("launch_hint") or ""),
                "requirements": extra["requirements"],
                "verify_cmd": extra["verify_cmd"],
                "install_steps": extra["install_steps"],
                "available": available,
                "download_count": int(counts.get(key, 0)),
                "download_url": f"/api/v1/releases/download/{key}/",
            }
        )

    return {
        "version": raw.get("version", "1.0.0"),
        "company": raw.get("company", "OneSmarter"),
        "website": raw.get("website", "https://www.onesmarter.com/"),
        "releases": platforms_out,
        "highlights": [
            "WinSCP-Grade Dual-Pane Explorer (Local <-> Encrypted Remote Vault)",
            "Strict TOFU SHA-256 SSH Host Key Pinning + MITM Rejection",
            "Password + RFC 6238 TOTP 2FA & Ed25519/ECDSA/RSA Private Keys",
            "OS Credential Vault (Keyring) + Zero Plaintext Secrets on Disk",
            "Recursive Folder Sync, Compare Diffs & Tamper-Evident Audit Ledger",
        ],
    }


def resolve_release_file(platform_key: str) -> Optional[Tuple[Path, str, str]]:
    """Safely resolves allowlisted artifact path without any path traversal risk."""
    clean_key = (platform_key or "").strip().lower()
    if clean_key not in ALLOWED_PLATFORMS:
        return None
    raw = load_release_manifest()
    spec = (raw.get("platforms") or {}).get(clean_key)
    if not isinstance(spec, dict):
        return None
    fn = os.path.basename(str(spec.get("filename") or ""))
    if not fn:
        return None
    rel_dir = Path(settings.SFTP_CLIENT_RELEASES_DIR).resolve()
    target = (rel_dir / fn).resolve()
    if os.path.commonpath([str(rel_dir), str(target)]) != str(rel_dir) or not target.is_file():
        return None
    return target, fn, str(spec.get("sha256") or "")


def verify_checksum_against_manifest(platform_key: str, candidate_sha256: str) -> Dict[str, Any]:
    resolved = resolve_release_file(platform_key)
    if not resolved:
        return {"valid": False, "matched": False, "reason": "Unsupported or unavailable release platform."}
    _path, fn, official_sha = resolved
    cleaned = (candidate_sha256 or "").strip().lower()
    if len(cleaned) != 64 or any(c not in "0123456789abcdef" for c in cleaned):
        return {"valid": False, "matched": False, "reason": "Provide a valid 64-character hexadecimal SHA-256 hash."}
    matched = bool(official_sha) and hmac.compare_digest(cleaned, official_sha.lower())
    return {
        "valid": True,
        "matched": matched,
        "platform": platform_key,
        "filename": fn,
        "expected_sha256": official_sha.lower(),
        "provided_sha256": cleaned,
        "reason": "Exact SHA-256 cryptographic match verified." if matched else "SHA-256 mismatch — do not run unverified binaries.",
    }
