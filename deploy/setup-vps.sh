#!/usr/bin/env bash
set -euo pipefail

# Установка Liana Team ботов на Ubuntu VPS (Oracle Cloud Always Free)
# Запуск: bash deploy/setup-vps.sh

sudo apt-get update
sudo apt-get install -y python3 python3-venv git

mkdir -p ~/liana-team
# если репо уже склонирован рядом - просто обновляем
if [ -d ~/liana-team/.git ]; then
  cd ~/liana-team && git pull
else
  git clone https://github.com/misutinroma745-bit/liana-team.git ~/liana-team
fi

cd ~/liana-team

# создаём конфиги из примеров, если их ещё нет
[ -f config.json ] || cp config.example.json config.json
[ -f config_support.json ] || cp config_support.example.json config_support.json
[ -f config_referral.json ] || cp config_referral.example.json config_referral.json
[ -f referrals.json ] || cp referrals.example.json referrals.json

echo
echo "=== ВАЖНО ==="
echo "Заполни токены и настройки в файлах:"
echo "  ~/liana-team/config.json"
echo "  ~/liana-team/config_support.json"
echo "  ~/liana-team/config_referral.json"
echo "Потом запусти: bash ~/liana-team/deploy/install-services.sh"
