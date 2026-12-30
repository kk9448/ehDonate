#!/bin/bash
# Run on macOS. Pass SSH options before the SSH destination.
set -euo pipefail
if [ "$#" -eq 0 ]; then
  echo "用法: bash .github/site/visitors.sh [-p 端口] 用户@Vultr地址" >&2
  exit 2
fi
umask 077
report=$(mktemp -d)/visitors.html
{
cat <<'REMOTE'
set -eu
umask 077
log=/www/wwwlogs/sinner.ehentai.life.log
if [ ! -r "$log" ]; then
  echo "无法读取 $log，请确认该站的 Nginx access_log 路径和权限。" >&2
  exit 1
fi
shopt -s nullglob
PYTHONIOENCODING=utf-8 LC_ALL=C nice -n 15 python3 - - "$log" "$log".[0-9]* <<'PYTHON'
REMOTE
cat "$(dirname "$0")/visitors.py"
echo PYTHON
} | ssh -T "$@" bash -s > "$report"
grep -q '^<!doctype html>' "$report"
echo "$report"
if [ "${VISITORS_OPEN:-1}" = 1 ]; then open "$report"; fi
