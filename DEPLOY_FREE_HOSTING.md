# Live Deployment Guide — Vercel, GoDaddy & Free-Tier Hosting (~300 Users)

Your platform (`ApplyPilot AI / Hill Talks`) has:
- **Frontend (`web/`)**: Next.js 14
- **Backend API (`backend/`)**: FastAPI + background 3-mode scheduler + Live Feedback & Dynamic Config
- **Browser Worker (`ai_services/`)**: Playwright Chromium + noVNC (`Xvfb` / `x11vnc`)
- **Data Layer**: PostgreSQL 16 + Redis 7 + S3/MinIO

Because the Playwright browser worker runs real Chromium sessions, it needs **1–2 GB RAM** (especially with multiple users). Here are the best ways to host **300 users for free** using **Vercel**, **GoDaddy**, and **Free / 1-Year Free Trial** cloud providers.

---

## Best Setup A: Vercel (Frontend) + GoDaddy Domain + Free Cloud VM (Backend + Playwright)

### 1. Frontend on Vercel ($0 Free Hobby Tier)
1. Push your repo to GitHub.
2. In Vercel, import the repository and set **Root Directory** to `web`.
3. Add Environment Variables:
   - `NEXT_PUBLIC_API_URL=https://api.yourdomain.com/api/v1`
   - `NEXT_PUBLIC_WS_URL=wss://api.yourdomain.com/api/v1/ws`
4. Every time you fix a UI bug and `git push`, Vercel automatically rebuilds and goes live in ~45 seconds!

### 2. Custom Domain on GoDaddy
In GoDaddy DNS Management for `yourdomain.com`:
- `A` record `@` → `76.76.21.21` (Vercel)
- `CNAME` record `www` → `cname.vercel-dns.com`
- `A` record `api` → `<YOUR_BACKEND_VM_IP>` (points to your Nginx/Docker server with automatic HTTPS via Caddy/Certbot)

> Tip: GoDaddy often bundles a **free 1-year domain / trial** or discounted first-year domain, and Vercel gives **free SSL + global CDN** on custom domains.

### 3. Backend + Playwright + DB on Free / 1-Year Free Trial Cloud
Pick any one of these for `api.yourdomain.com`:
- **Oracle Cloud Always Free** (Best for Playwright): **4 OCPUs + 24 GB RAM + 200 GB storage ($0 forever)**. Runs `backend`, `ai-service`, `postgres`, `redis`, `minio`, and `nginx` together effortlessly.
- **AWS Free Tier (12 Months)** / **Google Cloud ($300 90-day credits + Always Free)** / **Azure 12-Month Free**: Run a Linux VM with Docker Compose.
- **Zero-VM Managed Split** (if you don't want a VM):
  - **PostgreSQL**: **Neon** or **Supabase** (Free tier, 500 MB+)
  - **Redis**: **Upstash** (Free tier)
  - **Resume/File Storage**: **Cloudflare R2** (10 GB free)
  - **Backend + Playwright Worker**: **Hugging Face Spaces (Docker Space — 2 vCPU, 16 GB RAM Free!)** or a small VPS.

---

## Best Setup B: All-in-One on One Free VM (Simplest — One URL)

If you want a single server with zero split CORS/domain setup:
1. Launch an Ubuntu VM (Oracle Always Free / AWS / GCP).
2. Clone the repo and create `.env` from `.env.example` with strong secrets (`JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, `MINIO_ROOT_PASSWORD`).
3. Start production containers:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
   docker exec hilltalks-backend alembic upgrade head
   ```
4. Point GoDaddy `A` record `@` → `<VM_IP>` and add Caddy/Certbot in front of port `80` for HTTPS.

---

## Dynamic Bug Fixing From Live User Feedback (No Redeploy Needed for Hotfixes!)

1. Every page has a floating **💬 Bug / Feedback** button (`web/src/components/FeedbackWidget.tsx`).
2. On failed job applications, users have a **1-click `🐛 Report` button** that attaches the job URL, company, and error message.
3. Open **`/admin/feedback`** as an admin to:
   - View every user bug report with exact page URL and error payload.
   - Mark bugs `investigating` or `fixed` with a reply shown directly inside the user's **My Reports** tab.
   - **Push instant live hotfixes without redeploying**:
     - Post a **Live Announcement / Fix Banner** to all users.
     - Toggle **Maintenance Mode** / **Auto-Apply Scheduler** on/off immediately.
     - Add new **Portal Domain Search Rules** in JSON (`extra_portal_search_map`) if a user reports an unrecognized job portal.
