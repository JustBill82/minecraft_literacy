#!/usr/bin/env bash
# Install or roll back the built literacy JAR.
#   tools/deploy.sh dev              local Prism instance (override with LITERACY_DEV_MODS_DIR)
#   tools/deploy.sh remote           remote PC over SSH (configured via env vars below)
#   tools/deploy.sh remote rollback  restore the newest .pre-* backup on the target
#
# Environment variables for `remote`:
#   LITERACY_REMOTE_HOST      e.g. player@192.168.1.50
#   LITERACY_REMOTE_MODS_DIR  remote .minecraft/mods directory
#   LITERACY_SSH_KEY          optional path to SSH private key
#
# The current JAR is kept beside the new one as a non-loadable `<jar>.pre-<UTC>` backup.
# Minecraft must not be running on the target; the launcher picks up the JAR on next launch.
set -euo pipefail

TARGET="${1:?usage: deploy.sh dev|remote [rollback]}"
ACTION="${2:-install}"
PROJECT="$(cd "$(dirname "$0")/.." && pwd)"
JAR_NAME="minecraft-literacy-0.1.0.jar"
JAR="$PROJECT/build/libs/$JAR_NAME"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"

SSH_OPTS=(-o StrictHostKeyChecking=yes)
if [ -n "${LITERACY_SSH_KEY:-}" ]; then
    SSH_OPTS+=(-i "$LITERACY_SSH_KEY")
fi

case "$TARGET" in
    dev)
        MODS="${LITERACY_DEV_MODS_DIR:-$HOME/.var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/instances/Minecraft Literacy Dev/.minecraft/mods}"
        run() { bash -c "$1"; }
        ;;
    remote)
        : "${LITERACY_REMOTE_HOST:?Set LITERACY_REMOTE_HOST (e.g. user@host)}"
        : "${LITERACY_REMOTE_MODS_DIR:?Set LITERACY_REMOTE_MODS_DIR (path to remote mods/ dir)}"
        MODS="$LITERACY_REMOTE_MODS_DIR"
        SSH=(ssh "${SSH_OPTS[@]}" "$LITERACY_REMOTE_HOST")
        run() { "${SSH[@]}" "$1"; }
        ;;
    *) echo "unknown target: $TARGET (expected dev or remote)" >&2; exit 2 ;;
esac

if run "pgrep -f '[n]et.minecraft.client.main.Main' >/dev/null"; then
    echo "Minecraft is running on $TARGET; quit it first." >&2
    exit 1
fi

if [ "$ACTION" = rollback ]; then
    run "cd '$MODS' && latest=\$(ls -1t $JAR_NAME.pre-* | head -1) && cp -p \"\$latest\" $JAR_NAME && echo restored \$latest"
    exit 0
fi

[ -f "$JAR" ] || { echo "No built JAR; run tools/check.sh first." >&2; exit 1; }
LOCAL_SUM="$(sha256sum "$JAR" | cut -d' ' -f1)"
run "cd '$MODS' && if [ -f $JAR_NAME ]; then cp -p $JAR_NAME $JAR_NAME.pre-$STAMP; fi"
if [ "$TARGET" = dev ]; then
    cp "$JAR" "$MODS/$JAR_NAME"
else
    scp -q "${SSH_OPTS[@]}" "$JAR" "$LITERACY_REMOTE_HOST:$MODS/$JAR_NAME"
fi
REMOTE_SUM="$(run "sha256sum '$MODS/$JAR_NAME'" | cut -d' ' -f1)"
[ "$LOCAL_SUM" = "$REMOTE_SUM" ] || { echo "Checksum mismatch after copy; run: tools/deploy.sh $TARGET rollback" >&2; exit 1; }
echo "Installed $JAR_NAME ($LOCAL_SUM) on $TARGET; previous JAR kept as $JAR_NAME.pre-$STAMP"
