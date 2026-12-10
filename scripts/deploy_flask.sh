#!/usr/bin/env bash
set -Eeuo pipefail

APP_NAME="$1"
REPOSITORY_URL="$2"
BRANCH="$3"
ENTRYPOINT="$4"
APP_ROOT="/opt/paas/$APP_NAME"

if [[ ! "$APP_NAME" =~ ^[a-z][a-z0-9-]{1,30}$ ]]; then
  echo "Nom d'application invalide." >&2
  exit 2
fi
if [[ ! "$REPOSITORY_URL" =~ ^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(\.git)?$ ]]; then
  echo "Seuls les depots GitHub publics sont acceptes." >&2
  exit 2
fi
if [[ ! "$BRANCH" =~ ^[A-Za-z0-9._/-]{1,100}$ ]] || [[ "$BRANCH" == *".."* ]]; then
  echo "Nom de branche invalide." >&2
  exit 2
fi
if [[ ! "$ENTRYPOINT" =~ ^([A-Za-z_][A-Za-z0-9_]*\.)*[A-Za-z_][A-Za-z0-9_]*:[A-Za-z_][A-Za-z0-9_]*$ ]]; then
  echo "Point d'entree Flask invalide." >&2
  exit 2
fi

export DEBIAN_FRONTEND=noninteractive
if ! cloud-init status --wait; then
  CLOUD_INIT_REPORT="$(cloud-init status --long 2>&1 || true)"
  printf '%s\n' "$CLOUD_INIT_REPORT" >&2
  if ! grep -q '^status: done$' <<< "$CLOUD_INIT_REPORT"; then
    echo "Cloud-Init n'a pas termine correctement." >&2
    exit 1
  fi
fi
apt-get update
apt-get -o DPkg::Lock::Timeout=300 install -y git nginx python3-venv python3-pip

install -d -o ubuntu -g ubuntu "$APP_ROOT"
git clone --depth 1 --branch "$BRANCH" "$REPOSITORY_URL" "$APP_ROOT/source"
python3 -m venv "$APP_ROOT/venv"

if [[ -f "$APP_ROOT/source/requirements.txt" ]]; then
  "$APP_ROOT/venv/bin/pip" install -r "$APP_ROOT/source/requirements.txt"
else
  "$APP_ROOT/venv/bin/pip" install Flask
fi
"$APP_ROOT/venv/bin/pip" install gunicorn
chown -R ubuntu:ubuntu "$APP_ROOT"

cat >"/etc/systemd/system/paas-$APP_NAME.service" <<UNIT
[Unit]
Description=PaaS application $APP_NAME
After=network.target

[Service]
User=ubuntu
Group=ubuntu
WorkingDirectory=$APP_ROOT/source
ExecStart=$APP_ROOT/venv/bin/gunicorn --workers 2 --bind 127.0.0.1:8000 $ENTRYPOINT
Restart=on-failure

[Install]
WantedBy=multi-user.target
UNIT

cat >/etc/nginx/sites-available/paas-app <<'NGINX'
server {
    listen 80 default_server;
    server_name _;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
NGINX

rm -f /etc/nginx/sites-enabled/default
ln -sfn /etc/nginx/sites-available/paas-app /etc/nginx/sites-enabled/paas-app
nginx -t
systemctl daemon-reload
systemctl enable --now "paas-$APP_NAME.service"
systemctl reload nginx
