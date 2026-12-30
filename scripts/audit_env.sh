#!/usr/bin/env bash
set -euo pipefail

# デプロイ監査用: .env のキー名と設定有無（SET / EMPTY）および override ファイルの有無のみを表示する。
# 秘密値そのものは一切出力しない。
# Usage: scripts/audit_env.sh [target_dir]

TARGET_DIR="${1:-$(cd "$(dirname "$0")/.." && pwd)}"

dump_env_keys() {
  local f="$1"
  echo "=== ENV KEYS: $f ==="
  if [ ! -e "$f" ]; then
    echo "(not found)"
    return 0
  fi
  if [ ! -r "$f" ]; then
    echo "(permission denied)"
    return 0
  fi
  if [ ! -f "$f" ]; then
    echo "(not a regular file)"
    return 0
  fi
  LC_ALL=C awk '
    NR==1 { sub(/^\357\273\277/, "") }
    /^[[:space:]]*#/ || /^[[:space:]]*$/ { next }
    {
      line = $0
      sub(/^[[:space:]]*(export[[:space:]]+)?/, "", line)
      idx = index(line, "=")
      if (idx == 0) next
      key = substr(line, 1, idx - 1)
      sub(/[[:space:]]+$/, "", key)
      if (key ~ /^[A-Za-z_][A-Za-z0-9_.-]*$/) {
        val = substr(line, idx + 1)
        state = (val ~ /^[[:space:]]*$/) ? "EMPTY" : "SET"
        print key " (" state ")"
      }
    }
  ' "$f"
}

dump_env_keys "${TARGET_DIR}/.env"
dump_env_keys "${TARGET_DIR}/db/.env"

echo "=== OVERRIDE FILES ==="
for dir in "${TARGET_DIR}" "${TARGET_DIR}/db"; do
  if [ -d "$dir" ]; then
    find "$dir" -mindepth 1 -maxdepth 1 -iname '*override*' -printf '%p (%y, %s bytes)\n' 2>&1
  else
    echo "$dir (directory not found)"
  fi
done
