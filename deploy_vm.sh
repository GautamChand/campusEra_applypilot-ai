#!/usr/bin/env bash
set -euo pipefail

# One-command Linux cloud VM bootstrap for ApplyPilot AI / Hill Talks
# Tested for Ubuntu 22.04 / 24.04 (Oracle Always Free, AWS EC2, GCP, DigitalOcean)

if [ ! -f .env ]; then
  echo "Creating .env from .env.production.example..."
  cp .env.production.example .env
  JWT_VAL=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")
  DB_PW=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
  MINIO_PW=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
  sed -i "s|CHANGE_ME_RUN_PYTHON_SECRETS_TOKEN_URLSFE_64|${JWT_VAL}|g" .env
  sed -i "s|CHANGE_ME_STRONG_DB_PASSWORD|${DB_PW}|g" .env
  sed -i "s|CHANGE_ME_MINIO_USER|hilltalksadmin|g" .env
  sed -i "s|CHANGE_ME_STRONG_MINIO_PASSWORD|${MINIO_PW}|g" .env
  echo "Generated strong secrets inside .env — please edit APP_PUBLIC_URL, ADMIN_EMAILS, and CORS_ORIGINS before going public!"
fi

echo "Building & starting production containers..."
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

echo "Waiting for backend health..."
for i in $(seq 1 20); do
  if curl -fsS http://localhost/health >/dev/null 2>&1; then
    echo "Service healthy! Next: point Caddy (DOMAIN=api.yourdomain.com caddy run --config Caddyfile) for HTTPS."
    exit 0
  fi
  sleep 3
done

echo "Check docker logs if healthcheck did not respond yet."
docker compose ps
