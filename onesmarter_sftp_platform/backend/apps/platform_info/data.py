"""Structured catalog data and knowledge responses for OneSmarter Secure SFTP Platform."""

from typing import Dict

PLATFORM_OVERVIEW = {
    "brand": {
        "name": "OneSmarter",
        "product": "OneSmarter Secure SFTP Vault & Orchestration Platform",
        "tagline": "Secure Platforms, Practical AI, Trusted Execution",
        "website": "https://www.onesmarter.com/",
    },
    "awards": [
        {"title": "Leader", "season": "ENTERPRISE MFT", "accent": "#e11d48"},
        {"title": "Zero-Trust", "season": "AES-256-GCM VAULT", "accent": "#7c3aed"},
        {"title": "Best Security", "season": "STRICT TOFU SSH2", "accent": "#f59e0b"},
        {"title": "Fast Setup", "season": "NATIVE .EXE CLIENT", "accent": "#0d9488"},
        {"title": "Audit Ready", "season": "SHA-256 LEDGER", "accent": "#2563eb"},
    ],
    "pillars": [
        {
            "id": "vault",
            "tab": "Zero-Trust SFTP Server",
            "title": "Tenant-Isolated SFTP Gateway with At-Rest AES-256-GCM",
            "summary": "Every uploaded file is transparently encrypted inside per-tenant chroot vaults before hitting disk. Raw server disks never expose readable plaintext.",
            "bullets": [
                "Paramiko/AsyncSSH SFTP-v3 subsystem listening on dedicated port 2222",
                "Envelope encryption with unique per-file nonces & hardware-backed key wrapping",
                "Strict RFC 6238 TOTP 2FA + Ed25519/ECDSA/RSA SSH public-key authentication",
                "Tamper-evident hash-chained JSONL audit log with instant anomaly detection",
            ],
            "metrics": {"Encryption": "AES-256-GCM", "Auth": "SSH Key + 2FA", "Integrity": "Hash-Chained"},
        },
        {
            "id": "client",
            "tab": "Native Desktop Client",
            "title": "WinSCP-Grade Dual-Pane Native Application for Windows, macOS & Linux",
            "summary": "No third-party tools needed. Ship your users a branded, zero-trust desktop SFTP client engineered for speed, security, and HIPAA/EDI workflows.",
            "bullets": [
                "Instant tab switching (<15ms), dual-pane Local <-> Remote browser, draggable splitters",
                "Recursive folder upload/download, Synchronized Browsing, Compare Diffs & Find Files",
                "Overwrite policies (Overwrite, Ask, If Newer, Skip, Auto Rename) + speed throttling",
                "OS Credential Vault (Keyring) storage — zero plaintext passwords saved in JSON profiles",
            ],
            "metrics": {"Tab Switch": "<15ms", "Host Verification": "Strict TOFU", "Transfer Atomic": ".osipart + SHA-256"},
        },
        {
            "id": "orchestration",
            "tab": "MFT & EDI Orchestration",
            "title": "Built for Healthcare X12 834/835, FinTech Batches & Regulated Transfers",
            "summary": "Replace fragmented legacy FTP scripts and manual file-sharing tools with unified orchestration, automated backups, and real-time visibility.",
            "bullets": [
                "Live web portal monitoring active vaults, storage quotas, and audit events",
                "Multi-worker queued transfers with Pause, Resume, Retry, and ETA calculation",
                "SHA-256 checksum verification across both client transfers and vault backups",
                "Cloud-ready Docker, AWS EC2, Oracle Cloud, and Windows Server deployments",
            ],
            "metrics": {"Workloads": "EDI 834 / CSV / JSON", "Deployment": "Cloud / On-Prem", "Retention": "Verified Backups"},
        },
        {
            "id": "governance",
            "tab": "Superuser & Audit",
            "title": "Ephemeral Superuser Governance & Cryptographic Compliance",
            "summary": "Enforce least privilege cleanly: designated superusers inspect encrypted vault records inside zero-wiped RAM buffers without leaving temp leaks.",
            "bullets": [
                "Strict max-3 superuser policy with PBKDF2 + TOTP MFA challenge",
                "0x00 memory zero-wipe on viewer close with immutable audit event emission",
                "CLI preflight diagnostics + SHA-256 manifest-verified archive backups",
                "Exportable CSV audit trails ready for HIPAA, SOC 2, and ISO 27001 auditors",
            ],
            "metrics": {"Audit Chain": "SHA-256 Linked", "Export": "CSV & JSONL", "Compliance": "HIPAA / SOC 2"},
        },
    ],
    "integrations": [
        {"category": "Protocols", "name": "SSH2 / SFTP-v3", "desc": "Strict host-key verification with Curve25519 & AES-GCM/CTR ciphers."},
        {"category": "Identity", "name": "Password + TOTP 2FA", "desc": "Keyboard-interactive MFA challenge & hardware-compatible TOTP."},
        {"category": "Keys", "name": "Ed25519 / ECDSA / RSA", "desc": "Passphrase-protected private keys for zero-password automation."},
        {"category": "Cloud", "name": "AWS, Docker & Linux VPS", "desc": "Turnkey systemd, Nginx reverse proxy, and hardened containers."},
        {"category": "Secrets", "name": "OS Native Keyring", "desc": "Windows Credential Locker, macOS Keychain & Linux Secret Service."},
        {"category": "Verification", "name": "SHA-256 & Webhooks", "desc": "End-to-end cryptographic verification from upload to vault backup."},
    ],
    "pricing": [
        {
            "name": "Vault Starter",
            "badge": "Developers & SMB",
            "monthly": 0,
            "annual": 0,
            "unit": "Free Self-Hosted",
            "features": [
                "Up to 10 isolated SFTP tenant vaults",
                "OneSmarter Native Desktop Client (.exe / macOS / Linux)",
                "AES-256-GCM at-rest vault encryption",
                "Strict TOFU host-key verification & SHA-256 transfers",
            ],
            "cta": "Download Desktop Client",
            "highlight": False,
        },
        {
            "name": "Enterprise MFT",
            "badge": "Most Popular",
            "monthly": 299,
            "annual": 249,
            "unit": "per cluster / month",
            "features": [
                "Unlimited tenant SFTP vaults & dynamic quotas",
                "Branded WinSCP-grade desktop client distribution",
                "Enforced RFC 6238 TOTP 2FA & SSH Key policies",
                "Tamper-evident SHA-256 Audit Ledger + CSV compliance export",
                "Ephemeral Superuser RAM viewer + verified cloud backups",
            ],
            "cta": "Start 7-Day Free Trial",
            "highlight": True,
        },
        {
            "name": "Regulated Dedicated VPC",
            "badge": "Healthcare & Finance",
            "monthly": 799,
            "annual": 679,
            "unit": "custom SLA",
            "features": [
                "Dedicated AWS / Azure / On-Prem single-tenant cluster",
                "HIPAA BAA, SOC 2 Type II & ISO 27001 audit readiness pack",
                "Custom EDI 834/835 pipelines & webhook automation",
                "24/7 Zero-Trust Security Engineer onboarding support",
            ],
            "cta": "Contact Sales",
            "highlight": False,
        },
    ],
    "comparison_matrix": [
        {"capability": "At-Rest File Encryption", "legacy": "Plaintext files on disk", "onesmarter": "AES-256-GCM envelope per-file encryption"},
        {"capability": "Desktop SFTP Client", "legacy": "Third-party tool installation required", "onesmarter": "Branded standalone .exe / macOS / Linux client"},
        {"capability": "SSH Host Verification", "legacy": "Users click past unknown key warnings", "onesmarter": "Strict TOFU SHA-256 pinning + MITM auto-block"},
        {"capability": "Saved Credentials", "legacy": "Plaintext INI / XML / Registry risk", "onesmarter": "OS Native Keyring (zero plaintext on disk)"},
        {"capability": "Audit & Forensics", "legacy": "Mutable plain text log files", "onesmarter": "SHA-256 hash-chained JSONL + CSV export"},
        {"capability": "Privileged File Inspection", "legacy": "Permanent temp copies left behind", "onesmarter": "Ephemeral zero-wiped RAM viewer (max-3 policy)"},
    ],
    "use_cases": [
        {
            "industry": "Healthcare & HIPAA EDI",
            "title": "Automated X12 834 / 835 Partner Exchanges",
            "metric": "100% Encrypted Chroot",
            "summary": "Isolate clearinghouses, payers, and providers inside strict tenant vaults with immutable audit proof for every transfer.",
        },
        {
            "industry": "FinTech & Payments",
            "title": "High-Trust Settlement & Reconciliation Batches",
            "metric": "SHA-256 Atomic Verification",
            "summary": "Eliminate partial-write corruption using .osipart atomic staging and end-to-end SHA-256 checksum receipts.",
        },
        {
            "industry": "Enterprise IT & DevSecOps",
            "title": "Turnkey Cloud & Hybrid MFT Replacement",
            "metric": "< 5 Min Rollout",
            "summary": "Ship one standardized desktop SFTP binary across Windows, macOS, and Linux teams without configuring third-party tools.",
        },
    ],
    "release_notes": [
        {
            "version": "1.0.0",
            "date": "2026-12-03",
            "tag": "Enterprise GA",
            "items": [
                "WinSCP-grade dual-pane explorer with <15ms native tab switching and draggable splitters",
                "Strict TOFU SSH host key manager, Password + RFC 6238 TOTP 2FA, and Ed25519/ECDSA/RSA keys",
                "Recursive folder upload/download, Synchronized Browsing, Compare Diffs (Shift+F2), and Find Files (Ctrl+F)",
                "Overwrite conflict engine (Overwrite / Ask / If Newer / Skip / Auto Rename) + speed throttling",
            ],
        }
    ],
    "faqs": [
        {
            "q": "Do our partners or employees need to install WinSCP or Python separately?",
            "a": "No. Windows users download a single signed standalone OneSmarter-SFTP-Client.exe with all cryptographic and UI runtimes embedded. macOS and Linux teams receive packaged source archives with one-command build scripts.",
        },
        {
            "q": "How does OneSmarter prevent Man-in-the-Middle (MITM) SFTP attacks?",
            "a": "Every connection verifies the SSH server host key fingerprint against known_hosts using strict TOFU. If a server fingerprint changes unexpectedly, the client immediately blocks the handshake and raises a MITM security alert.",
        },
        {
            "q": "Where are saved SFTP site passwords stored?",
            "a": "Passwords never touch profiles.json or plaintext config files. When 'Save Password' is checked, secrets are written strictly to the operating system's native Credential Locker / Keychain via keyring.",
        },
        {
            "q": "Can we deploy both the SFTP Vault and this Portal on AWS or Docker?",
            "a": "Yes. Both services are containerized and cloud-ready with automated health checks, SHA-256 release manifests, and Nginx/TLS reverse proxy templates.",
        },
    ],
}


def answer_platform_question(question: str) -> Dict[str, object]:
    q = (question or "").strip().lower()
    if any(k in q for k in ("download", "windows", "exe", "mac", "linux", "install", "client")):
        return {
            "answer": (
                "Scroll to the 'Desktop Client Download Hub' section below to download the signed standalone "
                "OneSmarter-SFTP-Client.exe for Windows 10/11 (no Python install required), or the cross-platform "
                "macOS/Linux .tar.gz bundles with native build scripts. Every binary includes a SHA-256 checksum verifier."
            ),
            "suggested_actions": ["Jump to #downloads", "Copy SHA-256 Verify Command"],
        }
    if any(k in q for k in ("security", "encrypt", "aes", "mitm", "tofu", "2fa", "mfa", "hipaa", "sha")):
        return {
            "answer": (
                "OneSmarter SFTP enforces multi-layer zero-trust defense: (1) Strict TOFU SHA-256 host-key pinning "
                "blocks MITM attacks automatically, (2) Keyboard-Interactive MFA + Ed25519/ECDSA/RSA key auth, "
                "(3) OS Keyring storage so passwords never touch JSON files, (4) .osipart atomic downloads with symlink/"
                "path-traversal protection, and (5) AES-256-GCM vault encryption at rest with a hash-chained JSONL ledger."
            ),
            "suggested_actions": ["Inspect Security Controls", "Verify Client SHA-256"],
        }
    if any(k in q for k in ("winscp", "feature", "sync", "compare", "folder", "speed", "queue")):
        return {
            "answer": (
                "The OneSmarter SFTP Desktop Client replicates full WinSCP productivity natively: dual-pane local/remote "
                "browsing, instant tabs (<15ms switch), Synchronized Browsing, Compare Diffs (Shift+F2), Find Files (Ctrl+F), "
                "recursive folder upload/download, Overwrite Conflict policies (Overwrite/Ask/If Newer/Skip/Auto Rename), "
                "speed throttling, and built-in UTF-8 editor (F4)."
            ),
            "suggested_actions": ["Download Native Client", "Request Live Demo"],
        }
    if any(k in q for k in ("price", "pricing", "trial", "cost", "deploy", "docker", "aws")):
        return {
            "answer": (
                "You can self-host Vault Starter for free, start a 7-day Enterprise MFT cluster trial without a credit "
                "card, or deploy a Regulated Dedicated VPC on AWS, Linux VPS, or Docker Compose with automated TLS."
            ),
            "suggested_actions": ["View Pricing Plans", "Start Free Trial"],
        }
    return {
        "answer": (
            "Ask me about downloading the Windows .exe / macOS / Linux SFTP client, SHA-256 verification, WinSCP-grade "
            "features (Sync, Find Files, Queues), Zero-Trust AES-256-GCM encryption, or enterprise trial deployment."
        ),
        "suggested_actions": ["How do I download the client?", "How is security enforced?"],
    }
