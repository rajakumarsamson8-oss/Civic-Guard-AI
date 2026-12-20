# CIVIC GUARD AI — Free-Tier Deployment & Production Operations Runbook

This runbook documents how to deploy and operate the **CIVIC GUARD AI** platform (`frontend/` React + Vite SPA and `backend/` Flask REST API) using free hosting tiers, with zero paid APIs and honest expectations about free-tier limits.

> **Security Rule**: Never commit `.env`, API tokens, `SECRET_KEY`, `DATABASE_URL`, or `CLOUDINARY_URL` to Git. Configure real credentials exclusively inside your local `.env` or your hosting provider's dashboard.

---

## 1. Architecture Overview

| Layer | Provider (Free Tier) | Source Directory | Key Configuration |
|---|---|---|---|
| **Frontend UI** | Vercel (Hobby Free) | `frontend/` | `frontend/vercel.json`, `frontend/vite.config.js`, `frontend/.env.example`, `VITE_API_URL` |
| **Backend API** | Render (Free Web Service) | `backend/` | `render.yaml`, `backend/wsgi.py`, `backend/Procfile`, `backend/requirements.txt` |
| **Database** | Neon PostgreSQL (Free) | SQLite (`civic_guard.db`) locally | `DATABASE_URL` (`?sslmode=require`) |
| **Persistent Images** | Cloudinary (Free Tier) | Optional (`local` fallback in `uploads/`) | `MEDIA_STORAGE_MODE`, `CLOUDINARY_URL` |
| **AI Vision & Chat** | Local Ollama + Cloudflare Tunnel | `backend/ai_gateway.py` (`127.0.0.1:11435`) | `AI_PROVIDER_MODE=gateway`, `OLLAMA_GATEWAY_URL`, `OLLAMA_GATEWAY_TOKEN` |

### Free-Tier Limitations (Know Before Demoing)
- **Render Free Web Service**: Spins down after ~15 minutes of inactivity (first request after sleep takes **30–60 seconds** cold start), limited to 750 free instance hours/month per workspace, and wipes its local container filesystem on restart/deploy. Enable Cloudinary below so uploaded complaint/repair images survive restarts.
- **Neon Free PostgreSQL**: Includes 0.5 GB storage and suspends compute when idle (~1–2s wake-up delay on first query).
- **Local AI via Cloudflare Tunnel**: Qwen2.5-VL 3B inference runs on your local machine—it is **not** a 24/7 cloud GPU. When your laptop or tunnel is offline, CIVIC GUARD AI automatically falls back to rule-based severity classification and deterministic bilingual English/Tamil chatbot responses.

---

## 2. Step 1 — Set Up Neon PostgreSQL (Free Tier)

1. Sign in to [Neon](https://neon.tech) and create a **Free** project (PostgreSQL 16/17).
2. Open **Connection Details** and copy the pooled or direct PostgreSQL connection URI ending with `?sslmode=require`, for example:
   ```text
   postgresql://USER:PASSWORD@ep-your-host.aws.neon.tech/neondb?sslmode=require
   ```
3. You do not need to change `postgres://` or `postgresql://` manually—`backend/config.py` (`_normalize_database_url`) and `backend/migrations/sqlite_to_postgres.py` automatically convert it to `postgresql+psycopg://` for SQLAlchemy 2.x + `psycopg[binary]`.

---

## 3. Step 2 — Configure Cloudinary Free for Persistent Images

Render Free containers lose local `uploads/` files across restarts. Configuring Cloudinary Free keeps before/after photos persistent without changing any database schema:

1. Create a free Cloudinary account and copy either:
   - Your **Cloudinary Environment Variable** (`CLOUDINARY_URL=cloudinary://API_KEY:API_SECRET@CLOUD_NAME`), **or**
   - Individual keys (`CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`).
2. Set `MEDIA_STORAGE_MODE=auto` and `CLOUDINARY_UPLOAD_FOLDER=civic-guard-ai` in Render environment variables.
3. If Cloudinary is unreachable or left blank locally, `backend/services/media_storage.py` logs a warning (without exposing secrets) and automatically falls back to local disk (`UPLOAD_FOLDER`) so citizen submissions never fail.

---

## 4. Step 3 — Deploy the Flask Backend to Render Free

You can deploy either via the included `render.yaml` Blueprint or manually as a Python Web Service:

1. In [Render](https://render.com), select **New → Web Service** (or **New → Blueprint** using `render.yaml`) and connect your Git repository.
2. Verify build/start settings:
   - **Root Directory**: `backend`
   - **Runtime**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**:
     ```bash
     gunicorn wsgi:app --workers 1 --threads 4 --timeout 120 --bind 0.0.0.0:$PORT
     ```
     *(Use `--workers 1 --threads 4` so startup migrations in `backend/database.py` and per-process AI rate limiting do not conflict across workers.)*
   - **Health Check Path**: `/api/health`
3. Add required Environment Variables in Render **Environment** (Section 6 below).
   - Set `FLASK_ENV=production` and generate a strong random `SECRET_KEY` (minimum 32 characters; `backend/config.py` blocks startup if `SECRET_KEY` is weak/default or if `CORS_ORIGINS` is `*`).
4. Deploy and copy your live backend URL, e.g. `https://civic-guard-ai-api.onrender.com`.

---

## 5. Step 4 — Deploy the React Frontend to Vercel Free

1. In [Vercel](https://vercel.com), click **Add New → Project** (Hobby Free tier, non-commercial use) and import the repository.
2. Configure **Project Settings**:
   - **Framework Preset**: Vite
   - **Root Directory**: `frontend`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
   *(SPA fallback routing for `/map`, `/reports`, `/intelligence`, `/admin`, etc., plus security headers are already configured in `frontend/vercel.json`.)*
3. Under **Environment Variables** (see `frontend/.env.example`), add:
   - `VITE_API_URL` = `https://civic-guard-ai-api.onrender.com` *(exact Render URL, no trailing slash)*.
4. Deploy and copy your live Vercel URL, e.g. `https://civic-guard-ai.vercel.app`.
5. **Important**: Return to Render → **Environment** and set `CORS_ORIGINS` to your exact Vercel URL (`https://civic-guard-ai.vercel.app`). If deploying multiple domains, separate them with commas without spaces or trailing slashes.

---

## 6. Required Environment Variables Reference

| Variable | Where Configured | Required in Prod? | Purpose & Notes |
|---|---|---|---|
| `FLASK_ENV` | Render / Local `.env` | **Yes** (`production`) | Enables strict secret/CORS checks, HTTPS cookies, `ProxyFix`, and blocks `localhost` Ollama fallback. |
| `SECRET_KEY` | Render / Local `.env` | **Yes** (>=32 chars) | Signs JWTs and session cookies. Startup fails in production if default/weak. |
| `CORS_ORIGINS` | Render / Local `.env` | **Yes** | Exact allowed frontend origin(s), e.g. `https://civic-guard-ai.vercel.app`. Never `*` in production. |
| `DATABASE_URL` | Render / Local `.env` | **Yes** (Neon URI) | Empty locally uses `civic_guard.db`; Neon `?sslmode=require` URI in production. |
| `JWT_EXPIRES_HOURS` | Render / Local `.env` | Optional (`24`) | Access token lifetime in hours. |
| `SESSION_COOKIE_SECURE` | Render / Local `.env` | Auto (`true` in prod) | Defaults to `true` when `FLASK_ENV=production`. |
| `SESSION_COOKIE_SAMESITE` | Render / Local `.env` | Auto (`None` in prod HTTPS) | Defaults to `None` when production HTTPS is active. |
| `MEDIA_STORAGE_MODE` | Render / Local `.env` | Optional (`auto`) | `auto` uses Cloudinary when configured, otherwise local `uploads/`. |
| `CLOUDINARY_URL` | Render (Secret) | Recommended | Standard `cloudinary://key:secret@cloud_name` (or set `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`). |
| `CLOUDINARY_UPLOAD_FOLDER` | Render / Local `.env` | Optional (`civic-guard-ai`) | Folder prefix inside Cloudinary. Keep short so URLs stay under 255 characters. |
| `AI_PROVIDER_MODE` | Render / Local `.env` | Optional (`gateway` / `disabled`) | `gateway` routes via tunnel; `disabled` runs rule/offline fallback cleanly. |
| `OLLAMA_GATEWAY_URL` | Render | When AI active | Public HTTPS Cloudflare Tunnel URL pointing to `backend/ai_gateway.py`. |
| `OLLAMA_GATEWAY_TOKEN` | Render + Local Gateway | When AI active | Long random Bearer secret verified by `backend/ai_gateway.py` (`hmac.compare_digest`). |
| `CF_ACCESS_CLIENT_ID` / `CF_ACCESS_CLIENT_SECRET` | Render | Optional | Sent as Cloudflare Access service-token headers if Zero Trust Access protects the tunnel. |
| `OLLAMA_VISION_MODEL` | Render / Local `.env` | Optional (`qwen2.5vl:3b`) | Vision analysis model name in Ollama. |
| `OLLAMA_CHAT_MODEL` | Render / Local `.env` | Optional (`qwen2.5:3b`) | Chatbot/brief model name in Ollama. |
| `BOOTSTRAP_ADMIN_NAME` / `EMAIL` / `PASSWORD` | Render (Initial boot only) | Initial setup | Creates/promotes initial admin (`>= 8` char password). Clear `BOOTSTRAP_ADMIN_PASSWORD` after setup. |
| `VITE_API_URL` | **Vercel** (`frontend/`) | **Yes** | Public backend base URL baked into frontend build. Never place secrets in `VITE_*`. |

---

## 7. Administrator Account Provisioning

Public administrator registration is disabled by RBAC. Choose either method:

### Method A — One-Time Bootstrap on Render (Recommended for Initial Setup)
1. Temporarily set in Render **Environment**:
   - `BOOTSTRAP_ADMIN_NAME` = `Municipal Administrator`
   - `BOOTSTRAP_ADMIN_EMAIL` = `<your-admin-email>`
   - `BOOTSTRAP_ADMIN_PASSWORD` = `<strong-password-min-8-chars>`
2. Restart/deploy the Render service so `init_db()` → `ensure_bootstrap_admin()` creates or promotes the account.
3. Log in at `https://<your-vercel-url>/admin/login`.
4. **Remove `BOOTSTRAP_ADMIN_PASSWORD` from Render Environment** after confirming admin login works. Additional admins can then be provisioned securely inside the `/admin` → **Authorized Users** tab.

### Method B — Promoting an Existing Local Account (`promote_admin.py`)
From the project root:
```powershell
.\venv\Scripts\python.exe promote_admin.py
```
Enter the registered citizen email when prompted to promote `role` to `"admin"`.

---

## 8. Local Development Startup Using PyCharm

Follow this setup to run both servers locally while keeping `civic_guard.db` as your SQLite database:

1. **Open Project in PyCharm**: Open `C:\Users\Hp\Desktop\Civic-Guard-AI-Backup`.
2. **Verify Python Interpreter**:
   - Open **File → Settings → Project → Python Interpreter**.
   - Select the existing virtual environment interpreter: `.\venv\Scripts\python.exe`.
3. **Create Root `.env`** (if not present):
   ```powershell
   Copy-Item .env.example .env
   ```
   Leave `DATABASE_URL=` blank for local `civic_guard.db` and `AI_PROVIDER_MODE=auto`.
4. **Configure Flask Run Configuration in PyCharm**:
   - Go to **Run → Edit Configurations → + → Python**.
   - **Name**: `Civic Guard Flask Backend`
   - **Script path**: `C:\Users\Hp\Desktop\Civic-Guard-AI-Backup\backend\app.py`
   - **Working directory**: `C:\Users\Hp\Desktop\Civic-Guard-AI-Backup`
   - **Python interpreter**: `.\venv\Scripts\python.exe`
   - Run it and verify `http://127.0.0.1:5000/api/health` returns `"status": "ok"`.
5. **Start React + Vite Frontend (PyCharm Terminal)**:
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
   Open `http://127.0.0.1:5173` in Chrome/Edge (`vite.config.js` proxies `/api` and `/uploads` automatically to `127.0.0.1:5000`).
6. **Optional Local Ollama Models**:
   When ready to enable local vision/chat AI on your PC:
   ```powershell
   ollama pull qwen2.5vl:3b
   ollama pull qwen2.5:3b
   ollama serve
   ```

---

## 9. Optional Remote AI Gateway via Cloudflare Tunnel

Never expose Ollama port `11434` directly to the internet. Keep Ollama bound to `127.0.0.1:11434` and front it with `backend/ai_gateway.py` (which enforces Bearer token auth, `GET /api/tags` + `POST /api/chat` allowlisting, and 10 MB body limit on `127.0.0.1:11435`):

1. Start local Ollama (`127.0.0.1:11434`).
2. Start the authenticated local gateway in PowerShell:
   ```powershell
   $env:OLLAMA_GATEWAY_TOKEN="<strong-random-token>"
   .\venv\Scripts\python.exe backend\ai_gateway.py
   ```
3. Expose **only port `11435`** via Cloudflare Tunnel (`cloudflared`):
   ```powershell
   cloudflared tunnel --url http://127.0.0.1:11435
   ```
4. Set `AI_PROVIDER_MODE=gateway`, `OLLAMA_GATEWAY_URL=https://<tunnel-url>`, and the matching `OLLAMA_GATEWAY_TOKEN` in Render.

---

## 10. Production Health Checks & Troubleshooting

### Health Endpoint Verification
Request `GET https://<render-backend-url>/api/health`:
```json
{
  "status": "ok",
  "service": "civic-guard-ai-api",
  "environment": "production",
  "db_ready": true,
  "media_storage": "cloudinary",
  "ai_provider_mode": "gateway",
  "vision_model": "qwen2.5vl:3b",
  "chat_model": "qwen2.5:3b"
}
```
If `"status": "degraded"` or HTTP `503` appears, verify Neon `DATABASE_URL` and `?sslmode=require`.

### Common Issues & Fixes
- **CORS blocked in browser console**: Ensure Render `CORS_ORIGINS` matches your Vercel domain **character-for-character** (exact `https://...`, no trailing `/`).
- **404 on browser refresh (`/map`, `/admin`, `/reports`)**: Confirm Vercel Root Directory is `frontend` so `frontend/vercel.json` is applied.
- **Render startup crash (`RuntimeError: Production startup blocked`)**: Check that `SECRET_KEY` is at least 32 characters and not a placeholder value, `CORS_ORIGINS` is not `*`, and any `BOOTSTRAP_ADMIN_PASSWORD` is >= 8 characters.
- **Slow first load (30–60s)**: Expected on Render Free spin-up; refresh once or open `/api/health` before starting a live demo.
- **Images disappear after backend restart**: Confirm `CLOUDINARY_*` credentials are set in Render (`media_storage` in `/api/health` should show `"cloudinary"`).
- **AI Vision / Chatbot shows offline/fallback message**: Check local Ollama (`ollama list`), `backend/ai_gateway.py` process, `cloudflared` tunnel status, and matching `OLLAMA_GATEWAY_TOKEN`.

---

## 11. Backup, Rollback & Safe SQLite-to-PostgreSQL Migration

### 1. Back Up `civic_guard.db` First
```powershell
Copy-Item civic_guard.db civic_guard_backup_$(Get-Date -Format 'yyyyMMdd_HHmm').db
```

### 2. Dry-Run Migration (Zero Writes — Mandatory First Step)
```powershell
.\venv\Scripts\python.exe backend\migrations\sqlite_to_postgres.py --source civic_guard.db --target "<NEON_DATABASE_URL>"
```
Confirm `Mode: DRY-RUN`, `Fail: 0` across all 12 tables, and expected source counts before proceeding.

### 3. Execute Idempotent Migration to Neon PostgreSQL
```powershell
.\venv\Scripts\python.exe backend\migrations\sqlite_to_postgres.py --source civic_guard.db --target "<NEON_DATABASE_URL>" --execute --confirm-write
```
The tool opens `civic_guard.db` read-only (`?mode=ro`), preserves password hashes, complaint images (`before`/`after` local filenames or HTTPS URLs), timestamps, status history, and Civic Points without duplicates, resets PostgreSQL `SERIAL` sequences, and prints an explicit per-table integrity report.

### 4. Rollback Plan
- **Database**: Your local `civic_guard.db` is never modified by migration. In Neon, use **Branches / Point-in-Time Restore** (within Neon free retention window) or reset a target table cleanly before re-running `--execute`.
- **Application**: Re-promote a prior deployment cleanly in **Vercel → Deployments → Instant Rollback** or **Render → Manual Deploy → Rollback**.
