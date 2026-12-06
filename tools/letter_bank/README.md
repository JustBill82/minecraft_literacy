# Approved spelling letter bank

The `approved/` directory is the development-time source bank for spelling
audio. It must contain exactly these 26 files:

```text
A.ogg B.ogg C.ogg D.ogg E.ogg F.ogg G.ogg H.ogg I.ogg J.ogg K.ogg L.ogg M.ogg
N.ogg O.ogg P.ogg Q.ogg R.ogg S.ogg T.ogg U.ogg V.ogg W.ogg X.ogg Y.ogg Z.ogg
```

Each file is a parent-reviewed American-English letter name encoded as mono,
24 kHz OGG Vorbis. These files are generation inputs only: they are not sound
events and are never copied into `src/main/resources` or the runtime JAR.

The current A–Z set was parent-approved from
`build/letter-bank-context-candidates` on 2026-09-01. Regeneration does not
alter this approved directory unless `approve-letter-bank` is run explicitly.

Kokoro generates each candidate in the sentence `The letter is: X.` and the
tool saves only the timestamped `X` token. The sentence context prevents the
extra onsets and wrong vowels produced by bare, very short phoneme requests.

Generate ignored candidates for listening review:

```bash
uv run python tools/literacy_content.py generate-letter-bank
```

To replace only parent-rejected letters while preserving the approved
candidates around them:

```bash
uv run python tools/literacy_content.py generate-letter-bank --letter L --letter R
```

After every letter has been heard and approved, copy the complete candidate
directory into the approved bank with validation:

```bash
uv run python tools/literacy_content.py approve-letter-bank \
  --source build/letter-bank-candidates
uv run python tools/literacy_content.py validate-letter-bank
uv run python tools/literacy_content.py generate-audio --reuse-word-audio
```

The reuse flag preserves already approved spoken-word clips while rebuilding
all spelling and combined clips. Regenerate an explicitly rejected word clip
separately before the bank-wide rebuild.

Spelling generation then reads the canonical `spelling` array, decodes the
matching letter clips, trims each clip, and inserts exactly 250 ms of silence
between clips. Repeated letters are inserted as repeated clips.
