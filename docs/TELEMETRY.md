# Gameplay telemetry

The parent's September 5 direction is to reinforce the speech opportunities in his four-year-old's own creative play: choosing objects, building pens, spawning animals, and interacting with them. Spoken language matters in its own right. These records help the parent choose what to support next; they do not assess the child, infer comprehension, or build a learner profile.

## PAL integration and license

This mod integrates an adaptation of [gigachadfr/PAL](https://github.com/gigachadfr/PAL)'s `26.1.2/src/main/java/com/gigachad/pal/log/EventLog.java`, reviewed at commit `cda6e1c7a0048b0ea0f666add57883064905d610`. The original is MIT-licensed, copyright 2025 gigachadfr; the complete license ships in `META-INF/licenses/PAL-MIT.txt` inside the JAR.

The integration preserves PAL's `t`, `lvl`, `type`, `msg`, and optional `data` JSONL envelope. It adds a schema version, unique session ID, sequence number, full UTC timestamps, and monotonic elapsed milliseconds. This is an adapted logging subsystem inside `literacy.jar`, not a bundled upstream PAL mod or a promise of compatibility with its live commentary bot. No separate PAL JAR is needed.

The upstream version overwrites `session.log` at each join. This adaptation retains every session, rotates files at 16 MiB, and writes from a bounded background queue. Logs are buffered and flushed approximately once per second; a crash can lose the tail. Queue overload is reported by a `log_dropped` record on normal session close and a Minecraft log warning. A disk failure stops action logging for that session and warns once; speech/gameplay remain available. Normal disconnect and client shutdown drain and close the writer; shutdown waits at most two seconds for a slow disk.

Upstream gameplay/scene trackers and server Mixins are not imported. Existing client callbacks and small client-state observers supply the records needed here. The integration does not include the Python commentary bot, network uploads, chat text, server addresses, player names, custom item text, OS keys, or passive crosshair tracking.

## Settings and files

The instance's `config/literacy.json` accepts:

```json
{
  "display_duration_seconds": 8.0,
  "concept_cooldown_seconds": 60,
  "audio_volume": 0.75,
  "audio_mode": "combined",
  "action_logging_enabled": true
}
```

Existing configs that omit the two new keys receive these defaults. `audio_mode` can be `combined` (word then spelling) or `word`; the display still lasts at least eight seconds. Set `action_logging_enabled` to `false` and restart to stop logging. Files already recorded remain available.

Each world join creates uniquely named `session-<UTC timestamp>-<UUID>-<part>.jsonl` files under the Minecraft instance's `logs/player_actions/literacy/`. Disconnect closes that session; changing dimension stays in the same session. Files are never automatically deleted: copy/archive the directory after the observation week and disable logging if finished. The repository ignores logs and build outputs.

## What records mean

| Event | Meaning |
| --- | --- |
| `session_start`, `session_end` | Session boundaries and speech configuration. |
| `hotbar_selected` | Tick-observed slot change, numbered 1–9, with selected item and mapped concept if available. `initial: true` is the world-load baseline, not a deliberate choice. |
| `inventory_snapshot` | Initial or changed player inventory, storing nonempty slots by registry ID/count; missing slots are empty. It catches creative replacements in the same hotbar slot. It does not record individual menu clicks, search text, or item NBT. |
| `screen_changed` | Screen class opened/closed, including creative inventory; no text contents. |
| `attack_block`, `attack_entity`, `use_block`, `use_entity`, `use_item` | Local callback attempts, including unmapped objects. A click may invoke multiple callbacks/hands. These are not success counts or raw physical keypresses. |
| `block_broken` | Fabric's client block-break observation. |
| `place_block_observed` | The expected placement position changed to a block belonging to the held item. |
| `spawn_entity_observed` | A matching entity loaded within three blocks and two seconds of spawn-egg use. |
| `use_entity_observed` | An intentional interaction with an entity; no claim that feeding, shearing, taming, or leading succeeded. |
| `literacy_exposure` | Concept/word and `accepted`, `active_card`, or `cooldown`. Acceptance means a card/audio request, not proof the sound played, was heard, or produced learning. |
| `dimension`, `player_state` | Dimension changes and state samples roughly every five seconds at normal tick rate, with position, health, food, creative/flying/sprinting state and selected object. |
| `inventory_search` | The creative search text 600 ms after he stops typing (his own typing; stays on the PC). |
| `inventory_take` | An item clicked in the creative grid, with its word if known. |
| `log_dropped` | Writer overload; the dataset is incomplete by the reported number of events. |

Placement uses client-visible prediction; a server can later undo it. Spawn correlation is intentionally bounded, but cannot establish authoritative ownership if another player spawns the same species nearby at the same time. Failed or delayed spawns beyond two seconds stay silent. Initial chunk loads/existing animals alone do not trigger speech. These limitations matter when interpreting counts.

The logger operates independently of speech eligibility: rapid selections, inventory changes, and use attempts are recorded even when the overlay is silent. It captures semantic gameplay observations, not every Minecraft input or action category. Boats, buckets, item drops, crafting, and inventory transfers may be visible as use attempts or inventory changes rather than attributed success events.

## Review

The normal loop is `tools/sync_telemetry.sh` (pull, roll up by day, archive; see below), then read `playdata/remote/rollups/*.json`. For an ad-hoc look at raw sessions:

```bash
python3 tools/summarize_actions.py playdata/remote/raw > /tmp/literacy-week-summary.json
```

`summarize_actions.py` counts selected items, unmapped selections, action/object combinations, and accepted/suppressed exposures, skipping duplicate event identities and reporting malformed lines. Duration includes idle and paused time. Neither tool makes network calls.

Useful questions: Which objects does the player choose most, and which of those have no word? Are speech opportunities lost to an active card or to cooldown? How long are inventory visits, and what items are taken out? Change one setting or content group at a time and compare the days before and after. Counts show opportunities, not learning.

## Retention and rollups

`tools/sync_telemetry.sh` pulls the deployed instance's sessions into `playdata/remote/raw/` (ignored by Git), writes one mergeable per-day summary to `playdata/remote/rollups/YYYY-MM-DD.json` via `tools/telemetry_rollup.py`, and packs raw sessions older than `KEEP_DAYS` (default 7) into `playdata/remote/archive/YYYY-MM.tar.zst` with `SHA256SUMS`. Raw JSONL compresses about 33:1. `PRUNE=1 tools/sync_telemetry.sh` additionally deletes target sessions whose hash matches an archived copy. Rollups include engaged minutes by screen, creative-inventory visit durations and items taken, hotbar choices, unmapped choices, spawns, exposures by word/outcome, and action/object counts.
