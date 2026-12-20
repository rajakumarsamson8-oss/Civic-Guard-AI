# CIVIC GUARD AI — Smart City Civic Management Platform

An intelligent, bilingual (**English & Tamil / தமிழ்**) Smart City Civic Management Platform built with a **React.js + Vite** Liquid Glass frontend and a decoupled **Python Flask REST API** backend with **SQLite / Neon PostgreSQL**, **Leaflet + OpenStreetMap**, **Ollama (`qwen2.5vl:3b` & `qwen2.5:3b`)**, and an explainable **Civic Intelligence Engine**.

> For free-tier cloud deployment (Vercel, Render, Neon PostgreSQL, Cloudinary, Cloudflare Tunnel) and PyCharm setup, see **[DEPLOYMENT.md](DEPLOYMENT.md)**.

---

## Core Architecture & Features

- **Frontend (`frontend/`)**: React 18 + Vite 6 dark Liquid Glass UI with Dark/Light theme switching, instant English/Tamil switching, route-level lazy loading (`React.lazy` + `<Suspense>`), accessibility focus states, and responsive desktop/tablet/mobile layouts.
- **Backend (`backend/`)**: Python Flask REST API with two-role RBAC (Citizen vs. Administrator), Bearer JWT + HttpOnly session support, Gunicorn WSGI entry (`backend/wsgi.py`), fail-closed production security config, and idempotent SQLite→PostgreSQL migration tooling (`backend/migrations/sqlite_to_postgres.py`).
- **Civic Reporting & Verification**:
  - Citizen reporting (`/report`) with photo validation, optional GPS detection + OpenStreetMap picker, near-duplicate warnings (`409`), and unique `CG-YYYY-NNNN` IDs.
  - Tracking timeline (`/reports`) and side-by-side Before/After repair verification (`/verification`) with one-time `+20` verified resolution Civic Points and admin approval gates.
- **Civic Intelligence Engine (`/intelligence` & Admin Alerts)**:
  1. Smart explainable complaint priority scoring (0–100) with anti-duplicate inflation guard.
  2. Geographic hotspot clustering (approximate public coordinates; precise coordinates restricted to admin RBAC).
  3. Recurring/duplicate trend detection.
  4. Department performance & backlog analytics derived strictly from valid timestamps.
  5. Advisory predictive maintenance signals.
  6. Aggregated, PII-free AI executive admin brief (`en`/`ta`) with deterministic offline fallback.
  7. Emergency public-safety alert queue for critical hazards.
- **Smart Civic Map (`/map`)**: OpenStreetMap + Leaflet markers, `leaflet.heat` severity-weighted heatmap toggle, optional Phase 7 hotspot rings, GPS **Near Me**, category/status/severity filters, and `?ref=CG-YYYY-NNNN` auto-focus.
- **Bilingual Voice & AI Assistant**:
  - `VoiceAssistantInput` (`ta-IN` / `en-IN` via browser Web Speech API, zero paid APIs, preview/edit before submit).
  - Context-aware multi-turn `/chatbot` + floating assistant drawer grounded in live public statistics and secure per-user complaint status lookup.
- **Optional Persistent Media & Local AI Gateway**:
  - Optional Cloudinary REST storage (`MEDIA_STORAGE_MODE=auto`) with automatic fallback to local `uploads/`.
  - Local `backend/ai_gateway.py` (`127.0.0.1:11435`) for secure Cloudflare Tunnel access to local Ollama without exposing port `11434`.

---

## Quick Start (Local Development)

### 1. Environment Setup
```powershell
Copy-Item .env.example .env
```
By default, `DATABASE_URL=` is blank so the backend uses local `civic_guard.db`.

### 2. Start the Flask Backend
```powershell
.\venv\Scripts\python.exe backend\app.py
```
Backend health check: `http://127.0.0.1:5000/api/health`

*(Optional admin promotion: run `.\venv\Scripts\python.exe promote_admin.py` or set `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` temporarily in `.env`.)*

### 3. Start the React + Vite Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173` in your browser. Vite proxies `/api` and `/uploads` automatically to `http://127.0.0.1:5000`.

### 4. Optional Local AI Setup (Ollama)
```powershell
ollama pull qwen2.5vl:3b
ollama pull qwen2.5:3b
ollama serve
```
All complaint reporting, map, intelligence, and chatbot features continue working with rule-based / deterministic offline fallbacks when Ollama is not running.

---

## Automated Tests & Production Build Verification

```powershell
# Run full backend pytest suite
.\venv\Scripts\python.exe -m pytest backend\tests\test_backend_api.py backend\tests\test_migration.py backend\tests\test_ai_phase6.py backend\tests\test_intelligence_phase7.py backend\tests\test_phase8_stage3.py backend\tests\test_deployment_phase9.py backend\tests\test_stage2_media_and_migration.py -v

# Build production React bundle
cd frontend
npm run build
```

---

## Legacy Files Note
Root monolithic Flask files (`app.py`, `routes/`, `templates/`, `static/`) remain preserved from Phase 1 for reference; active development and deployment use `backend/` and `frontend/`.
