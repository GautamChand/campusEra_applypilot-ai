#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Oracle Cloud Always Free (Ubuntu) / Any Linux VM One-Shot Production Setup
# ==============================================================================
# Run on your Ubuntu VM:
#   git clone https://github.com/GautamChand/campusEra_applypilot-ai.git
#   cd campusEra_applypilot-ai
#   chmod +x deploy_vm.sh && ./deploy_vm.sh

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
  sudo apt-get update -y && sudo apt-get install -y debian-keyring debian-archive-keyring apt-transport-https curl
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
  sudo apt-get update -y && sudo apt-get install -y caddy
fi

# 2. Open ports 80 & 443 in Ubuntu firewall (Oracle Cloud Ubuntu images block 80/443 in iptables by default)
if command -v iptables >/dev/null 2>&1; then
  sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT || true
  sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT || true
  sudo netfilter-persistent save >/dev/null 2>&1 || true
fi

# 3. Auto-detect Public IP and free sslip.io HTTPS hostname if .env does not exist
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
fi

echo "Building & starting production containers..."
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

echo "Waiting for backend health..."
for i in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8080/health >/dev/null 2>&1; then
    echo ""
    echo "=== BACKEND IS RUNNING ==="
    echo "Now enable free HTTPS on https://${SSLIP_HOST}:"
    echo "  sudo DOMAIN=${SSLIP_HOST} caddy start --config Caddyfile"
    echo ""
    echo "Your API URL for Vercel:"
    echo "  NEXT_PUBLIC_API_URL=https://${SSLIP_HOST}/api/v1"
    echo "  NEXT_PUBLIC_WS_URL=wss://${SSLIP_HOST}/api/v1/ws"
    exit 0
  fi
  sleep 4
done

echo "Timed out waiting for /health — check logs with: sudo docker compose logs --tail 50"
sudo docker compose ps
