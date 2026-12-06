# Task list

Working list for the teaching roadmap in [TEACHING_DESIGN.md](TEACHING_DESIGN.md). Research reasoning lives there; nothing in the game names or explains it. In-game, everything should feel like ordinary Minecraft with words in it.

Every feature has a plain on/off key in `config/literacy.json`, so the parent can turn any one off without a rebuild.

## Phase 0 — Voice and coverage (done 2026-10-10)

- [x] Inworld TTS 1.5 Max word voice, cloned from the Kokoro `af_heart` reference; loudness-matched to the letter bank.
- [x] Re-voice all words; parent spot-checked ~40 and approved.
- [x] 35 mob words from spawn-egg telemetry (PILLAGER, PIGLIN, BREEZE…).
- [x] Per-word card time (`display_seconds`) for clips longer than 8 s.
- [x] Stone bricks and variants → BRICK.

## Phase 1 — Building blocks

- [x] **Feature switches.** Config keys `typing_letters`, `inventory_words`, `letter_glow`, `spell_up_to_letters`, `growing_gaps`, `name_card`, defaulting on (except where noted). Old configs gain defaults.
- [x] **Letter sounds in the game.** Package the approved A–Z clips as `literacy:letter.a`…`z`, generated and validated with the rest.
- [x] **Letter timings.** `generate-audio` writes `assets/literacy/timings.json`: when each letter starts inside each combined clip. Without timings the card is simply drawn without the glow.
- [x] **Shared card renderer** used by the HUD and by screens, so new card features land in one place.

## Phase 2 — The creative inventory

- [x] **Typing letters.** In the creative search box, each newly typed letter plays its letter sound. Deleting, pasting, and repeated keys within 120 ms stay quiet.
- [x] **Search finds a word.** When his search text is exactly a word, or the start of exactly one known word that is visible in the results, show that word's card (word audio only, so it doesn't talk over his typing).
- [x] **Taking an item says it.** Clicking a known item in the creative grid shows its card and plays its clip, through the normal pacing rules.
- [x] **Card over screens.** The card draws above inventory screens instead of being hidden behind them.
- [x] **Inventory records.** Log search-text changes (settled, not every keystroke) and items taken from the grid.

## Phase 3 — The card

- [x] **First letter in colour.** The first letter of the spelled line is gold.
- [x] **Letters light up as they're spoken.** During the spelling part of the clip, each letter brightens in turn.
- [x] **Long words.** Words longer than `spell_up_to_letters` letters (default 8) play the word only; the card still shows every letter.

## Phase 4 — Pacing

- [x] **Growing gaps.** The gap before a word can repeat starts short and doubles each time it is shown in a session (30 s → 60 s → 2 min … capped at 10 min), so new and rare words get through more often. `growing_gaps: false` restores the flat cooldown.

## Phase 5 — Optional name card

- [x] **Name card.** On joining a world, optionally show a configured name concept with spelling once per session. The concept id comes from config (`name_card`, empty by default to keep it off) and its clips from a trigger-less vocabulary entry.

Phases 1–5 implemented; all automated checks pass.

## Trying it (parent session)

In a dev instance after `tools/deploy.sh dev`:

1. (Optional) Add a custom name concept and set `name_card` in `config/literacy.json`, then join a creative world: after ~3 s the name card appears and is spoken.
2. Open the inventory, type `pig` in the search box: each letter is said; after a moment PIG's card appears with the word only. Type `pigl` → PIGLIN.
3. Click a spawn egg in the grid: its word and letters play; the card stays visible over the inventory.
4. Watch the letters on the card: the first is gold, and each lights up as it is spoken.
5. Select a VINDICATOR egg in the hotbar: the word is said without letters (longer than 8).
6. Spawn many zombies: ZOMBIE comes back after 30 s, then 1 min, 2 min…
7. Check `config/literacy.json` now lists the new switches; turn one off, restart, and confirm it stops.

## Later (hooks left, not built)

- [ ] Word book screen (needs a decision on remembering words across sessions).
- [ ] Words over mobs he spawned (client-side labels), and the word in item tooltips.
- [ ] Rhyme pairs and syllable breaks on the card.
- [ ] Promote staged packs where they fit his play.

## Verification for each phase

`tools/check.sh` green; the new logic covered by fake-clock unit tests; a short session in the dev instance (`tools/deploy.sh dev`) before deploying to a remote instance (`tools/deploy.sh remote`).
