# OneSmarter SFTP Desktop Client & Enterprise Web Platform

> Enterprise dual-pane **WinSCP-grade SFTP Desktop Client** (`sftp_client`) paired with the **Django REST Framework + React 18 Distribution & Telemetry Portal** (`onesmarter_sftp_platform`), engineered for **OSIVault.SFTP (Zero-Trust Gateway 2.0)**.

---

## Table of Contents

1. [Repository Overview](#1-repository-overview)
2. [How This Repo Pairs with OSIVault.SFTP Server](#2-how-this-repo-pairs-with-osivaultsftp-server)
3. [Key Capabilities & Security Architecture](#3-key-capabilities--security-architecture)
4. [Repository Structure](#4-repository-structure)
5. [Quick Start Guide](#5-quick-start-guide)
6. [Web Platform API Reference](#6-web-platform-api-reference)
7. [Desktop Client Features & Shortcuts](#7-desktop-client-features--shortcuts)
8. [Packaging Cross-Platform Client Builds](#8-packaging-cross-platform-client-builds)
9. [Verification & Test Suites](#9-verification--test-suites)

---

## 1. Repository Overview

This repository houses two tightly integrated client-facing systems in the **OneSmarter Secure SFTP** ecosystem:

- **`sftp_client/` (Desktop SFTP Client v1.0.0):**
  A Python (`CustomTkinter` + `Paramiko`) dual-pane desktop SFTP client supporting Strict TOFU host-key verification, RFC 6238 TOTP 2FA (`keyboard-interactive` and inline `password:otp`), Ed25519/ECDSA/RSA private keys, OS Credential Manager (`keyring`) secret storage, multi-worker concurrent transfers, atomic `.osipart` downloads with SHA-256 verification, and a tamper-evident JSONL audit ledger.
- **`onesmarter_sftp_platform/` (Enterprise Web Platform & Release Portal):**
  - **Backend (`backend/`):** Django + Django REST Framework API running on port `8001` that serves the client release manifest (`manifest.json`), streams installer binaries with SHA-256 headers and path-traversal guards, tracks download telemetry, answers platform questions, generates client SSH configs, and stores non-PII trial inquiries.
  - **Frontend (`frontend/`):** React 18 + Vite single-page application delivering OS-aware client installers, SHA-256 checksum verification UI, platform feature tabs, pricing overview, interactive AI helper widget, and enterprise onboarding request modal.

---

## 2. How This Repo Pairs with OSIVault.SFTP Server

| Component | Repository | Default Port / Channel | Role |
| :--- | :--- | :--- | :--- |
| **OSIVault.SFTP Server** | Repo 1 (`OSIVault_SFTP_Server_Yash`) | SSH/SFTP `2222`, FastAPI `8081` | Zero-trust AES-256-GCM encrypted multi-org SFTP server & admin console |
| **OneSmarter SFTP Desktop Client** | Repo 2 (`sftp_client/`) | Connects to SFTP port `2222` | Dual-pane operator & tenant desktop workstation client |
| **OneSmarter Web Portal** | Repo 2 (`onesmarter_sftp_platform/`) | Django API `8001`, Vite dev `5173` | Enterprise portal hosting client downloads, SHA-256 verifier, configs & leads |

---

## 3. Key Capabilities & Security Architecture

### Desktop SFTP Client (`sftp_client`)
- **Strict TOFU SSH Host-Key Pinning (`security/host_keys.py`):**
  Maintains OpenSSH-compatible SHA-256 host key fingerprints in `~/.onesmarter_sftp/known_hosts`. Unseen hosts trigger an explicit verification dialog; any key mismatch raises `HostKeyMismatchError` immediately to block Man-in-the-Middle attacks.
- **Zero-Traversal File Path Guards (`security/path_guard.py`):**
  Validates remote entry names before local path joins, rejecting `..`, path separators, null bytes, Windows drive prefixes (`C:\`), Windows reserved device names (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`), and non-regular remote entries (symlinks, FIFOs, device nodes).
- **Atomic Staging & Integrity (`core/sftp_engine.py`, `core/transfer_helpers.py`):**
  Downloads stream into temporary `.<hex>.osipart` staging files and are promoted via `os.replace()` only after full transfer completion and SHA-256 digest computation.
- **Flexible Authentication:**
  Supports SSH private keys (`Ed25519`, `ECDSA`, `RSA` with optional passphrase prompt), `keyboard-interactive` password + RFC 6238 TOTP 2FA challenges, and inline `password:otp` fallback.
- **OS Keyring Credential Isolation (`core/profile_store.py`):**
  Site Manager metadata is persisted in `~/.onesmarter_sftp/profiles.json` (`0600`) with zero plaintext passwords; optional saved passwords live strictly inside Windows Credential Manager / macOS Keychain / Secret Service via `keyring`.
- **Tamper-Evident Audit Ledger (`core/audit_logger.py`):**
  Records every connect, host-key trust, upload, download, skip, rename, chmod, and delete event into a SHA-256 hash-chained ledger (`~/.onesmarter_sftp/client_audit.jsonl`) with automatic regex redaction of passwords/tokens/OTPs and one-click integrity verification + CSV export.
- **WinSCP-Class Dual-Pane Productivity (`ui/`):**
  - Instant multi-tab session switching, duplicate tab, Quick Connect bar, and Site Manager
  - Draggable horizontal/vertical paned layout with Local & Remote explorers
  - Multi-worker queue (`1..4` workers) with Per-Task Session Affinity, Pause/Resume/Cancel/Retry, ETA, live throughput, and KB/s bandwidth ceiling
  - Directory Compare highlighting, Synchronize Preview, Synchronized Browsing toggle, Find Remote Files (`Ctrl+F`), Remote Text Preview/Edit (`F4`), Octal `chmod` & remote SHA-256 inspection (`F9`), Bookmarks, and Dark/Light themes

### Enterprise Web Platform (`onesmarter_sftp_platform`)
- **Safe Artifact Delivery (`apps/releases/services.py`):**
  Resolves `windows`, `macos`, and `linux` client artifacts strictly against an allowlisted `manifest.json` using `os.path.commonpath` canonical checks and streams files with `X-Checksum-SHA256`.
- **On-Page Checksum Verifier:**
  Allows security teams to verify downloaded artifacts against the official SHA-256 digest via `/api/v1/releases/verify-checksum/` using constant-time HMAC comparison.
- **Throttled API & Clean SPA Serving (`config/settings.py`, `config/urls.py`):**
  Includes anonymous API rate throttling, configurable CORS/allowed hosts, non-PII trial lead validation (`apps/leads`), SSH config generator (`/api/v1/platform/config-generator/`), and WhiteNoise static asset serving.

---

## 4. Repository Structure

```text
onesmarter_platform_suite/
├── .gitignore
├── README.md
├── sftp_client/                        # Cross-platform Desktop SFTP Client
│   ├── __init__.py
│   ├── __main__.py                     # python -m sftp_client entrypoint
│   ├── run_client.py                   # Direct launcher / PyInstaller target
│   ├── requirements.txt                # paramiko, cryptography, customtkinter, keyring, pillow
│   ├── core/
│   │   ├── audit_logger.py             # SHA-256 hash-chained JSONL audit log & CSV export
│   │   ├── preferences.py              # Overwrite policy, bandwidth limits & bookmarks store
│   │   ├── profile_store.py            # Site Manager & OS Keyring secret integration
│   │   ├── sftp_engine.py              # Thread-safe SSH2/SFTP session & file operations
│   │   ├── storage_utils.py            # Atomic JSON persistence helper (0600)
│   │   ├── transfer_helpers.py         # RemoteEntry, conflict resolver & chunked stream copier
│   │   └── transfer_queue.py           # Worker thread pool with session affinity & pause/resume
│   ├── security/
│   │   ├── host_keys.py                # Strict TOFU known_hosts manager & MITM detection
│   │   └── path_guard.py               # Traversal, reserved name, symlink & SHA-256 guards
│   ├── ui/
│   │   ├── app.py                      # Main multi-tab dual-pane shell & menu/command bars
│   │   ├── dialogs.py                  # Site Manager, Known Hosts, Audit, Auth & Editor modals
│   │   ├── dual_pane.py                # Local <-> Remote session coordinator & sync preview
│   │   ├── file_pane_base.py           # Theme tokens, flat native buttons & selection helpers
│   │   ├── local_pane.py               # Local machine explorer & async directory scanner
│   │   ├── queue_panel.py              # Live transfer progress table & console log panel
│   │   ├── remote_pane.py              # Remote SFTP vault browser, quota & chmod/SHA dialogs
│   │   └── winscp_dialogs.py           # Overwrite prompt, Transfer Settings & F1 Shortcuts modal
│   ├── packaging/
│   │   ├── build_windows.ps1           # PyInstaller .exe + macOS/Linux tarballs + manifest.json
│   │   ├── build_macos.sh              # Native macOS .app PyInstaller builder
│   │   ├── build_linux.sh              # Linux standalone binary PyInstaller builder
│   │   ├── onesmarter.ico              # Windows executable icon
│   │   └── onesmarter.png              # Cross-platform application icon
│   ├── dist_releases/                  # Built release packages & SHA-256 manifest.json
│   └── tests/
│       └── test_sftp_client_qa.py      # Security, Audit, UI, Session/Queue & Artifact QA suite
└── onesmarter_sftp_platform/           # Enterprise Web Portal (Django DRF + React Vite)
    ├── README.md
    ├── backend/
    │   ├── manage.py
    │   ├── requirements.txt            # Django, DRF, django-cors-headers, whitenoise
    │   ├── config/
    │   │   ├── settings.py             # Environment-aware Django & DRF config
    │   │   ├── urls.py                 # API routes + React SPA fallback
    │   │   ├── asgi.py
    │   │   └── wsgi.py
    │   └── apps/
    │       ├── releases/               # Client download streaming, catalog, telemetry & verifier
    │       ├── leads/                  # Enterprise trial inquiry validation & persistence
    │       └── platform_info/          # Architecture overview, config generator & Ask AI API
    └── frontend/
        ├── index.html
        ├── package.json                # React 18.3 + Vite 5.4
        ├── vite.config.js
        └── src/
            ├── App.jsx
            ├── main.jsx
            ├── api/client.js           # REST API client helpers
            ├── styles/platform.css     # Enterprise portal design system
            └── components/             # Navbar, Hero, Downloads, Workbench, Pricing, FAQ, Modals
```

---

## 5. Quick Start Guide

### Prerequisites
- **Python 3.10+** (with `tkinter` installed — standard on Windows/macOS; `python3-tk` on Linux)
- **Node.js 18+** & **npm** (for building or developing the React frontend)

### A. Launch Desktop SFTP Client (From Source)
```bash
pip install -r sftp_client/requirements.txt
python sftp_client/run_client.py
# Or run as a module:
python -m sftp_client
```

### B. Run Web Platform Backend (Port `8001`)
```bash
cd onesmarter_sftp_platform/backend
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 8001
```
Backend API will be live at `http://localhost:8001/api/v1/`.

Environment variables for production deployment:
- `DJANGO_DEBUG`: `"false"` in production
- `DJANGO_SECRET_KEY`: required secret key when `DJANGO_DEBUG=false`
- `DJANGO_ALLOWED_HOSTS`: comma-separated hostnames
- `ONESMARTER_RELEASES_DIR`: override path to `dist_releases/` directory if hosted externally

### C. Run or Build React Frontend
```bash
cd onesmarter_sftp_platform/frontend
npm install
npm run dev      # Development server on http://localhost:5173
npm run build    # Production bundle output to frontend/dist/ (served automatically by Django)
```

---

## 6. Web Platform API Reference

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/releases/` | Returns platform release catalog (`windows`, `macos`, `linux`), sizes, SHA-256 digests, install steps & counts |
| `GET` | `/api/v1/releases/download/<platform>/` | Streams artifact binary with `Content-Disposition` & `X-Checksum-SHA256` and logs download telemetry |
| `POST` | `/api/v1/releases/verify-checksum/` | Verifies a user-provided 64-char SHA-256 hash against the official release manifest |
| `GET` | `/api/v1/platform/overview/` | Returns structured enterprise platform capabilities & security architecture metadata |
| `GET` | `/api/v1/platform/health/` | Health check endpoint (`status`, timestamp) |
| `GET` | `/api/v1/platform/status-summary/` | Summarizes platform service readiness & download release status |
| `POST` | `/api/v1/platform/config-generator/` | Generates ready-to-use OpenSSH / SFTP client connection snippets |
| `POST` | `/api/v1/platform/ask-ai/` | Interactive assistant endpoint for SFTP architecture, compliance & setup guidance |
| `POST` | `/api/v1/inquiries/` | Submits validated enterprise trial/contact inquiry |

---

## 7. Desktop Client Features & Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `F1` | Open Keyboard Shortcuts & Security Reference |
| `F4` | Open Built-In Remote/Local Text Editor |
| `F5` | Upload Selected (Local -> Remote) or Download Selected (Remote -> Local) |
| `F6` | Move Transfer (Upload/Download & Delete Source After Verification) |
| `F9` | Inspect Properties, Octal `chmod`, and SHA-256 Checksum |
| `Ctrl+T` / `Ctrl+W` | Open New Session Tab / Close Active Tab |
| `Ctrl+F` | Find Remote Files Recursively |
| `Ctrl+R` | Refresh Local & Remote Explorer Panes |
| `Shift+F2` | Compare Local and Remote Directories & Highlight Diffs |

**Local User Data Directory (`~/.onesmarter_sftp/`):**
- `known_hosts` — Trusted SSH2 host key SHA-256 pins (`0600`)
- `profiles.json` — Site Manager connection metadata without plaintext passwords (`0600`)
- `preferences.json` — Overwrite policy, worker count (`1..4`), speed limit & directory bookmarks (`0600`)
- `client_audit.jsonl` — Append-only hash-chained security and transfer ledger

---

## 8. Packaging Cross-Platform Client Builds

### Windows (`.exe` + macOS/Linux Tarballs + `manifest.json`)
```powershell
cd sftp_client\packaging
.\build_windows.ps1
```
Generates `OneSmarter-SFTP-Client.exe`, `OneSmarter-SFTP-Client-macOS.tar.gz`, `OneSmarter-SFTP-Client-Linux.tar.gz`, and `manifest.json` inside `sftp_client/dist_releases/`.

### macOS (`.app` Bundle)
```bash
chmod +x sftp_client/packaging/build_macos.sh
./sftp_client/packaging/build_macos.sh
```

### Linux (Standalone Binary)
```bash
chmod +x sftp_client/packaging/build_linux.sh
./sftp_client/packaging/build_linux.sh
```

---

## 9. Verification & Test Suites

### Run Desktop SFTP Client QA + Security + Audit Suite
```bash
# Run from the repository root:
python sftp_client/tests/test_sftp_client_qa.py
```
Covers:
1. Path traversal, Windows reserved name, symlink/device rejection & secret redaction (`[PASS 1]`)
2. Hash-chained audit log integrity, tamper detection & CSV export (`[PASS 2]`)
3. Profile Store (`keyring` mock isolation), Preferences, Bookmarks & UI primitives (`[PASS 3]`)
4. `SFTPClientSession`, concurrent `TransferQueue`, recursive sync, overwrite modes, move transfers & per-task session affinity (`[PASS 4A]`)
5. Live local TCP SSH2/SFTP MFA wire protocol verification (`[PASS 4B]`)
6. `dist_releases/manifest.json` and SHA-256 artifact integrity verification (`[PASS 5]`)

### Run Web Platform Django Backend Tests
```bash
cd onesmarter_sftp_platform/backend
python manage.py test apps --verbosity=2
```
Covers all 10 unit & API integration tests across `apps.releases`, `apps.leads`, and `apps.platform_info`.
