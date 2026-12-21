<div align="center">

# CampusEra · ApplyPilot AI

**Your Campus & Career, One Tap Away.**

Automated 3-mode AI job application platform with unified Google/Microsoft OAuth, AI Resume ATS Builder, Document Vault, and zero-download In-Page Interactive Portal Sessions.

[![Frontend](https://img.shields.io/badge/Frontend-Vercel%20Next.js%2014-000000?style=flat-square&logo=vercel)](https://campus-era-applypilot-ai.vercel.app/)
[![Backend](https://img.shields.io/badge/Backend-FastAPI%20%2B%20Playwright-009688?style=flat-square&logo=fastapi)](https://85-211-192-113.sslip.io/docs)
[![Database](https://img.shields.io/badge/Database-Neon%20PostgreSQL-00E599?style=flat-square&logo=postgresql)](https://neon.tech)

**[Live Web App](https://campus-era-applypilot-ai.vercel.app/)** · **[Agent Hub](https://campus-era-applypilot-ai.vercel.app/agent)** · **[API Docs](https://85-211-192-113.sslip.io/docs)**

</div>

---

## Core Capabilities

- **Unified Sign-In (Users & Admins):** Email + Password, 1-Click Google Mail OAuth (`gmail.readonly`), and Microsoft Mail OAuth — role-aware Admin access built in.
- **3 Application Modes:**
  | Mode | Behavior |
  |---|---|
  | **Total Automation** | Scans inbox, matches resume, fills forms & submits automatically |
  | **Semi Mode** | Waits a configurable window (`1–72h`) for review, then auto-fills if untouched |
  | **Total Control** | Never submits automatically — prepares Dry Run previews until you click Apply |
- **Job Profile & Encrypted Vault:** Stores academic history (10th/12th/CGPA), portfolio links, encrypted Govt ID, and marksheets/transcripts per user.
- **AI Resume Parser & ATS Builder:** Parses PDF/DOCX resumes, scores ATS keyword match, and builds clean Primary PDF resumes used automatically by the form agent.
- **Zero-Download In-App Portal Sessions:** Save one-time sessions for login-walled portals (`LinkedIn`, `Google`, `Microsoft / Workday`, `Unstop`, `Naukri`, or custom portals) directly inside the website via fast headless sign-in and an interactive in-page verification relay — no browser extensions or external downloads required.
- **Smart ATS Engines + AI HTML/CSS Extractor:** Dedicated automation for **Greenhouse**, **Lever**, **Ashby**, **Workday**, **Google Forms**, **Unstop**, **Eightfold**, **LinkedIn Easy Apply & External Apply**, plus a universal **AI HTML/CSS Form Extractor** for custom career sites.
- **Live Audit Job Log:** Records every application timestamp, company, role, mode, portal URL, and exact stage-level failure details with retry support.

---

## Production Architecture

```text
┌────────────────────────────────────────────────────────────────────┐
│  Vercel Edge CDN — Next.js 14 Frontend                             │
│  https://campus-era-applypilot-ai.vercel.app                       │
└───────────────────────────────┬────────────────────────────────────┘
                                │ HTTPS + JWT
┌───────────────────────────────▼────────────────────────────────────┐
│  Azure VM — Caddy/Nginx TLS Reverse Proxy                          │
│  ├── FastAPI Backend (:8000) — Auth, 3-Mode Scheduler, Vault       │
│  ├── AI Service (:8001) — Resume ATS, HTML/CSS Extractor,          │
│  │     Playwright Headless Browser & Interactive Session Relay     │
│  └── Redis (:6379) — Rate Limits & Ephemeral State                 │
└───────────────────────────────┬────────────────────────────────────┘
                                │ Async SQLAlchemy Pool
┌───────────────────────────────▼────────────────────────────────────┐
│  Neon Serverless PostgreSQL                                        │
│  Users · Profiles · Vault Docs · Resumes · Scanned Jobs · Job Logs │
└────────────────────────────────────────────────────────────────────┘
```

---

## Tech Stack

- **Frontend:** Next.js 14 App Router, TypeScript, CampusEra Dynamic Palette
- **Backend:** Python 3.11+, FastAPI, SQLAlchemy (asyncpg), APScheduler, Fernet Vault Encryption
- **Browser & AI Worker:** Playwright Chromium, PyMuPDF (`fitz`), BeautifulSoup4, multi-provider LLM support
- **Infrastructure:** Vercel (Frontend), Neon Postgres (DB), Docker Compose + Nginx + Caddy (Azure VM)

---

## Local Development

```bash
# 1. Configure environment
cp .env.example .env

# 2. Start Backend, AI Service, Postgres & Redis
docker compose up -d --build

# 3. Start Web Frontend
cd web && npm install && npm run dev
```

- Web App: `http://localhost:3000`
- Backend API Docs: `http://localhost:8000/docs`
- AI Service Health: `http://localhost:8001/health`
