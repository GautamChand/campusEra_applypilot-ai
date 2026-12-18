#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Azure / Cloud VM One-Shot Production Setup (Supports Neon Cloud DB + Vercel)
# ==============================================================================

# 0. Ensure 2 GB swap exists on low-RAM free-tier VMs so Docker builds never OOM
if [ "$(swapon --show | wc -l)" -eq 0 ]; then
  echo "Creating 2G swapfile for reliable container builds..."
  sudo fallocate -l 2G /swapfile 2>/dev/null || sudo dd if=/dev/zero of=/swapfile bs=1M count=2048
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
fi

# 1. Install Docker + Compose plugin + Caddy if missing
if ! command -v docker >/dev/null 2>&1; then
  echo "Installing Docker..."
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER" || true
fi

if ! command -v caddy >/dev/null 2>&1; then
  echo "Installing Caddy (automatic free HTTPS)..."
  sudo apt-get update -y && sudo apt-get install -y debian-keyring debian-archive-keyring apt-transport-https curl ca-certificates
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
  sudo apt-get update -y && sudo apt-get install -y caddy
fi

# 2. Open ports 80 & 443 in Ubuntu firewall if iptables/ufw is active
if command -v iptables >/dev/null 2>&1; then
  sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT >/dev/null 2>&1 || true
  sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT >/dev/null 2>&1 || true
  sudo netfilter-persistent save >/dev/null 2>&1 || true
fi

# 3. Auto-detect Public IP and free sslip.io HTTPS hostname
PUBLIC_IP=$(curl -fsS -m 5 https://api.ipify.org || echo "127.0.0.1")
SSLIP_HOST="${PUBLIC_IP//./-}.sslip.io"

if [ ! -f .env ]; then
  echo "Creating .env with auto-generated strong secrets for https://${SSLIP_HOST} ..."
  cp .env.production.example .env
  JWT_VAL=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")
  DB_PW=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
  MINIO_PW=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
  sed -i "s|CHANGE_ME_RUN_PYTHON_SECRETS_TOKEN_URLSFE_64|${JWT_VAL}|g" .env
  sed -i "s|CHANGE_ME_STRONG_DB_PASSWORD|${DB_PW}|g" .env
  sed -i "s|CHANGE_ME_MINIO_USER|hilltalksadmin|g" .env
  sed -i "s|CHANGE_ME_STRONG_MINIO_PASSWORD|${MINIO_PW}|g" .env
  sed -i "s|^CORS_ORIGINS=.*|CORS_ORIGINS=https://${SSLIP_HOST}|g" .env
  sed -i "s|https://yourdomain.com|https://${SSLIP_HOST}|g" .env
  if [ -n "${DATABASE_URL:-}" ]; then
    sed -i "s|^DATABASE_URL=.*|DATABASE_URL=${DATABASE_URL}|g" .env
  fi
fi

# 4. Choose cloud slim mode (Neon DB + Vercel UI) if DATABASE_URL points outside local Docker postgres
if grep -qE "^DATABASE_URL=.*(neon\.tech|supabase\.co|amazonaws\.com|render\.com)" .env; then
  echo "Detected external managed PostgreSQL (Neon/Cloud) — using slim cloud stack (saves ~700 MB RAM)..."
  COMPOSE_ARGS="-f docker-compose.cloud.yml"
else
  echo "Using full local Docker Compose stack..."
  COMPOSE_ARGS="-f docker-compose.yml -f docker-compose.prod.yml"
fi

echo "Building & starting production containers..."
sudo docker compose ${COMPOSE_ARGS} up -d --build

echo "Waiting for backend health..."
for i in $(seq 1 35); do
  if curl -fsS http://127.0.0.1:8080/health >/dev/null 2>&1; then
    echo ""
    echo "=== BACKEND IS RUNNING ==="
    echo "Starting Caddy HTTPS reverse proxy for https://${SSLIP_HOST} ..."
    sudo DOMAIN="${SSLIP_HOST}" caddy stop >/dev/null 2>&1 || true
    sudo DOMAIN="${SSLIP_HOST}" caddy start --config Caddyfile
    echo ""
    echo "LIVE API READY: https://${SSLIP_HOST}/health"
    echo ""
    echo "Copy these 2 Env Vars into Vercel (Root Directory: web):"
    echo "  NEXT_PUBLIC_API_URL=https://${SSLIP_HOST}/api/v1"
    echo "  NEXT_PUBLIC_WS_URL=wss://${SSLIP_HOST}/api/v1/ws"
    exit 0
  fi
  sleep 4
done

echo "Timed out waiting for /health — check logs:"
sudo docker compose ${COMPOSE_ARGS} ps
sudo docker compose ${COMPOSE_ARGS} logs --tail 50
