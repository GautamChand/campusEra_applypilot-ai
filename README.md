# Hill Talks

A college ecosystem platform for **Graphic Era Hill University** — combining social media, AI job assistant, and campus navigation.

## Campuses
- Graphic Era Deemed University
- Graphic Era Hill University, Dehradun
- Graphic Era Hill University, Bhimtal
- Graphic Era Hill University, Haldwani

## Tech Stack
- **Backend**: FastAPI (Python 3.11+)
- **Frontend**: Next.js 14 (Web) + React Native (Mobile)
- **Database**: PostgreSQL 16
- **Cache**: Redis 7
- **Storage**: MinIO (S3-compatible)
- **AI**: Offline open-source models (decoupled microservice)
- **Infrastructure**: Docker Compose + Nginx

## Quick Start

```bash
# Clone and setup
cp .env.example .env

# Start all services
docker compose up -d

# Access
# Web Dashboard: http://localhost:3000
# API Docs:      http://localhost:8000/docs
# MinIO Console: http://localhost:9001
```

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                    Nginx (Port 80)                   │
├──────────────────┬──────────────────────────────────┤
│  /api/* → FastAPI│  /* → Next.js Web Dashboard      │
├──────────────────┴──────────────────────────────────┤
│  FastAPI Backend (Port 8000)                         │
│  ├── REST API + WebSocket                            │
│  ├── PostgreSQL (Port 5432)                          │
│  ├── Redis (Port 6379)                               │
│  └── MinIO S3 (Port 9000)                            │
├─────────────────────────────────────────────────────┤
│  AI Service (Port 8001) — Decoupled Microservice     │
│  ├── Content Moderation (offline NLP + CV)            │
│  ├── Resume Agent (offline parsing + scoring)        │
│  └── Navigation Engine (A* pathfinding)              │
└─────────────────────────────────────────────────────┘
```

## Project Structure

See `docs/` for full documentation.

## License

Private — Graphic Era Hill University
"# Campus-SuperApp_HillTalks" 
