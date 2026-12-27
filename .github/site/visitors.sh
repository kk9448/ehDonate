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
dir="$HOME/.local/share/ehdonate-stats"
mkdir -p "$dir"
cd "$dir"
if ! env/bin/python -c 'import maxminddb' 2>/dev/null; then
  python3 -m venv env >&2
  env/bin/python -m pip install maxminddb >&2
fi
month=$(date -u +%Y-%m)
if [ ! -s "country-$month.mmdb" ]; then
  tmp=$(mktemp -d)
  trap 'rm -f "$tmp/db.gz" "$tmp/db"; rmdir "$tmp"' EXIT
  curl -fsSL "https://download.db-ip.com/free/dbip-country-lite-$month.mmdb.gz" -o "$tmp/db.gz"
  gzip -dc "$tmp/db.gz" > "$tmp/db"
  env/bin/python -c 'import maxminddb,sys; maxminddb.open_database(sys.argv[1]).close()' "$tmp/db"
  mv "$tmp/db" "country-$month.mmdb"
fi
shopt -s nullglob
PYTHONIOENCODING=utf-8 LC_ALL=C nice -n 15 env/bin/python - "country-$month.mmdb" "$log" "$log".[0-9]* <<'PYTHON'
REMOTE
cat "$(dirname "$0")/visitors.py"
echo PYTHON
} | ssh -T "$@" bash -s > "$report"
grep -q '^<!doctype html>' "$report"
echo "$report"
if [ "${VISITORS_OPEN:-1}" = 1 ]; then open "$report"; fi
