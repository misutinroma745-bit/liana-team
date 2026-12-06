#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
DIR="$(pwd)"
USER_NAME="$(whoami)"

mkdir -p ~/.config/systemd/user

cat > ~/.config/systemd/user/liana-post-bot.service <<SERVICE
[Unit]
Description=Liana Team Post Bot
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$DIR
ExecStart=/usr/bin/python3 -u $DIR/bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
SERVICE

cat > ~/.config/systemd/user/liana-support-bot.service <<SERVICE
[Unit]
Description=Liana Team Support Bot
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$DIR
ExecStart=/usr/bin/python3 -u $DIR/support_bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
SERVICE

cat > ~/.config/systemd/user/liana-referral-bot.service <<SERVICE
[Unit]
Description=Liana Team Referral Bot
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$DIR
ExecStart=/usr/bin/python3 -u $DIR/referral_bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
SERVICE

systemctl --user daemon-reload
systemctl --user enable --now liana-post-bot.service liana-support-bot.service liana-referral-bot.service
loginctl enable-linger "$USER_NAME" || true

echo
systemctl --user status liana-post-bot.service liana-support-bot.service liana-referral-bot.service --no-pager | grep -E "Active:|●" || true
