# Content and voice pipeline

`content/vocabulary.json` is the only source of live words. Everything packaged (clips, `sounds.json`) is generated from it.

## A concept

```json
{
  "id": "creeper",
  "word": "CREEPER",
  "spelling": ["C", "R", "E", "E", "P", "E", "R"],
  "cooldown_seconds": null,
  "triggers": [
    {"type": "attack_entity", "registry_ids": ["minecraft:creeper"]},
    {"type": "spawn_entity",  "registry_ids": ["minecraft:creeper"]},
    {"type": "use_entity",    "registry_ids": ["minecraft:creeper"]},
    {"type": "held_item",     "registry_ids": ["minecraft:creeper_spawn_egg"]}
  ],
  "audio": {
    "word":     {"text": "Creeper.", "event": "literacy:word.creeper"},
    "spelling": {"text": "C, R, E, E, P, E, R.", "event": "literacy:spelling.creeper"},
    "combined": {"text": "Creeper. C, R, E, E, P, E, R.", "event": "literacy:combined.creeper"}
  }
}
```

Rules the validators enforce:

- `spelling` must match `word` with spaces removed, one A–Z letter per entry. It is the only source of letter order for audio.
- A registry ID maps to at most one concept per trigger type, and must exist in the 26.2 registries (checked by `CanonicalVocabularyTest`).
- Blocks list their block IDs under `attack_block`/`place_block` and their item IDs under `held_item`; mobs list entity IDs under the three entity triggers and their spawn egg under `held_item`.
- `display_seconds` is written by `generate-audio` only when a combined clip runs past 8 s. Don't set it by hand.
- `triggers` may be empty for a word the mod shows by itself (such as an optional `name_card` concept).

Choosing labels: prefer an honest everyday noun he can carry out of the game (ROCK for stone and cobblestone, TREE for logs, BRICK for stone bricks). Use the in-game name when that is what he searches for and no everyday word fits (CREEPER, PIGLIN). See [socratic-design.md](socratic-design.md) and [TEACHING_DESIGN.md](TEACHING_DESIGN.md).

## Adding or changing words

1. Edit `content/vocabulary.json`.
2. `uv run python tools/literacy_content.py validate`
3. `uv run python tools/literacy_content.py generate-audio --concept <id>[,<id>...]`
4. Listen to `src/main/resources/assets/literacy/sounds/combined/<id>.ogg`.
5. `tools/check.sh`

For a batch of new or re-voiced words, `uv run python tools/literacy_content.py review-slate [--concept a,b]` writes `build/review/slate-NN.wav` (25 combined clips each, 1.5 s apart) with a numbered `slate-NN.txt` word list for listening straight through.

A mapping-only change (adding registry IDs to an existing concept) needs no new audio: validate and run `tools/check.sh`.

## How clips are made

| Part | Source |
| --- | --- |
| Spoken word | `word_engine` in `tools/voice_profile.json`: Inworld TTS 1.5 Max on DeepInfra, using a voice cloned from `tools/voice_reference/af_heart_reference.flac` (a Kokoro `af_heart` 0.9 sentence). Each word is trimmed and loudness-matched to the median letter clip. |
| Spelling | Mechanically assembled from `tools/letter_bank/approved/A.ogg`–`Z.ogg` with exactly 250 ms between letters. No TTS. Repeated letters are repeated copies. |
| Combined | Word + 500 ms + spelling. |

All clips are mono 24 kHz OGG Vorbis. `generate-audio` also copies the 26 approved letters to `sounds/letters/a.ogg`… (events `literacy:letter.a`…, used when he types) and rewrites `assets/literacy/timings.json`, the start of every spoken letter inside each combined clip, computed from the packaged clip lengths. `uv run python tools/literacy_content.py write-timings` redoes both offline. The source bank directory, reference recording, and any WAVs stay out of the JAR.

Engine notes:

- The DeepInfra key comes from `DEEPINFRA_API_KEY` or `~/.hermes/.env`. It is sent only in request headers.
- `generate-audio --reuse-word-audio` rebuilds spelling/combined clips from the existing word clips with no network calls (use after a letter-bank change).
- Removing `word_engine` from the profile falls back to local Kokoro (`uv sync`; CPU is fine).
- If the cloned voice is ever deleted on DeepInfra, run `uv run python tools/literacy_content.py register-voice` and put the printed ID in `voice_profile.json`.
- Cost is negligible: Inworld Max is $50 per million characters; the whole vocabulary is under 2,000 characters.

The parent chose Inworld by ear on 2026-10-10 against Kokoro, Qwen3-TTS, Chatterbox Turbo/Multilingual, and Audio8, all cloned from the same reference.

## Letter bank

`tools/letter_bank/approved/` holds 26 parent-approved letter names. Changing any letter requires a parent listen; see `tools/letter_bank/README.md` for the generate/approve commands. After a change, regenerate every spelling with `generate-audio --reuse-word-audio`.

## Staged content

`content_staging/` is an inert library of future concepts in eight phonics-ordered packs. Nothing there is packaged. See `content_staging/README.md`; promotion requires the parent's explicit approval through `content_staging/promote.py`.
