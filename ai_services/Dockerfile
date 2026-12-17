FROM python:3.11-slim

WORKDIR /app

# Install system dependencies (Playwright browser deps + VNC/noVNC for browser streaming)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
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
    # --- noVNC / Virtual Display packages ---
    xvfb \
    x11vnc \
    fluxbox \
    websockify \
    supervisor \
    procps \
    net-tools \
    git \
    dbus \
    dbus-x11 \
    xdg-utils \
    && rm -rf /var/lib/apt/lists/*

# Install noVNC web client
RUN git clone --depth 1 https://github.com/novnc/noVNC.git /opt/noVNC \
    && ln -s /opt/noVNC/vnc.html /opt/noVNC/index.html

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright Chromium browser
RUN playwright install chromium

# Create directories for persistent data
RUN mkdir -p /app/browser_data /app/resumes /var/log/supervisor

# Supervisor config for managing Xvfb + x11vnc + websockify + app
COPY supervisord.conf /etc/supervisor/conf.d/supervisord.conf

COPY . .

EXPOSE 8001 6080

CMD ["/usr/bin/supervisord", "-c", "/etc/supervisor/conf.d/supervisord.conf"]
