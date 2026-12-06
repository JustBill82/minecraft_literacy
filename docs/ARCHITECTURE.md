# Architecture

## Shape

```
content/vocabulary.json ──► packaged in JAR ──► VocabularyReloadListener ──► VocabularyCatalog (immutable)
                                                                                │ lookup(trigger, registry id)
 Fabric client events ──► trigger handlers ──► ExposureManager.tryExpose(concept)
                                                     │ accepted                    │ every decision
                                                     ▼                             ▼
                                   LiteracyHud card + LiteracyAudioPlayer    GameplayActionLogger (JSONL)
```

`src/main` holds Minecraft-independent core logic (unit-tested with fake clocks); `src/client` holds everything that touches Minecraft. There are no Mixins.

## Triggers

| Trigger | Handler | Fires when |
| --- | --- | --- |
| `attack_block` | `BlockAttackHandler` | He hits a mapped block (spectators excluded). |
| `attack_entity` | `EntityAttackHandler` | He hits a mapped mob. |
| `held_item` | `HotbarSelectionHandler` + `HotbarSelectionTracker` | A hotbar slot change settles for 350 ms on a mapped item. Initial selection, open screens, same-slot replacement, and rapid scrolling stay silent. |
| `place_block` | `CreativeInteractionHandler` + `PlacementObservationTracker` | The predicted placement position actually changes to the held block. |
| `spawn_entity` | `CreativeInteractionHandler` + `SpawnObservationTracker` | A matching mob loads within 3 blocks and 2 s of spawn-egg use. |
| `use_entity` | `CreativeInteractionHandler` | He right-clicks a mapped mob (feeding, shearing, leads). Names the mob; claims nothing about success. |

Screen-side sources (not vocabulary trigger types; they reuse the `held_item` table):

| Source | Class | Behaviour |
| --- | --- | --- |
| Typing in the creative search | `CreativeInventoryWatcher` | Each typed letter plays its letter sound (`literacy:letter.a`…). A held key repeating the same letter stays quiet for 120 ms. Pasting and deleting are silent. |
| Search lands on a word | `CreativeInventoryWatcher` + `SearchMatch` | 600 ms after typing stops, if the text equals a visible known word or is the start of exactly one, that word's card shows (word only). |
| Clicking a grid item | `CreativeInventoryWatcher` + `SlotGeometry` | A known item clicked in the creative grid gets its normal card and clip. |
| Joining a world | `NameCard` | The configured `name_card` word (if set) once, 3 s after play resumes. Its concept has no triggers. |

Each trigger is a separate registry-ID table in the vocabulary, so a block, its item, and its spawn egg are listed explicitly. Names are never inferred from ID strings at runtime.

## Exposure rules (`ExposureManager`)

- One card at a time. A request while a card is up is dropped (`active_card`), never queued.
- Gap before a word may repeat: with `growing_gaps` (default) 30 s after the first showing, doubling each time to a 10 min cap, reset each world session; otherwise the flat `concept_cooldown_seconds`. A concept's `cooldown_seconds` overrides both.
- Card time is the configured display (default 8 s) or the concept's `display_seconds`, whichever is longer, so a long clip like ZOMBIFIED PIGLIN finishes before its card fades.
- State resets on world join and disconnect.
- Every decision (`accepted`, `active_card`, `cooldown`) goes to the action log.

## Audio and the card

`SpeechPlan` picks the clip once and both the player and the card use it: word then letters by default; word only when `audio_mode` is `word`, when the word has more than `spell_up_to_letters` letters, or when the caller asks (search matches). `LiteracyAudioPlayer` plays it through the UI channel, stopping the previous clip; `playLetter` says single letters. A missing sound never blocks the card.

`CardRenderer` draws the card for both `LiteracyHud` (no screen open) and `ScreenCardOverlay` (above any in-game screen). The first letter is gold. With `letter_glow`, while letters are spoken the current one is bright and later ones dim, timed from `assets/literacy/timings.json` (`LetterTimings`); without timings the card is drawn plainly.

## Config (`config/literacy.json` in the instance)

| Key | Default | Range |
| --- | --- | --- |
| `display_duration_seconds` | 8 | 8–30 |
| `concept_cooldown_seconds` | 60 | 0–86400 |
| `audio_volume` | 0.75 | 0–1 |
| `audio_mode` | `combined` | `combined`, `word` |
| `action_logging_enabled` | true | |
| `typing_letters` | true | say letters typed into the creative search |
| `inventory_words` | true | search matches and grid clicks show words |
| `letter_glow` | true | letters light up as spoken |
| `spell_up_to_letters` | 8 | longer words are spoken without letters; 0 = always spell |
| `growing_gaps` | true | false = flat `concept_cooldown_seconds` |
| `name_card` | `""` | optional concept id shown on join; empty to turn off |

Older config files gain any missing keys (with defaults) the next time the game starts.

Malformed config falls back to defaults with a warning. Restart Minecraft after editing.

## Logging

`GameplayActionLogger` writes PAL-derived JSONL sessions (MIT, license in `META-INF/licenses/`) to `logs/player_actions/literacy/` through a bounded background queue (`logging/EventLog`). See [TELEMETRY.md](TELEMETRY.md).

## Tests

- Java (`./gradlew check`): parser and schema rules, catalog lookup, exposure timing, config bounds, hotbar/placement/spawn trackers, event log, packaged audio, and the canonical vocabulary checked against the real 26.2 registries.
- Python (`uv run python -m unittest discover -s tests`): letter bank, spelling assembly, audio format, card-time rules, staging workflows, action summaries.

`tools/check.sh` runs all of it.

## How the inventory work avoids Mixins (26.2)

The creative search `EditBox` is added with `addWidget`, so it is in `Screen.children()` with a public `getValue()`/`isFocused()`. Fabric's per-screen `afterCharType`, `beforeMouseClick`, `afterTick`, and `afterExtract` events supply typing, clicks, polling, and drawing. `Slot.x/y`, `Slot.container`, `getItem()`, and `getMenu()` are public; the container corner is computed from the fixed 195×136 creative size (`SlotGeometry`) because `leftPos/topPos` are protected. Grid slots are those whose container is not the player `Inventory`.
