FROM python:3.11-slim

WORKDIR /workspace

# System deps: Nginx, Supervisor, Postgres client libs, Playwright Chromium + noVNC
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    nginx \
    supervisor \
    redis-server \
    git \
    procps \
    net-tools \
    curl \
    dbus \
    dbus-x11 \
    xdg-utils \
    xvfb \
    x11vnc \
    fluxbox \
    websockify \
    libnss3 \
    libatk-bridge2.0-0 \
    libdrm2 \
    libxcomposite1 \
    libxdamage1 \
    libxrandr2 \
    libgbm1 \
    libasound2 \
    libpango-1.0-0 \
    libcairo2 \
    libxshmfence1 \
    libcups2 \
    libxkbcommon0 \
    libxfixes3 \
    fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

# Install noVNC web client
RUN git clone --depth 1 https://github.com/novnc/noVNC.git /opt/noVNC \
    && ln -s /opt/noVNC/vnc.html /opt/noVNC/index.html

# Install Python deps (use separate virtualenvs to avoid any version conflicts)
COPY backend/requirements.txt /tmp/backend_req.txt
COPY ai_services/requirements.txt /tmp/ai_req.txt

RUN python -m venv /opt/venv_backend \
    && /opt/venv_backend/bin/pip install --no-cache-dir -r /tmp/backend_req.txt \
    && python -m venv /opt/venv_ai \
    && /opt/venv_ai/bin/pip install --no-cache-dir -r /tmp/ai_req.txt \
    && /opt/venv_ai/bin/playwright install chromium

COPY backend /workspace/backend
COPY ai_services /workspace/ai_services
COPY deploy/hf/nginx.conf /etc/nginx/nginx.conf
COPY deploy/hf/supervisord.conf /etc/supervisor/conf.d/supervisord.conf

RUN mkdir -p /data/uploads /data/browser_data /data/resumes /var/log/supervisor /var/lib/nginx \
    && chmod -R 777 /data /var/log/supervisor /var/lib/nginx /var/log/nginx /run

ENV APP_ENV=production \
    AI_SERVICE_URL=http://127.0.0.1:8001 \
    LOCAL_UPLOAD_DIR=/data/uploads \
    BROWSER_DATA_DIR=/data/browser_data \
    RESUME_DIR=/data/resumes \
    REDIS_URL=redis://127.0.0.1:6379/0 \
    AI_PROVIDER=offline

EXPOSE 7860

CMD ["/usr/bin/supervisord", "-c", "/etc/supervisor/conf.d/supervisord.conf"]
