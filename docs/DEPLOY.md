# Deploy and rollback

This mod targets Fabric Loader, Fabric API `>= 0.158.0+26.2`, Minecraft `~26.2`, and Java 25.

## Manual installation

1. Run `tools/check.sh` to build `build/libs/minecraft-literacy-0.1.0.jar`.
2. Copy the JAR into your Fabric instance's `mods/` folder alongside Fabric API.

## Scripted installation (Prism Launcher / SSH)

`tools/deploy.sh` supports a local `dev` Prism instance and an optional `remote` target over SSH:

```bash
tools/check.sh          # must pass
tools/deploy.sh dev     # try it locally first (override path with LITERACY_DEV_MODS_DIR)

# Optional remote install over SSH:
export LITERACY_REMOTE_HOST="player@192.168.1.50"
export LITERACY_REMOTE_MODS_DIR="/path/to/instance/.minecraft/mods"
export LITERACY_SSH_KEY="$HOME/.ssh/your_deploy_key"  # optional
tools/deploy.sh remote
```

`deploy.sh` refuses to run while Minecraft is open on the target, keeps the current JAR beside the new one as `minecraft-literacy-0.1.0.jar.pre-<UTC>` (Fabric only loads `.jar` files, so backups are inert), copies the new JAR, and checks its SHA-256. The launcher picks it up on the next start.

## Roll back

```bash
tools/deploy.sh remote rollback   # restores the newest .pre-* backup
```

Full removal: delete the literacy and Fabric API JARs from the instance's `mods/` directory (and optionally `config/literacy.json`).

## After a deploy

- Check `logs/latest.log` on the target for `Loaded <N> literacy concepts`, where `N` matches `uv run python tools/literacy_content.py stats`.
- If telemetry logging is enabled, run `tools/sync_telemetry.sh` later and compare daily rollups before and after the change (see [TELEMETRY.md](TELEMETRY.md)).
