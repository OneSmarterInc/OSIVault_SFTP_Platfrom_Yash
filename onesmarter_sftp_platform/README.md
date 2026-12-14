# OneSmarter Secure SFTP Enterprise Platform (React + Django REST Framework)

Standalone enterprise SaaS website & client distribution portal inside `onesmarter_sftp_platform/` — completely isolated from `osi_sftp/` and `sftp_client/`.

## Architecture
- `backend/`: Django + Django REST Framework API (`/api/v1/releases/`, `/api/v1/inquiries/`, `/api/v1/platform/`) serving verified SHA-256 desktop client binaries directly from `../sftp_client/dist_releases/`.
- `frontend/`: React + Vite enterprise UI with hero trust shields, interactive architecture tabs, OS-aware Desktop Client Download Hub, SHA-256 checksum verifier, pricing, trial modal, and floating Ask AI assistant.

## Development Mode
1. **Backend (port 8002):**
   ```powershell
   cd onesmarter_sftp_platform/backend
   python manage.py migrate
   python manage.py runserver 8002
   ```
2. **Frontend (port 5173):**
   ```powershell
   cd onesmarter_sftp_platform/frontend
   npm install
   npm run dev
   ```

## Unified Single-Server Mode (Django serving built React SPA)
```powershell
cd onesmarter_sftp_platform/frontend
npm run build
cd ../backend
python manage.py collectstatic --noinput
python manage.py runserver 8002
```
Open `http://127.0.0.1:8002/` in your browser.
