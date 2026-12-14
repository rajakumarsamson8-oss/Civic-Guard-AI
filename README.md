# CIVIC GUARD AI — Smart City Civic Management Platform

An AI-powered smart-city civic complaint reporting, classification, mapping, and repair verification platform built with Python Flask, SQLAlchemy, Gemini AI, Google Maps API, and a futuristic Liquid Glass / Glassmorphism UI with English and Tamil (தமிழ்) support.

## Features Implemented
1. **Liquid Glass UI & Theme Switch**: Dark navy / midnight-blue aurora interface with frosted glass cards, cyan-teal-violet-purple accents, responsive desktop sidebar & mobile drawer, and Dark/Light theme toggle.
2. **AI Image Detection (`/ai-detection` & `/report`)**: Secure backend integration with Gemini Vision API to detect civic issues, suggest categories, and recommend actions without fabricating detections when unconfigured.
3. **AI Severity Detection**: Combines deterministic safety rules and Gemini AI to classify issues as `LOW`, `MEDIUM`, `HIGH`, or `CRITICAL` (advisory only; administrators can override with audit reason).
4. **Bilingual Civic AI Chatbot (`/chatbot` & Floating Widget)**: Floating glowing chatbot accessible from every page, supporting English and Tamil (தமிழ்) with live DB complaint status lookup.
5. **Duplicate Complaint Detection**: Compares category, Haversine distance, time window, and text similarity to warn citizens of nearby duplicates without auto-discarding reports.
6. **Automatic GPS Location**: Browser Geolocation API (explicit user permission) + Google Geocoding API reverse geocoding + manual coordinate adjustment.
7. **Civic Points & Leaderboard (`/leaderboard`)**: Gamified points (+10 valid complaint, +20 verified resolved issue, +5 helpful verification), achievement badges, and duplicate-award protection.
8. **Before & After Verification (`/verification`)**: Side-by-side original and after-repair photo review; issues only become `Resolved` after citizen confirmation.
9. **Live Civic Issue Heatmap (`/map`)**: Google Maps API markers, `HeatmapLayer`, category/status/severity filters, location search, and proximity sorting using real database coordinates.
10. **Protected Admin Dashboard (`/admin`)**: Role-based municipal command center for reviewing AI output, overriding severity, assigning departments, uploading after-repair photos, and viewing analytics.

## Quick Start
1. Copy `.env.example` to `.env` and fill in your `SECRET_KEY`, `GEMINI_API_KEY`, and `GOOGLE_MAPS_API_KEY`.
2. (Optional) To bootstrap an administrator account automatically on startup, set `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` in `.env`.
3. Activate the virtual environment and run:
   ```powershell
   .\venv\Scripts\python.exe app.py
   ```
4. Open `http://127.0.0.1:5000` in your browser.

## Running Tests
```powershell
.\venv\Scripts\python.exe -m pytest -v
```
