# Minecraft Literacy Overlay

A quiet, client-only Fabric mod (Minecraft 26.2, mod ID `literacy`) that adds unobtrusive print and speech to a young child's ordinary creative play. When the player deliberately selects, places, spawns, hits, or uses something the mod knows, a two-line card shows the word and its letters, and a prerecorded clip says the word and spells it aloud: *"Creeper. C, R, E, E, P, E, R."*

No lessons, quizzes, scores, timers, or learner profiles. Zero Mixins—every Fabric hook observes and returns `PASS`, so vanilla gameplay is never altered.

## Highlights

- **250 curated concepts** with prerecorded mono 24 kHz OGG Vorbis audio packaged inside the mod JAR (run `uv run python tools/literacy_content.py stats` for exact counts).
- **Creative inventory literacy:** typing letters in the creative search box echoes each letter's name; landing on a matching word shows its card; clicking a known item in the grid speaks it, with the card rendered cleanly above screens.
- **Karaoke letter glow & first-letter color:** the first letter is highlighted in gold, and each letter brightens in sync with its spoken letter clip (`assets/literacy/timings.json`).
- **Smart pacing:** expanding per-word repeat gaps (30 s → 60 s → 2 min … capped at 10 min) and word-only speech for long words (> 8 letters by default), all configurable in `config/literacy.json`.
- **Optional personal name card:** parents can add their child's name as a trigger-less vocabulary entry and set `"name_card": "<concept_id>"` in `config/literacy.json` to greet them on world join (off by default).
- **Local, private play telemetry:** optional JSONL action logging (adapted from MIT-licensed [gigachadfr/PAL](https://github.com/gigachadfr/PAL)) stays 100% local so parents can see which objects their child gravitates toward without cloud uploads or profiles.

## Build & Verify

Requirements: **Java 25**, **[uv](https://docs.astral.sh/uv/)** (Python 3.12 tooling), and **`ffmpeg`** (`ffprobe` for audio validation). Everything below runs offline with zero external API keys:

```bash
uv sync
tools/check.sh    # validates vocabulary schema, letter bank, packaged audio, staged packs, Python + Java tests, and builds the JAR
```

The built mod lands at `build/libs/minecraft-literacy-0.1.0.jar`. Drop it into your Fabric 26.2 instance's `mods/` folder alongside Fabric API `>= 0.158.0`.

## Adding Words or a Custom Name Card

1. Add a concept entry to `content/vocabulary.json` (for a join-only name card, leave `"triggers": []` and set `"name_card": "<id>"` in `config/literacy.json`).
2. Generate audio (requires `DEEPINFRA_API_KEY` for the default Inworld TTS 1.5 Max voice profile, or remove `word_engine` from `tools/voice_profile.json` to fall back to local Kokoro):
   ```bash
   uv run python tools/literacy_content.py generate-audio --concept <id>[,<id>]
   ```
3. Verify and rebuild:
   ```bash
   tools/check.sh
   ```

See [docs/CONTENT.md](docs/CONTENT.md) for the full content, letter-bank, and voice workflow.

## Deploy & Local Telemetry Helpers

```bash
tools/deploy.sh dev            # install into a local Prism instance (override with LITERACY_DEV_MODS_DIR)
tools/deploy.sh remote         # install over SSH (set LITERACY_REMOTE_HOST and LITERACY_REMOTE_MODS_DIR)
tools/deploy.sh remote rollback
tools/sync_telemetry.sh        # pull local play logs, roll up by day, and archive old raw sessions
```

## Documentation

| Doc | What it covers |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Engineering and content guardrails for contributors and agents. |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Code map, triggers, timing rules, and `config/literacy.json` keys. |
| [docs/CONTENT.md](docs/CONTENT.md) | Adding words, the voice pipeline, the A–Z letter bank, and staging packs. |
| [docs/TELEMETRY.md](docs/TELEMETRY.md) | Local JSONL gameplay logging, rollups, archiving, and PAL attribution. |
| [docs/DEPLOY.md](docs/DEPLOY.md) | Local/remote Prism installation and rollback. |
| [docs/TEACHING_DESIGN.md](docs/TEACHING_DESIGN.md) | Early-literacy research foundation and roadmap. |
| [docs/TASKLIST.md](docs/TASKLIST.md) | Phased checklist and parent testing guide. |
| [docs/socratic-design.md](docs/socratic-design.md) | Standing design questions on functional vocabulary and quietness. |

## Attribution & License

- **License:** [MIT](LICENSE)
- **Telemetry EventLog:** Adapted from [gigachadfr/PAL](https://github.com/gigachadfr/PAL) (MIT, full notice packaged in `META-INF/licenses/PAL-MIT.txt`).
- **Voice tooling:** Word clips generated with Inworld TTS 1.5 Max (via DeepInfra) cloned from a Kokoro `af_heart` reference; letter-by-letter spellings are mechanically assembled from the A–Z bank in `tools/letter_bank/approved/`.
- **Platform:** Built for [Fabric Loader](https://fabricmc.net/) and [Fabric API](https://github.com/FabricMC/fabric). *Not an official Minecraft product; not approved by or associated with Mojang or Microsoft.*
