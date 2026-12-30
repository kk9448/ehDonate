#!/bin/bash
# Keep reports outside the public release directory. Serve via an exact nginx location.
set -euo pipefail
umask 077
log=${1:?Provide the active nginx access log}
out=${2:-/var/lib/ehdonate-visitors}
test -r "$log"
shopt -s nullglob
logs=("$log" "$log".[0-9]*)
if [[ -n ${CLUB_LOG:-} ]]; then
  test -r "$CLUB_LOG"
  [[ ! "$log" -ef "$CLUB_LOG" ]]
  logs+=("$CLUB_LOG" "$CLUB_LOG".[0-9]* --combined)
fi
tmp=$(mktemp "$out/.report.XXXXXXXX")
trap 'rm -f "$tmp"' EXIT
LC_ALL=C PYTHONIOENCODING=utf-8 nice -n 15 python3 "$(dirname "$0")/visitors.py" \
  - "${logs[@]}" > "$tmp"
grep -q '^</body></html>' "$tmp"
chmod 0644 "$tmp"
mv -f "$tmp" "$out/index.html"
