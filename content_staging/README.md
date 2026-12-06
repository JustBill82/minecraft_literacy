# Staged literacy content library

This directory is an inert future-content library. Nothing here is packaged into the mod, copied into `content/vocabulary.json`, or synthesized automatically.

The packs translate this early-literacy design into a Minecraft object vocabulary: concrete print-speech exposure first, then short vowels, digraphs, blends, vowel patterns, and larger words. Rhyme, contrast, and review links are planning metadata only. They do not introduce quizzes, grades, timers, lives, gates, or progress loss.

## Commands

```bash
uv run python content_staging/promote.py --wave first
uv run python content_staging/promote.py --wave tools
uv run python content_staging/promote.py --wave held
uv run python content_staging/pack_compiler.py compile
uv run python content_staging/pack_compiler.py coverage
uv run python content_staging/staging_content.py validate
uv run python content_staging/staging_content.py summary
uv run python content_staging/staging_content.py kokoro-manifest
uv run python content_staging/staging_content.py compose --pack 01_concrete_short_words
```

Bulk additions belong in `content_staging/source/extra_concepts.py`. The compiler fills spelling, audio prompts, adapter status, and family registry lists, then appends those concepts to the eight existing packs. It does not copy anything into `content/vocabulary.json`. `RETIRED_IDS` in that file drops Minecraft-coined names and game jargon so staged words stay ordinary English a child can carry outside the game.

Generated files go under `build/staged-content/`, which remains outside source control. `compose` reads the current runtime vocabulary schema and includes only triggers that the runtime supports and the staged data marks `available`. Available types are `attack_block`, `place_block`, `attack_entity`, `spawn_entity`, `use_entity`, and `held_item`; general block use and pickup remain unsupported. Availability never promotes staged content by itself. Composed audio keeps the runtime word, spelling, and combined clips; draft phonics cues stay in the staged packs and the Kokoro manifest.

The Kokoro prompt manifest retains review text and eventual packaged asset paths for `words/`, `spellings/`, `combined/`, and the reserved `phonics/` directory. It prepares metadata only; it does not run Kokoro or alter runtime assets.

After promotion, Kokoro `af_heart` at speed `0.9` generates only the spoken-word clip. The canonical `spelling` array is assembled from the parent-approved A–Z bank with fixed 250 ms gaps, and `combined` joins that word and spelling with the configured 500 ms gap. Manifest spelling/combined text remains review metadata, not a TTS prompt. Phonics prompts and individual sound-part cues are drafts and always carry `review_required: true`; short phonemes must be listened to and corrected by an adult before use.

Promotion is intentionally explicit:

1. Finish and test the relevant runtime milestone and trigger adapter.
2. Compose one or more packs into `build/staged-content/vocabulary.json`.
3. Review labels, mappings, and prompts.
4. With explicit parent approval, promote approved concepts through `content_staging/promote.py`.
5. Validate, generate and review static audio, then run `./gradlew check`.

Run `uv run python tools/literacy_content.py stats` for live counts. The remaining staged concepts stay inert: `BOX` awaiting a use adapter, and protected `ORE`, `LIGHT`, `WATER`, and `LAVA`. (`CUBE` was retired when MAGMA CUBE and SULFUR CUBE went live.)
