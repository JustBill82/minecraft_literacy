#!/usr/bin/env bash
# Pull literacy telemetry from a remote instance, roll it up by day, archive old raw sessions,
# and optionally prune target raw sessions older than KEEP_DAYS once archived copies verify.
#
# Required environment variables:
#   LITERACY_REMOTE_HOST      e.g. player@192.168.1.50
#   LITERACY_REMOTE_LOGS_DIR  remote logs/player_actions/literacy directory
# Optional:
#   LITERACY_SSH_KEY          path to SSH private key
#   KEEP_DAYS                 days of raw sessions to keep unarchived (default: 7)
#   PRUNE=1                   enable verified remote pruning of archived sessions
set -euo pipefail

: "${LITERACY_REMOTE_HOST:?Set LITERACY_REMOTE_HOST (e.g. user@host)}"
: "${LITERACY_REMOTE_LOGS_DIR:?Set LITERACY_REMOTE_LOGS_DIR (path to remote logs/player_actions/literacy)}"

KEEP_DAYS="${KEEP_DAYS:-7}"
PROJECT="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="${LITERACY_PLAYDATA_DIR:-$PROJECT/playdata/remote}"
HOST="$LITERACY_REMOTE_HOST"
REMOTE="$LITERACY_REMOTE_LOGS_DIR"

SSH=(ssh -o StrictHostKeyChecking=yes)
if [ -n "${LITERACY_SSH_KEY:-}" ]; then
    SSH+=(-i "$LITERACY_SSH_KEY")
fi

mkdir -p "$ROOT/raw"
# Skip files already archived locally so a failed prune does not re-download them.
EXCLUDE="$(mktemp)"; trap 'rm -f "$EXCLUDE"' EXIT
for archive in "$ROOT"/archive/*.tar.zst; do
    [ -e "$archive" ] && zstd -dqc "$archive" | tar -t >> "$EXCLUDE"
done
rsync -a --exclude-from="$EXCLUDE" -e "${SSH[*]}" "$HOST:$REMOTE/" "$ROOT/raw/"
mkdir -p "$ROOT/logs"
rsync -a -e "${SSH[*]}" "$HOST:$REMOTE/../../latest.log" "$ROOT/logs/latest.log"

python3 "$PROJECT/tools/telemetry_rollup.py" "$ROOT" --keep-days "$KEEP_DAYS"

# Prune remotely only files whose checksum matches the copy inside a local archive.
for archive in "$ROOT"/archive/*.tar.zst; do
    [ -e "$archive" ] || continue
    zstd -dqc "$archive" | python3 -c '
import sys, tarfile, hashlib
with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as bundle:
    for member in bundle:
        data = bundle.extractfile(member).read()
        print(hashlib.sha256(data).hexdigest() + "  " + member.name)
'
done > "$ROOT/archive/SHA256SUMS"

[ "${PRUNE:-0}" = 1 ] || { echo "Local rollup/archive done; set PRUNE=1 to prune archived sessions on the target."; exit 0; }

# The target deletes a file only when its own hash equals the archived copy's hash.
"${SSH[@]}" "$HOST" "cd '$REMOTE' && python3 -c '
import sys, os, hashlib
removed = 0
for line in sys.stdin:
    digest, name = line.split(None, 1)
    name = name.strip()
    if os.path.isfile(name) and hashlib.sha256(open(name, \"rb\").read()).hexdigest() == digest:
        os.remove(name)
        removed += 1
print(f\"pruned {removed} archived sessions on target\")
'" < "$ROOT/archive/SHA256SUMS"
"${SSH[@]}" "$HOST" "du -sh '$REMOTE'"
