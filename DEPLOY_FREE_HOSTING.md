# Live Deployment Guide — Vercel, GoDaddy & Free-Tier Hosting (~300 Users)

Your platform (`ApplyPilot AI / Hill Talks`) has:
- **Frontend (`web/`)**: Next.js 14
- **Backend API (`backend/`)**: FastAPI + background 3-mode scheduler + Live Feedback & Dynamic Config
- **Browser Worker (`ai_services/`)**: Playwright Chromium + noVNC (`Xvfb` / `x11vnc`)
- **Data Layer**: PostgreSQL 16 + Redis 7 + S3/MinIO

Because the Playwright browser worker runs real Chromium sessions, it needs **1–2 GB RAM** (especially with multiple users). Here are the best ways to host **300 users for free** using **Vercel**, **GoDaddy**, and **Free / 1-Year Free Trial** cloud providers.

---

## No-Credit-Card Option (Works with RuPay / No International Card): Vercel + Neon + Hugging Face Spaces (16 GB RAM Free!)

If Oracle/AWS/GCP rejects a RuPay debit card, deploy cleanly at **$0 with NO card required**:
1. **Database**: **[neon.tech](https://neon.tech)** (sign in with GitHub/Google -> create Postgres DB -> copy Connection String).
2. **Backend + Playwright + noVNC + Redis**: **[huggingface.co/new-space](https://huggingface.co/new-space)** (Space SDK = **Docker**, Hardware = **CPU Basic 2 vCPU / 16 GB RAM Free**). Use `deploy/hf/Dockerfile` (copy to root `Dockerfile` on the Space repo) and set Space Secrets: `DATABASE_URL`, `JWT_SECRET_KEY`, `CORS_ORIGINS`, `APP_PUBLIC_URL`, `ADMIN_EMAILS`.
3. **Frontend**: **[vercel.com](https://vercel.com)** -> Root Directory = `web`, set `NEXT_PUBLIC_API_URL=https://<your-hf-space>.hf.space/api/v1` and `NEXT_PUBLIC_WS_URL=wss://<your-hf-space>.hf.space/api/v1/ws`.

> **Also free without card (College Students)**: If you have a university email (e.g. `@gehu.ac.in` / `.edu`), **[Azure for Students](https://azure.microsoft.com/en-us/free/students/)** gives **$100 free credit with NO credit card**, and **[GitHub Student Pack](https://education.github.com/pack)** gives **$200 DigitalOcean credit**.

---

## Best Setup A: Vercel (Frontend) + GoDaddy / sslip.io Domain + Free Cloud VM (Backend + Playwright)

### 1. Push Code to GitHub (From This PC)
1. Create a private/public repo on GitHub (e.g., `https://github.com/<you>/applypilot-ai.git`).
2. Run from `AN_app`:
   ```powershell
   git remote add origin https://github.com/<you>/applypilot-ai.git
   git push -u origin main
   ```
   *(`.env`, cookies in `ai_services/browser_data/`, and local resumes are gitignored so nothing private is pushed.)*

### 2. Frontend on Vercel ($0 Free Hobby Tier)
1. Import the GitHub repository in **Vercel** and set **Root Directory** to `web`.
2. Add Environment Variables:
   - `NEXT_PUBLIC_API_URL=https://api.yourdomain.com/api/v1`
   - `NEXT_PUBLIC_WS_URL=wss://api.yourdomain.com/api/v1/ws`
   - `NEXT_PUBLIC_APP_NAME=ApplyPilot AI`
3. Deploy — every future `git push` auto-redeploys the frontend in ~45 seconds.

### 3. Custom Domain on GoDaddy
In GoDaddy DNS Management for `yourdomain.com`:
- `A` record `@` → `76.76.21.21` (Vercel)
- `CNAME` record `www` → `cname.vercel-dns.com`
- `A` record `api` → `<YOUR_CLOUD_VM_PUBLIC_IP>` (backend + Playwright worker)

> Tip: GoDaddy often bundles a **free 1-year domain / trial** or discounted first-year domain, and Vercel gives **free SSL + global CDN** on custom domains.

### 4. Backend + Playwright + DB on Free / 1-Year Free Trial Cloud VM
Pick any one of these for `api.yourdomain.com`:
- **Oracle Cloud Always Free** (Best for Playwright): **4 OCPUs + 24 GB RAM + 200 GB storage ($0 forever)**.
- **AWS Free Tier (12 Months)** / **Google Cloud ($300 90-day credits)** / **Azure 12-Month Free**: Run Ubuntu 22.04/24.04 with Docker.

On the Ubuntu VM (with ports `80` and `443` opened in cloud security firewall):
```bash
git clone https://github.com/<you>/applypilot-ai.git && cd applypilot-ai
cp .env.production.example .env
# Edit .env: set APP_PUBLIC_URL=https://yourdomain.com, ADMIN_EMAILS=you@gmail.com, CORS_ORIGINS=https://yourdomain.com,https://www.yourdomain.com
chmod +x deploy_vm.sh && ./deploy_vm.sh
# Start free automatic Let's Encrypt HTTPS in front of Nginx:
DOMAIN=api.yourdomain.com caddy start --config Caddyfile
```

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
