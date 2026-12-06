#!/usr/bin/env bash
# Every offline gate before a JAR is installed anywhere. Needs no network and no speech engine.
set -euo pipefail
cd "$(dirname "$0")/.."

uv run python tools/literacy_content.py validate
uv run python tools/literacy_content.py validate-letter-bank
uv run python tools/literacy_content.py validate-audio
uv run python content_staging/staging_content.py validate
uv run python -m unittest discover -s tests -q
./gradlew check build --console=plain -q
uv run python tools/literacy_content.py stats
sha256sum build/libs/minecraft-literacy-*[0-9].jar
