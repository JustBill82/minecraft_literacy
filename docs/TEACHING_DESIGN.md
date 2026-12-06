# Teaching design

What the mod is trying to do, what early-literacy research says works for a pre-literate / early-reading child in creative play, what aggregate play data shows, and where those meet.

## Target learner stage

- Pre-K / early kindergarten player comfortable at a computer; **hearing and saying functional words is a goal in itself**, alongside print exposure.
- Beginning to recognize environmental print independently (STOP, MILK, DOG).
- Spends long stretches in the creative inventory browsing spawn eggs and **using the search box, sounding out letters to filter it**.

In Ehri's phase model, recognizing STOP by its sign is the *pre-alphabetic* phase (visual cues). Sounding out letters to type a search is the start of the *partial-alphabetic* phase: connecting some letters, usually the first and last, to sounds. The job now is to help that transition along: letter names → letter sounds → first-sound/last-sound connections → whole words.

## What the research supports (pre-K/K)

| Strategy | Evidence, briefly | Passive form in Minecraft |
| --- | --- | --- |
| **Letter-name knowledge** | One of the most reliable preschool predictors of later reading. Children use letter *names* to learn letter *sounds*, best when the sound starts the name (B, D, V, Z) (Treiman). | Letter clips whenever letters are visible or typed; consistent letter-name voice (the approved A–Z bank). |
| **Invented spelling / encoding** | Kindergarten invented spelling uniquely predicts reading growth beyond letter knowledge and phonological awareness; guided invented spelling produced more word reading than phoneme training (Ouellette & Sénéchal 2017; Sénéchal et al. 2012). | **The creative search box.** He already does this unprompted. Echo each typed letter; reward a correct filter with the word. |
| **Print referencing** | Drawing a child's attention to print (pointing at letters/words while reading) raises print knowledge in randomized classroom trials (Justice et al.). | Highlight each letter on the card in time with its spoken name; the card is the "pointing finger". |
| **Environmental print** | Programs that use labels and logos improve letter and print knowledge in 3–4-year-olds, especially when linked to letters rather than logos alone (Neumann). | Print on the things he cares about: word cards on spawned mobs, the word in item tooltips, and his own pen signs. |
| **Own name** | A child's name is among the first words read/written and anchors letter learning, though it covers only a few letters. | Optional configurable `name_card` on world join. |
| **Phonological awareness** (rhyme, first sound, syllables) | Part of the National Early Literacy Panel's strongest predictor set together with letter knowledge. Rhyme helps but should not gate letter work. | Colour the first letter on every card; split long words into syllables on the card (ZOM·BI·FIED); rhyme pairs that occur naturally (BEE/TREE, CAT/BAT, FOX/BOX). |
| **Spaced, varied exposure** | Incidental word learning grows with the number of encounters; vivid, emotionally salient words stick better than frequent ones. | Expanding per-word gaps instead of a flat cooldown; favour words he has met least. |
| **No quizzes for this age** | Existing Minecraft word mods (MineLingo, QuizCraft, Englearning) interrupt play with quizzes and penalties and target older learners. | Keep everything ambient: no gates, no right/wrong, no rewards that can be lost. |

Two tensions to keep visible:

1. **Functional words vs. what he loves.** `socratic-design.md` argues for transferable nouns (ROCK, TREE, COW). The telemetry says his attention is on PILLAGER, PIGLIN, BREEZE. Both earn a place: motivating words drive the encoding and letter-name practice that transfers to any word, while everyday nouns carry the speech goal. Keep generic labels for blocks and items; use real names for mobs he searches for.
2. **Long words.** ZOMBIFIED PIGLIN is 15 letters and 9.3 s of audio. Letter-by-letter spelling of very long words is mostly noise at this stage; consider word-only audio plus a first-letter highlight for words over ~8 letters.

## What observed creative play shows (223 sessions)

From local daily rollups (see [TELEMETRY.md](TELEMETRY.md)):

- **Creative play, egg-centred.** 99,512 observed spawns. The most-selected unmapped items were all spawn eggs (pillager 1,700 selections, piglin 1,476, zombified piglin 1,381, evoker 1,341…). Those 35 mobs are now words.
- **Inventory time is real and invisible.** 1,577 creative-inventory visits, median 12 s, 90th percentile 43 s, about 10–18% of engaged time. The logger cannot see hovering or search text, so this is a floor.
- **Most chances to speak are suppressed.** 3,348 accepted vs 41,775 suppressed (56% cooldown, 44% card already showing). ZOMBIE alone was suppressed about 15,000 times during spawn bursts of up to 284 mobs a minute.
- **Hotbar and spawning carry most accepted exposures.** Screens other than the inventory are rare, except long idle stretches on the pause screen.

## Roadmap

The phased, actionable version is [TASKLIST.md](TASKLIST.md).

Ordered by expected learning per unit of work. Items 1–3 change behaviour inside the creative inventory, which earlier rules kept silent; they need the parent's go-ahead.

1. **Search-box letter echo.** Each typed letter plays its approved letter clip; deleting is silent. When his filter matches exactly one mapped word, or the visible result set has a mapped item whose word starts with what he typed, show that word's card (without spelling audio, so it doesn't collide with typing). Log search text changes. *Encoding + letter names, in the activity he chose.*
2. **Card over screens + click-to-take speech.** Draw the card above the inventory, and say the word when he takes a mapped item from the creative grid (an intentional click, not hover).
3. **Inventory logging.** Record search text and items taken, so the effect of 1–2 can be measured.
4. **Karaoke card.** Light each letter as its clip plays (timings are deterministic: trimmed clip lengths + 250 ms gaps, emitted by `generate-audio`). Colour the first letter. *Print referencing + first sound.*
5. **Spaced exposure.** Replace the flat 60 s cooldown with a per-word gap that grows with recent exposures and shrinks for rarely seen words; rank simultaneous candidates by least-recently-heard.
6. **Word book.** A screen (key or inventory button) showing every word he has met this week with its item icon; clicking plays it. Borrowed from MineLingo's dictionary, without the quiz.
7. **Environmental print in the world.** Optional floating word labels over mobs he spawned (short range, visual only, no audio), and the word in item tooltips.
8. **Optional name card.** Configurable `name_card` on world join, once per session.
9. **Parent levers.** Config for word-only audio above N letters, inventory echo on/off, labels on/off.

## Sources

- Ehri's phases: [AFT](https://aft.org/node/100431), [UFLI summary](https://ufli.education.ufl.edu/wp-content/uploads/2022/01/EhriPhases.pdf)
- Letter names → sounds: [Treiman, "The roles of letter names and letter sounds"](https://profiles.wustl.edu/en/publications/the-roles-of-letter-names-and-letter-sounds-in-connecting-print-a/), [Which children benefit from letter names](https://profiles.wustl.edu/en/publications/which-children-benefit-from-letter-names-in-learning-letter-sound/)
- Invented spelling: [Sénéchal et al. 2012](https://link.springer.com/article/10.1007/s11145-011-9310-2/fulltext.html), [Ouellette & Sénéchal 2017 summary](https://www.readingrockets.org/resources/resource-library/invented-spelling-kindergarten-predictor-reading-and-spelling-grade-1)
- Print referencing: [Justice et al. 2009](https://pubs.asha.org/doi/10.1044/0161-1461%282008/07-0098%29), [Project STAR (WWC)](https://ies.ed.gov/ncee/wwc/Study/79870)
- Environmental print: [Neumann 2012](https://www.doi.org/10.1007/s11145-012-9390-7), [Yannikopoulou](https://l1research.org/article/view/217)
- Own name: [Both-de Vries & Bus](https://readingrecovery.org/wp-content/uploads/2021/10/LTL_12.2-BothDeVries-Bus.pdf)
- Phonological awareness / NELP: [Collaborative Classroom summary](https://www.collaborativeclassroom.org/blog/early-literacy-phonological-awareness-updated-part-2/)
- Incidental word learning from Minecraft video: [case study](https://e-journal.hamzanwadi.ac.id/index.php/veles/article/download/31954/9016/216818)
- Other Minecraft word mods: [MineLingo](https://modrinth.com/mod/minelingo), [LetterCraft](https://modrinth.com/datapack/lettercraft), [QuizCraft](https://modrinth.com/mod/quizcraft), [Englearning](https://www.curseforge.com/minecraft/mc-mods/englearning); Minecraft Education's [Immersive Reader](https://www.engadget.com/2019-06-20-microsoft-minecraft-education-edition-immersive-reader.html)
