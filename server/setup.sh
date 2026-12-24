#!/bin/bash
# Sets up the always-on job checker on a fresh Ubuntu 22.04 or 24.04 server (x86-64).
# It does what the Windows "Job Watch PC check" task does: every 3 hours it reads the sites that block
# GitHub's servers (NADRA, NCCIA, Sindh Police, PPSC, Punjab Jobs Portal) and pushes docs/jobs_pc.json.
#
# Run it once, as root:   sudo bash setup.sh
# It will stop twice and ask you for something:
#   1. to add the key it prints to GitHub as a deploy key (with write access), then press Enter
#   2. to paste your ntfy topic (hidden while you type), or press Enter to skip ntfy alerts
set -euo pipefail

REPO="git@github.com:AttaMishwani/jobwatch.git"
HOME_DIR=/opt/jobwatch
APP="$HOME_DIR/repo"
HERE="$(cd "$(dirname "$0")" && pwd)"

[ "$(id -u)" -eq 0 ] || { echo "Please run with sudo: sudo bash setup.sh"; exit 1; }

echo "== 1/6 Installing git and Python"
apt-get update -q
DEBIAN_FRONTEND=noninteractive apt-get install -y -q git python3-venv python3-pip ca-certificates curl

echo "== 2/6 Creating the jobwatch user"
id jobwatch >/dev/null 2>&1 || useradd --system --create-home --home-dir "$HOME_DIR" --shell /bin/bash jobwatch
timedatectl set-timezone Asia/Karachi || true

echo "== 3/6 Making the GitHub key"
sudo -u jobwatch bash -c '
  mkdir -p ~/.ssh && chmod 700 ~/.ssh
  [ -f ~/.ssh/id_ed25519 ] || ssh-keygen -q -t ed25519 -N "" -C "jobwatch-server" -f ~/.ssh/id_ed25519
  ssh-keyscan -t ed25519 github.com >> ~/.ssh/known_hosts 2>/dev/null
  sort -u ~/.ssh/known_hosts -o ~/.ssh/known_hosts'
echo
echo "Add this key on GitHub:"
echo "  https://github.com/AttaMishwani/jobwatch/settings/keys/new"
echo "  Title: jobwatch server    Tick: Allow write access"
echo
cat "$HOME_DIR/.ssh/id_ed25519.pub"
echo
read -rp "Press Enter after you have added the key... " _
until sudo -u jobwatch ssh -o BatchMode=yes -T git@github.com 2>&1 | grep -q "successfully authenticated"; do
  read -rp "GitHub does not accept the key yet. Add it (with write access), then press Enter... " _
done

echo "== 4/6 Getting the code"
if [ ! -d "$APP/.git" ]; then sudo -u jobwatch git clone -q "$REPO" "$APP"; fi
sudo -u jobwatch git -C "$APP" config user.name "jobwatch-server"
sudo -u jobwatch git -C "$APP" config user.email "jobwatch@users.noreply.github.com"
sudo -u jobwatch git -C "$APP" config pull.rebase true

echo "== 5/6 Installing Python tools and Chrome (a few minutes)"
sudo -u jobwatch python3 -m venv "$HOME_DIR/venv"
sudo -u jobwatch "$HOME_DIR/venv/bin/pip" install -q --upgrade pip playwright
"$HOME_DIR/venv/bin/python" -m playwright install-deps chromium
"$HOME_DIR/venv/bin/python" -m playwright install chrome        # installs Google Chrome for the whole server

if [ ! -s "$HOME_DIR/topic.txt" ]; then
  read -rsp "Paste your ntfy topic (hidden), or press Enter to skip: " topic; echo
  if [ -n "$topic" ]; then
    printf '%s\n' "$topic" > "$HOME_DIR/topic.txt"
    chown jobwatch: "$HOME_DIR/topic.txt"; chmod 600 "$HOME_DIR/topic.txt"
  fi
fi

echo "== 6/6 Starting the 3-hourly timer"
install -m 755 -o jobwatch "$HERE/run.sh" "$HOME_DIR/run.sh"
install -m 644 "$HERE/jobwatch.service" /etc/systemd/system/jobwatch.service
install -m 644 "$HERE/jobwatch.timer" /etc/systemd/system/jobwatch.timer
systemctl daemon-reload
systemctl enable --now jobwatch.timer
echo "Running the first check now (1 to 3 minutes)..."
systemctl start jobwatch.service || true
tail -n 15 "$HOME_DIR/pc.log" || true
echo
echo "Done. Next checks:"; systemctl list-timers jobwatch.timer --no-pager | head -3
echo "Log: $HOME_DIR/pc.log     Run now: sudo systemctl start jobwatch"
