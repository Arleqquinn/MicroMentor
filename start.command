#!/bin/sh
set -eu
cd "$(dirname "$0")"
if ! docker compose version >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
  echo 'Запусти Docker Desktop или Docker Engine с Compose v2 и повтори запуск.' >&2
  exit 1
fi
if [ ! -f .env ]; then
  umask 077
  admin=$(openssl rand -hex 32)
  app=$(openssl rand -hex 32)
  jwt=$(openssl rand -hex 48)
  (set -C; printf 'POSTGRES_PASSWORD=%s\nAPP_DB_PASSWORD=%s\nJWT_SECRET=%s\n' "$admin" "$app" "$jwt" > .env)
fi
docker compose up -d --build --wait --wait-timeout 180
url="http://127.0.0.1:${WEB_PORT:-8080}"
echo "MicroMentor    $url"
echo "Swagger UI     http://127.0.0.1:${API_PORT:-8000}/docs"
echo 'Чтобы остановить приложение, выполни docker compose down в этой папке.'
if [ "$(uname -s)" = Darwin ]; then
  open "$url" || true
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$url" >/dev/null 2>&1 || true
fi
