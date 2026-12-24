#!/usr/bin/env bash
# 工作台、雷达和样本学习各自独立。未在工作台开启 AI 的平台只入库。
set -eu
cd "$(dirname "$0")/.."
root="$PWD"
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
test -x .venv/bin/pipeline || { echo '请先安装项目依赖。' >&2; exit 1; }
mkdir -p "$units"

cat > "$units/zhijian-skills.service" <<EOF
[Unit]
Description=纸间编辑室 · 更新样本并按需学习

[Service]
Type=oneshot
WorkingDirectory=$root
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStartPre=-/usr/bin/nm-online --quiet --timeout=45
ExecStart="$root/.venv/bin/pipeline" skills-daily
EOF

cat > "$units/zhijian-skills.timer" <<'EOF'
[Unit]
Description=纸间编辑室 · 每天北京时间 07:30 更新爆款样本

[Timer]
OnCalendar=*-*-* 07:30:00 Asia/Shanghai
AccuracySec=1s
Persistent=true

[Install]
WantedBy=timers.target
EOF

loginctl enable-linger "$(id -un)"
systemctl --user daemon-reload
systemctl --user enable --now zhijian-skills.timer
systemctl --user list-timers zhijian-skills.timer
