#!/usr/bin/env bash
# 在项目装好依赖、构建网页后执行。使用当前 Node 的绝对路径，开机无需加载 nvm。
set -eu
cd "$(dirname "$0")/.."
root="$PWD"
node="$(command -v node)"
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
test -x .venv/bin/pipeline && test -f frontend/dist/index.html && test -f services/dailyhot/node_modules/dailyhot-api/dist/app.js || {
    echo '请先安装 Python 和 DailyHotApi 依赖并构建前端。' >&2
    exit 1
}
mkdir -p "$units"

cat > "$units/dailyhot-api.service" <<EOF
[Unit]
Description=纸间编辑室 · DailyHotApi

[Service]
WorkingDirectory=$root/services/dailyhot
ExecStart="$node" server.mjs
ExecStartPost=/usr/bin/curl --noproxy 127.0.0.1 -fsS --retry 5 --retry-delay 1 --retry-connrefused --max-time 3 --output /dev/null http://127.0.0.1:6688/
Restart=on-failure
RestartSec=5s

[Install]
WantedBy=default.target
EOF

cat > "$units/zhijian-studio.service" <<EOF
[Unit]
Description=纸间编辑室 · 本地工作台

[Service]
WorkingDirectory=$root
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart="$root/.venv/bin/pipeline" serve --host 127.0.0.1 --port 8000
Restart=on-failure
RestartSec=5s

[Install]
WantedBy=default.target
EOF

cat > "$units/zhijian-radar.service" <<EOF
[Unit]
Description=纸间编辑室 · 按勾选采集热点
Wants=dailyhot-api.service
After=dailyhot-api.service

[Service]
Type=oneshot
WorkingDirectory=$root
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStartPre=-/usr/bin/nm-online --quiet --timeout=45
ExecStart="$root/.venv/bin/pipeline" radar-daily
EOF

cat > "$units/zhijian-radar.timer" <<'EOF'
[Unit]
Description=纸间编辑室 · 每天北京时间 08:00 采集热点

[Timer]
OnCalendar=*-*-* 08:00:00 Asia/Shanghai
AccuracySec=1s
Persistent=true

[Install]
WantedBy=timers.target
EOF

loginctl enable-linger "$(id -un)"
systemctl --user daemon-reload
systemctl --user enable --now dailyhot-api.service zhijian-studio.service zhijian-radar.timer
systemctl --user list-timers zhijian-radar.timer
