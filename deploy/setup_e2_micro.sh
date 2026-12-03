#!/usr/bin/env bash
# Script de aprovisionamiento para VM Ubuntu e2-micro (Always Free $0 USD/mes)
set -euo pipefail

# 1. Crear 2 GB de swap para que Playwright (Chromium) corra estable en 1 GB RAM
if [ ! -f /swapfile ]; then
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi

# 2. Instalar dependencias del sistema (Python, Redis, Nginx)
sudo apt-get update
sudo apt-get install -y python3.12 python3.12-venv redis-server nginx certbot python3-certbot-nginx

# 3. Habilitar Redis
sudo systemctl enable --now redis-server

echo "Listo. Ahora clona EK10 en /opt/ek10, instala backend/.venv y corre: playwright install chromium --with-deps"
