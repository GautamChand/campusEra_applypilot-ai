# Live Production Deployment Guide — CampusEra · ApplyPilot AI

Current live production architecture runs on **Vercel** (Next.js frontend) + **Neon Postgres** (managed PostgreSQL) + **Azure VM** (`backend`, `ai-service`, `nginx`, `redis`).

---

## 1. Architecture Overview

| Layer | Host | Location / URL |
|---|---|---|
| **Frontend** | Vercel Production | `https://campus-era-applypilot-ai.vercel.app` (`web/`) |
| **Database** | Neon Serverless PostgreSQL | `DATABASE_URL` in Azure `.env` |
| **API + Browser Agent** | Azure VM + Caddy HTTPS + Nginx | `https://85-211-192-113.sslip.io` |

- **Zero-Download Sessions:** Portal authentication runs inside the `ai-service` warm headless Chromium context using encrypted per-user `state.json` storage plus the built-in **In-Page Interactive Verification Relay** (`/api/v1/agent/interactive-session/*`) — works across Chrome, Edge, Safari, Firefox, and mobile browsers with no extension download.
- **No-Spam Job Agent:** Focuses strictly on scanning job links and filling application forms (Greenhouse, Lever, Ashby, Workday, Google Forms, Unstop, Eightfold, LinkedIn Easy Apply, and AI HTML/CSS Form Extractor).

---

## 2. Deploying Updates

### Frontend (`web/` on Vercel)
Pushing to `main` automatically deploys `web/` to Vercel Production (~30s):
```powershell
git push origin main
```
Ensure Vercel environment variables remain set:
- `NEXT_PUBLIC_API_URL=https://85-211-192-113.sslip.io/api/v1`
- `NEXT_PUBLIC_WS_URL=wss://85-211-192-113.sslip.io/api/v1/ws`

### Backend & AI Service (Azure VM)
For Python edits on a 1-vCPU / 1 GB VM, pull `main` and hot-copy updated Python modules cleanly instead of rebuilding the 2 GB Playwright Docker image:

```bash
cd ~/campusEra_applypilot-ai
git pull --ff-only origin main

# Copy updated backend or AI modules and restart cleanly
sudo docker cp backend/app/api/v1/agent.py hilltalks-backend:/app/app/api/v1/agent.py
sudo docker cp ai_services/browser_agent.py hilltalks-ai-service:/app/browser_agent.py
sudo docker compose -f docker-compose.cloud.yml restart backend
sudo docker exec hilltalks-ai-service supervisorctl restart app
```

*(Only rebuild `backend` if `backend/requirements.txt` changes.)*

---

## 3. Required `.env` Variables (Azure VM)

Keep `.env` strictly on the server (never commit it):
- `DATABASE_URL` — Neon Postgres connection string (`postgresql+asyncpg://...`)
- `JWT_SECRET_KEY` — 64-char random hex secret
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` — Google OAuth (`gmail.readonly`)
- `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `MICROSOFT_REDIRECT_URI` — Optional Outlook OAuth
- `APP_PUBLIC_URL=https://campus-era-applypilot-ai.vercel.app`
- `CORS_ORIGINS=https://campus-era-applypilot-ai.vercel.app,http://localhost:3000`
- `ADMIN_EMAILS` — Comma-separated admin emails

---

## 4. Live Dynamic Admin Controls & Bug Reports

1. Every page has a floating **Bug / Feedback** widget (`web/src/components/FeedbackWidget.tsx`).
2. Failed applications in **Job Log** / **Scanned Jobs** record exact `[Stage X/5]` details.
3. Admins can open **`/admin/feedback`** to review reports, toggle Maintenance Mode / Auto-Apply Scheduler, broadcast live announcements, and add custom ATS domain search rules without redeploying.
