#!/usr/bin/env python3
"""Development-time content and voice-review tools for Minecraft Literacy."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from collections.abc import Mapping, Sequence
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
VOCABULARY_PATH = PROJECT_ROOT / "content" / "vocabulary.json"
SCHEMA_PATH = PROJECT_ROOT / "content" / "vocabulary.schema.json"
VOICE_PROFILE_PATH = PROJECT_ROOT / "tools" / "voice_profile.json"
DEFAULT_REVIEW_DIR = PROJECT_ROOT / "build" / "voice-review"
DEFAULT_LETTER_BANK_CANDIDATE_DIR = PROJECT_ROOT / "build" / "letter-bank-candidates"
WAV_SOURCE_DIR = PROJECT_ROOT / "tools" / "audio_source"
SOUND_ASSET_ROOT = PROJECT_ROOT / "src" / "main" / "resources" / "assets" / "literacy"
RUNTIME_RESOURCES_ROOT = PROJECT_ROOT / "src" / "main" / "resources"
SOUNDS_JSON_PATH = SOUND_ASSET_ROOT / "sounds.json"
SOUND_ROOT = SOUND_ASSET_ROOT / "sounds"
LETTER_BANK_ROOT = PROJECT_ROOT / "tools" / "letter_bank"
APPROVED_LETTER_BANK_DIR = LETTER_BANK_ROOT / "approved"
# Keep this alias intentionally short for callers that need to override the bank in
# tests or in a local review script.
LETTER_BANK_DIR = APPROVED_LETTER_BANK_DIR
LETTER_BANK_LETTERS = tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
LETTER_BANK_GAP_SECONDS = 0.25
CLIP_FOLDERS = {
    "word": "words",
    "spelling": "spellings",
    "combined": "combined",
}
CLIP_TYPES = ("word", "spelling", "combined")
# Approved letter clips are also packaged (lowercase names) so the game can say a
# letter on its own, e.g. when the player types into the creative search box.
LETTER_FOLDER = "letters"
TIMINGS_PATH = SOUND_ASSET_ROOT / "timings.json"
MIN_CLIP_DURATION_SECONDS = 0.2
MAX_CLIP_DURATION_SECONDS = 12.0
# The approved mechanical spelling bank makes LIGHTNING ROD the longest
# combined clip at 7.678 seconds. Keep the card and validation ceiling aligned
# at the next half-second boundary.
MAX_COMBINED_DURATION_SECONDS = 8.0
# Longer combined clips (ZOMBIFIED PIGLIN) carry a per-concept display_seconds
# so their card stays up until playback ends; the runtime caps it at 30 seconds.
MAX_DISPLAY_SECONDS = 30.0
DISPLAY_TAIL_SECONDS = 0.5


def combined_limit(concept: Mapping[str, Any]) -> float:
    return max(MAX_COMBINED_DURATION_SECONDS, float(concept.get("display_seconds") or 0))


def display_seconds_for(combined_seconds: float) -> float | None:
    """Card time needed for a clip, rounded up to half a second; None when the default suffices."""

    needed = math.ceil((combined_seconds + DISPLAY_TAIL_SECONDS) * 2) / 2
    if combined_seconds <= MAX_COMBINED_DURATION_SECONDS:
        return None
    if needed > MAX_DISPLAY_SECONDS:
        raise ValueError(f"Combined clip of {combined_seconds:.2f}s exceeds the {MAX_DISPLAY_SECONDS:.0f}s card ceiling")
    return needed

REVIEW_CANDIDATES = (
    ("heart", "af_heart"),
    ("bella", "af_bella"),
    ("heart-bella-blend", "af_heart,af_bella"),
)
REVIEW_SPEEDS = (0.9, 1.0)
SAMPLE_RATE = 24_000
LETTER_BANK_GAP_SAMPLES = int(round(SAMPLE_RATE * LETTER_BANK_GAP_SECONDS))

# Kokoro is unreliable when asked to synthesize a bare one-phoneme letter
# name. Give it ordinary sentence context, then retain only the final letter
# token using the timestamps returned by the pinned Kokoro pipeline.
LETTER_CANDIDATE_PROMPT = "The letter is: {letter}."
LETTER_CANDIDATE_TRAILING_PAD_SECONDS = 0.10


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def validate_vocabulary() -> dict[str, Any]:
    from jsonschema import Draft202012Validator

    vocabulary = load_json(VOCABULARY_PATH)
    schema = load_json(SCHEMA_PATH)
    errors = sorted(
        Draft202012Validator(schema).iter_errors(vocabulary),
        key=lambda error: tuple(str(part) for part in error.absolute_path),
    )
    if errors:
        formatted = []
        for error in errors:
            location = ".".join(str(part) for part in error.absolute_path) or "<root>"
            formatted.append(f"{location}: {error.message}")
        raise ValueError("Vocabulary schema validation failed:\n" + "\n".join(formatted))

    concept_ids: set[str] = set()
    trigger_keys: set[tuple[str, str]] = set()
    sound_events: set[str] = set()

    for concept in vocabulary["concepts"]:
        concept_id = concept["id"]
        if concept_id in concept_ids:
            raise ValueError(f"Duplicate concept id: {concept_id}")
        concept_ids.add(concept_id)

        if "".join(concept["spelling"]).upper() != concept["word"].replace(" ", "").upper():
            raise ValueError(f"Spelling does not match display word for concept: {concept_id}")

        for trigger in concept["triggers"]:
            for registry_id in trigger["registry_ids"]:
                key = (trigger["type"], registry_id)
                if key in trigger_keys:
                    raise ValueError(
                        f"Duplicate trigger mapping: {trigger['type']} / {registry_id}"
                    )
                trigger_keys.add(key)

        for clip in concept["audio"].values():
            event = clip["event"]
            if event in sound_events:
                raise ValueError(f"Duplicate sound event: {event}")
            sound_events.add(event)

    return vocabulary


def build_review_prompts(vocabulary: dict[str, Any]) -> list[tuple[str, str]]:
    prompts: list[tuple[str, str]] = []
    for concept in vocabulary["concepts"]:
        concept_id = concept["id"]
        prompts.append((f"{concept_id}-word", concept["audio"]["word"]["text"]))
        prompts.append(
            (f"{concept_id}-combined", concept["audio"]["combined"]["text"])
        )
    return prompts


def synthesize(pipeline: Any, text: str, voice: str, speed: float) -> Any:
    import numpy as np

    chunks = []
    for result in pipeline(text, voice=voice, speed=speed):
        if result.audio is not None:
            chunks.append(result.audio.detach().cpu().numpy())
    if not chunks:
        raise RuntimeError(f"Kokoro produced no audio for: {text}")
    return np.concatenate(chunks).astype("float32", copy=False)


DEEPINFRA_API = "https://api.deepinfra.com/v1"
HERMES_ENV_PATH = Path.home() / ".hermes" / ".env"


def deepinfra_key() -> str:
    """Read DEEPINFRA_API_KEY from the environment, falling back to the local hermes .env."""

    import os

    key = os.environ.get("DEEPINFRA_API_KEY", "").strip()
    if not key and HERMES_ENV_PATH.is_file():
        for line in HERMES_ENV_PATH.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip().removeprefix("export ").strip() == "DEEPINFRA_API_KEY":
                key = value.strip().strip("'\"")
    if not key:
        raise RuntimeError("DEEPINFRA_API_KEY is not set and was not found in ~/.hermes/.env")
    return key


def synthesize_deepinfra(text: str, engine: Mapping[str, Any]) -> Any:
    """Synthesize one spoken word with a DeepInfra TTS model and the profile's cloned voice."""

    import subprocess
    import urllib.request

    import numpy as np

    body = {"model": engine["model"], "input": text, "voice": engine["voice_id"], "response_format": "wav"}
    request = urllib.request.Request(
        f"{DEEPINFRA_API}/openai/audio/speech",
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {deepinfra_key()}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        encoded = response.read()
    if not encoded:
        raise RuntimeError(f"{engine['model']} returned no audio for: {text}")
    decoded = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "pipe:1"],
        input=encoded,
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(decoded, dtype="float32").copy()


def register_voice(reference: Path, name: str) -> str:
    """Upload a reference recording to DeepInfra's voice store and return its voice_id."""

    import subprocess

    # Pass the header on stdin so the key never appears in the process list.
    result = subprocess.run(
        ["curl", "-sf", "-X", "POST", f"{DEEPINFRA_API}/voices/add", "-H", "@-",
         "-F", f"files=@{reference}", "-F", f"name={name}"],
        input=f"Authorization: Bearer {deepinfra_key()}\n",
        capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)["voice_id"]


def match_loudness(audio: Any, letter_clips: Mapping[str, Any]) -> Any:
    """Scale a word clip to the median RMS of the approved letters so word and spelling sit level."""

    import numpy as np

    def rms(clip: Any) -> float:
        return float(np.sqrt(np.mean(np.square(clip)))) or 1e-9

    target = float(np.median([rms(trim_silence(clip)) for clip in letter_clips.values()]))
    return np.clip(audio * (target / rms(audio)), -1.0, 1.0).astype("float32")


def synthesize_letter_candidate(
    pipeline: Any,
    letter: str,
    voice: str,
    speed: float,
) -> Any:
    """Synthesize a contextual phrase and crop out its final letter token."""

    import numpy as np

    if letter not in LETTER_BANK_LETTERS:
        raise ValueError(f"Expected one uppercase A–Z letter, got {letter!r}")

    prompt = LETTER_CANDIDATE_PROMPT.format(letter=letter)
    matches: list[tuple[Any, Any]] = []
    for result in pipeline(prompt, voice=voice, speed=speed):
        if result.audio is None or result.tokens is None:
            continue
        for token in result.tokens:
            if token.text == f"{letter}.":
                matches.append((result, token))

    if len(matches) != 1:
        raise RuntimeError(
            f"Kokoro returned {len(matches)} timestamped {letter} tokens for: {prompt}"
        )

    result, token = matches[0]
    start_seconds = token.start_ts
    end_seconds = token.end_ts
    if (
        not isinstance(start_seconds, (int, float))
        or not isinstance(end_seconds, (int, float))
        or not math.isfinite(start_seconds)
        or not math.isfinite(end_seconds)
        or start_seconds < 0
        or end_seconds <= start_seconds
    ):
        raise RuntimeError(
            f"Kokoro returned invalid timestamps for letter {letter}: "
            f"{start_seconds!r}–{end_seconds!r}"
        )

    source = result.audio
    if hasattr(source, "detach"):
        source = source.detach()
    if hasattr(source, "cpu"):
        source = source.cpu()
    if hasattr(source, "numpy"):
        source = source.numpy()
    audio = np.asarray(source, dtype="float32")
    if audio.ndim != 1:
        raise RuntimeError(f"Kokoro returned non-mono audio for letter {letter}")

    start_sample = int(round(start_seconds * SAMPLE_RATE))
    end_sample = min(
        len(audio),
        int(round((end_seconds + LETTER_CANDIDATE_TRAILING_PAD_SECONDS) * SAMPLE_RATE)),
    )
    if start_sample >= end_sample:
        raise RuntimeError(
            f"Kokoro timestamps select no audio for letter {letter}: "
            f"{start_sample}–{end_sample} of {len(audio)} samples"
        )
    return audio[start_sample:end_sample].astype("float32", copy=False)


def review_voices(output_dir: Path) -> None:
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline

    vocabulary = validate_vocabulary()
    prompts = build_review_prompts(vocabulary)
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Loading Kokoro on CPU. The first run may download model and voice files.")
    pipeline = KPipeline(lang_code="a", device="cpu")
    silence = np.zeros(int(SAMPLE_RATE * 0.65), dtype="float32")
    manifest: dict[str, Any] = {
        "sample_rate": SAMPLE_RATE,
        "prompt_order": [{"name": name, "text": text} for name, text in prompts],
        "candidates": [],
    }

    for candidate_index, (label, voice) in enumerate(REVIEW_CANDIDATES, start=1):
        for speed in REVIEW_SPEEDS:
            speed_label = f"{speed:.1f}"
            variant_name = f"{candidate_index:02d}-{label}-speed-{speed_label}"
            variant_dir = output_dir / variant_name
            variant_dir.mkdir(parents=True, exist_ok=True)
            montage_parts = [silence]
            files = []

            for prompt_index, (prompt_name, text) in enumerate(prompts, start=1):
                print(f"Generating {variant_name}: {text}")
                audio = synthesize(pipeline, text, voice, speed)
                filename = f"{prompt_index:02d}-{prompt_name}.wav"
                sf.write(variant_dir / filename, audio, SAMPLE_RATE, subtype="PCM_16")
                files.append(filename)
                montage_parts.extend((audio, silence))

            review_filename = f"{variant_name}.wav"
            sf.write(
                output_dir / review_filename,
                np.concatenate(montage_parts),
                SAMPLE_RATE,
                subtype="PCM_16",
            )
            manifest["candidates"].append(
                {
                    "label": label,
                    "voice": voice,
                    "speed": speed,
                    "review_file": review_filename,
                    "individual_directory": variant_name,
                    "individual_files": files,
                }
            )

    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    prompt_lines = [
        "Minecraft Literacy voice review",
        "",
        "Each top-level WAV uses this prompt order:",
    ]
    prompt_lines.extend(f"{index}. {text}" for index, (_, text) in enumerate(prompts, 1))
    prompt_lines.extend(
        (
            "",
            "Candidate files:",
            *(entry["review_file"] for entry in manifest["candidates"]),
            "",
            "Individual prompt files are in the matching subdirectories.",
        )
    )
    (output_dir / "README.txt").write_text(
        "\n".join(prompt_lines) + "\n", encoding="utf-8"
    )
    print(f"Voice review written to {output_dir}")


def event_key(event: str) -> str:
    if ":" not in event:
        raise ValueError(f"Expected namespaced sound event: {event}")
    return event.split(":", 1)[1]


def build_sounds_json(vocabulary: dict[str, Any]) -> dict[str, Any]:
    entries: dict[str, Any] = {}
    for concept in sorted(vocabulary["concepts"], key=lambda item: item["id"]):
        concept_id = concept["id"]
        for clip_type in CLIP_TYPES:
            clip = concept["audio"][clip_type]
            entries[event_key(clip["event"])] = {
                "sounds": [
                    {
                        "name": f"literacy:{CLIP_FOLDERS[clip_type]}/{concept_id}",
                        "stream": False,
                    }
                ]
            }
    for letter in LETTER_BANK_LETTERS:
        entries[f"letter.{letter.lower()}"] = {
            "sounds": [{"name": f"literacy:{LETTER_FOLDER}/{letter.lower()}", "stream": False}]
        }
    return dict(sorted(entries.items()))


def expected_audio_files(vocabulary: dict[str, Any]) -> dict[str, Path]:
    """Return the exact packaged OGG paths required by canonical vocabulary."""

    expected: dict[str, Path] = {}
    for concept in vocabulary["concepts"]:
        concept_id = concept["id"]
        for clip_type in CLIP_TYPES:
            folder = CLIP_FOLDERS[clip_type]
            relative_path = f"{folder}/{concept_id}.ogg"
            expected[relative_path] = SOUND_ROOT / folder / f"{concept_id}.ogg"
    for letter in LETTER_BANK_LETTERS:
        name = f"{letter.lower()}.ogg"
        expected[f"{LETTER_FOLDER}/{name}"] = SOUND_ROOT / LETTER_FOLDER / name
    return expected


def package_letters(bank_dir: Path = APPROVED_LETTER_BANK_DIR) -> None:
    """Copy the approved A–Z clips into the runtime letters folder unchanged."""

    import shutil

    paths = validate_letter_bank(bank_dir)
    target = SOUND_ROOT / LETTER_FOLDER
    target.mkdir(parents=True, exist_ok=True)
    for letter, path in paths.items():
        shutil.copyfile(path, target / f"{letter.lower()}.ogg")


def build_timings(vocabulary: dict[str, Any], letter_clips: Mapping[str, Any], word_gap: float) -> dict[str, Any]:
    """When each spoken letter starts inside each combined clip, in milliseconds.

    The combined clip is word + gap + letters joined by fixed gaps, so the offsets
    follow from the packaged word length and the trimmed bank clip lengths.
    """

    import soundfile as sf

    letter_ms = {letter: len(trim_silence(clip)) * 1000 / SAMPLE_RATE for letter, clip in letter_clips.items()}
    timings: dict[str, Any] = {}
    for concept in sorted(vocabulary["concepts"], key=lambda item: item["id"]):
        word_path = SOUND_ROOT / CLIP_FOLDERS["word"] / f"{concept['id']}.ogg"
        cursor = sf.info(word_path).frames * 1000 / SAMPLE_RATE + word_gap * 1000
        starts = []
        for letter in normalize_spelling_letters(concept["spelling"], concept_id=concept["id"]):
            starts.append(round(cursor))
            cursor += letter_ms[letter] + LETTER_BANK_GAP_SECONDS * 1000
        timings[concept["id"]] = {"letters_ms": starts, "end_ms": round(cursor - LETTER_BANK_GAP_SECONDS * 1000)}
    return timings


def write_timings(vocabulary: dict[str, Any] | None = None) -> None:
    vocabulary = vocabulary or validate_vocabulary()
    word_gap = float(load_json(VOICE_PROFILE_PATH).get("word_to_spelling_gap_seconds", 0.5))
    timings = build_timings(vocabulary, load_letter_bank(APPROVED_LETTER_BANK_DIR), word_gap)
    TIMINGS_PATH.write_text(json.dumps(timings, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def write_sounds_json(vocabulary: dict[str, Any]) -> None:
    SOUNDS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    SOUNDS_JSON_PATH.write_text(
        json.dumps(build_sounds_json(vocabulary), indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {SOUNDS_JSON_PATH.relative_to(PROJECT_ROOT)}")


def convert_to_ogg(wav_path: Path, ogg_path: Path) -> None:
    import subprocess

    ogg_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(wav_path),
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        "-c:a",
        "libvorbis",
        "-q:a",
        "4",
        str(ogg_path),
    ]
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {wav_path}: {completed.stderr.strip()}")


def probe_ogg(ogg_path: Path) -> dict[str, Any]:
    import subprocess

    completed = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_name,channels,sample_rate",
            "-show_entries",
            "format=format_name,duration",
            "-of",
            "json",
            str(ogg_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {ogg_path}: {completed.stderr.strip()}")
    payload = json.loads(completed.stdout)
    streams = payload.get("streams") or []
    if not streams:
        raise ValueError(f"{ogg_path} has no audio stream")
    stream = streams[0]
    format_info = payload.get("format") or {}
    duration_value = format_info.get("duration")
    if duration_value is None:
        raise ValueError(f"{ogg_path} has no usable duration")
    try:
        duration = float(duration_value)
    except (TypeError, ValueError) as exception:
        raise ValueError(f"{ogg_path} has an invalid duration: {duration_value!r}") from exception
    channels = stream.get("channels")
    sample_rate = stream.get("sample_rate")
    for field_name, value in (("channels", channels), ("sample_rate", sample_rate)):
        if value is None:
            continue
        try:
            converted = int(value)
        except (TypeError, ValueError):
            continue
        if field_name == "channels":
            channels = converted
        else:
            sample_rate = converted
    return {
        "format_name": format_info.get("format_name"),
        "codec_name": stream.get("codec_name"),
        "channels": channels,
        "sample_rate": sample_rate,
        "duration": duration,
    }


def assert_ogg_format(
    ogg_path: Path,
    *,
    max_duration: float = MAX_CLIP_DURATION_SECONDS,
) -> None:
    probe = probe_ogg(ogg_path)
    errors = []
    format_names = str(probe.get("format_name") or "").split(",")
    if "ogg" not in format_names:
        errors.append(f"container {probe.get('format_name') or 'unknown'}")
    if probe.get("codec_name") != "vorbis":
        errors.append(f"codec {probe.get('codec_name') or 'unknown'}")
    if probe.get("channels") != 1:
        errors.append(f"{probe.get('channels') or 'unknown'} channels")
    if probe.get("sample_rate") != SAMPLE_RATE:
        errors.append(f"{probe.get('sample_rate') or 'unknown'} Hz")
    duration = probe.get("duration")
    if not isinstance(duration, (int, float)) or not math.isfinite(duration):
        errors.append("invalid duration")
    elif not (MIN_CLIP_DURATION_SECONDS <= duration <= max_duration):
        errors.append(f"{duration:.3f}s duration")
    if errors:
        raise ValueError(f"{ogg_path} is not a usable literacy clip: {', '.join(errors)}")


def validate_letter_bank(
    bank_dir: Path = APPROVED_LETTER_BANK_DIR,
) -> dict[str, Path]:
    """Validate and return the strict, parent-approved A–Z source bank.

    The bank deliberately has no manifest or other sidecar files in its
    directory: exactly ``A.ogg`` through ``Z.ogg`` are accepted. Keeping this
    contract strict prevents a stale or misspelled source clip from silently
    changing a spelling during a later content regeneration.
    """

    bank_dir = Path(bank_dir).resolve()
    if not bank_dir.is_dir():
        raise ValueError(
            "Approved letter bank directory is missing: "
            f"{bank_dir.relative_to(PROJECT_ROOT) if bank_dir.is_relative_to(PROJECT_ROOT) else bank_dir}"
        )

    expected_names = {f"{letter}.ogg" for letter in LETTER_BANK_LETTERS}
    try:
        actual_paths = {
            path.name: path
            for path in bank_dir.iterdir()
            if path.is_file()
        }
    except OSError as exception:
        raise ValueError(f"Could not read approved letter bank {bank_dir}: {exception}") from exception

    actual_names = set(actual_paths)
    missing = sorted(expected_names - actual_names)
    unexpected = sorted(actual_names - expected_names)
    errors: list[str] = []
    if missing:
        errors.append("missing clip(s): " + ", ".join(missing))
    if unexpected:
        errors.append("unexpected file(s): " + ", ".join(unexpected))

    paths: dict[str, Path] = {}
    for letter in LETTER_BANK_LETTERS:
        path = actual_paths.get(f"{letter}.ogg")
        if path is None:
            continue
        try:
            assert_ogg_format(path)
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exception:
            errors.append(f"{path.name}: {exception}")
        paths[letter] = path

    if errors:
        raise ValueError("Letter bank validation failed:\n" + "\n".join(errors))
    return paths


def load_letter_bank(
    bank_dir: Path = APPROVED_LETTER_BANK_DIR,
) -> dict[str, Any]:
    """Decode the validated bank into mono float32 arrays for assembly."""

    import soundfile as sf

    paths = validate_letter_bank(bank_dir)
    clips: dict[str, Any] = {}
    for letter in LETTER_BANK_LETTERS:
        path = paths[letter]
        audio, sample_rate = sf.read(path, dtype="float32", always_2d=False)
        if sample_rate != SAMPLE_RATE:
            raise ValueError(
                f"{path} decoded at {sample_rate} Hz; expected {SAMPLE_RATE} Hz"
            )
        if getattr(audio, "ndim", 1) != 1:
            raise ValueError(f"{path} must decode as mono audio")
        clips[letter] = audio
    return clips


def normalize_spelling_letters(letters: Sequence[str], *, concept_id: str | None = None) -> list[str]:
    """Normalize canonical spelling entries and reject non-bank symbols."""

    normalized: list[str] = []
    for index, value in enumerate(letters):
        if not isinstance(value, str) or len(value) != 1:
            location = f" for concept {concept_id}" if concept_id else ""
            raise ValueError(
                f"Spelling entry {index}{location} must be exactly one A–Z letter: {value!r}"
            )
        letter = value.upper()
        if letter not in LETTER_BANK_LETTERS:
            location = f" for concept {concept_id}" if concept_id else ""
            raise ValueError(
                f"Spelling entry {index}{location} is outside the approved A–Z letter bank: {value!r}"
            )
        normalized.append(letter)
    if not normalized:
        location = f" for concept {concept_id}" if concept_id else ""
        raise ValueError(f"Spelling must contain at least one letter{location}")
    return normalized


def assemble_spelling(
    letters: Sequence[str],
    letter_clips: Mapping[str, Any],
    *,
    gap_seconds: float = LETTER_BANK_GAP_SECONDS,
) -> Any:
    """Assemble spelling from fixed letter clips in canonical order.

    Each clip is trimmed independently, then copied into the output. This is
    intentionally mechanical: duplicate letters result in duplicate arrays,
    and no text-to-speech pass is involved. At 24 kHz the locked 250 ms gap is
    exactly 6,000 zero samples.
    """

    import numpy as np

    normalized = normalize_spelling_letters(letters)
    if not math.isfinite(gap_seconds) or gap_seconds < 0:
        raise ValueError(f"Letter gap must be a finite non-negative duration: {gap_seconds!r}")
    expected_gap_samples = int(round(SAMPLE_RATE * gap_seconds))
    if gap_seconds == LETTER_BANK_GAP_SECONDS and expected_gap_samples != LETTER_BANK_GAP_SAMPLES:
        raise AssertionError("The configured letter-bank gap is not sample aligned")

    parts: list[Any] = []
    for letter in normalized:
        if letter not in letter_clips:
            raise ValueError(f"Approved letter bank is missing clip for {letter}")
        audio = np.asarray(letter_clips[letter], dtype="float32")
        if audio.ndim != 1:
            raise ValueError(f"Approved letter clip {letter} must be mono")
        parts.append(trim_silence(audio))
    return join_with_gap(parts, gap_seconds)


def assemble_spelling_from_bank(
    letters: Sequence[str],
    bank_dir: Path = APPROVED_LETTER_BANK_DIR,
) -> Any:
    """Validate, decode, and assemble a spelling from the approved bank."""

    return assemble_spelling(letters, load_letter_bank(bank_dir))


def validate_audio() -> dict[str, Any]:
    """Validate canonical sound events and every packaged OGG without Kokoro."""

    vocabulary = validate_vocabulary()
    expected_sounds = build_sounds_json(vocabulary)
    expected_files = expected_audio_files(vocabulary)
    errors: list[str] = []

    actual_sounds: Any = None
    if not SOUNDS_JSON_PATH.is_file():
        errors.append(f"Missing sounds manifest: {SOUNDS_JSON_PATH.relative_to(PROJECT_ROOT)}")
    else:
        try:
            actual_sounds = load_json(SOUNDS_JSON_PATH)
        except (OSError, UnicodeError, json.JSONDecodeError) as exception:
            errors.append(f"Could not read sounds manifest {SOUNDS_JSON_PATH}: {exception}")

    if actual_sounds is not None:
        if not isinstance(actual_sounds, dict):
            errors.append("sounds.json must contain an object of sound events")
        else:
            expected_events = set(expected_sounds)
            actual_events = set(actual_sounds)
            missing_events = sorted(expected_events - actual_events)
            unexpected_events = sorted(actual_events - expected_events)
            if missing_events:
                errors.append("Missing sounds.json event(s): " + ", ".join(missing_events))
            if unexpected_events:
                errors.append(
                    "Unexpected sounds.json event(s): " + ", ".join(unexpected_events)
                )
            for event in sorted(expected_events & actual_events):
                if actual_sounds[event] != expected_sounds[event]:
                    errors.append(f"sounds.json event does not match canonical mapping: {event}")

    actual_files = {
        path.relative_to(SOUND_ROOT).as_posix()
        for path in SOUND_ROOT.rglob("*")
        if path.is_file()
    }

    expected_paths = set(expected_files)
    missing_files = sorted(expected_paths - actual_files)
    unexpected_files = sorted(actual_files - expected_paths)
    if missing_files:
        errors.append("Missing packaged OGG clip(s): " + ", ".join(missing_files))
    if unexpected_files:
        unexpected_oggs = [
            path for path in unexpected_files if Path(path).suffix == ".ogg"
        ]
        unexpected_other = [
            path for path in unexpected_files if Path(path).suffix != ".ogg"
        ]
        if unexpected_oggs:
            errors.append("Unexpected packaged OGG clip(s): " + ", ".join(unexpected_oggs))
        if unexpected_other:
            errors.append("Unexpected packaged audio file(s): " + ", ".join(unexpected_other))

    concepts_by_id = {concept["id"]: concept for concept in vocabulary["concepts"]}
    for relative_path, path in sorted(expected_files.items()):
        if not path.is_file():
            continue
        clip_type = next(
            (clip_type for clip_type, folder in CLIP_FOLDERS.items() if relative_path.startswith(f"{folder}/")),
            LETTER_FOLDER,
        )
        max_duration = (
            combined_limit(concepts_by_id[Path(relative_path).stem])
            if clip_type == "combined"
            else MAX_CLIP_DURATION_SECONDS
        )
        try:
            assert_ogg_format(path, max_duration=max_duration)
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exception:
            errors.append(str(exception))

    if not TIMINGS_PATH.is_file():
        errors.append(f"Missing letter timings: {TIMINGS_PATH.relative_to(PROJECT_ROOT)} (run write-timings)")
    else:
        timings = load_json(TIMINGS_PATH)
        for concept in vocabulary["concepts"]:
            entry = timings.get(concept["id"])
            if not entry or len(entry["letters_ms"]) != len(concept["spelling"]):
                errors.append(f"Letter timings missing or stale for {concept['id']} (run write-timings)")

    if errors:
        raise ValueError("Audio validation failed:\n" + "\n".join(errors))

    print(
        f"Audio is valid: {len(expected_files)} OGG clips and "
        f"{len(expected_sounds)} sounds.json events"
    )
    return vocabulary


def silence(seconds: float):
    import numpy as np

    return np.zeros(max(0, int(round(SAMPLE_RATE * seconds))), dtype="float32")


def trim_silence(audio, threshold: float = 0.02, pad_ms: int = 30):
    import numpy as np

    window = max(1, int(SAMPLE_RATE * 0.01))
    envelope = np.convolve(np.abs(audio), np.ones(window) / window, mode="same")
    active = np.flatnonzero(envelope > threshold)
    if active.size == 0:
        return audio.astype("float32", copy=False)
    pad = int(SAMPLE_RATE * pad_ms / 1000)
    start = max(0, int(active[0]) - pad)
    end = min(len(audio), int(active[-1]) + pad + 1)
    return audio[start:end].astype("float32", copy=False)


def join_with_gap(parts: list, gap_seconds: float):
    import numpy as np

    gap = silence(gap_seconds)
    pieces = []
    for index, part in enumerate(parts):
        if index:
            pieces.append(gap)
        pieces.append(part)
    return np.concatenate(pieces)


def write_clip(audio, clip_type: str, concept_id: str, max_duration: float | None = None) -> None:
    import soundfile as sf

    wav_path = WAV_SOURCE_DIR / clip_type / f"{concept_id}.wav"
    ogg_path = SOUND_ASSET_ROOT / "sounds" / CLIP_FOLDERS[clip_type] / f"{concept_id}.ogg"
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(wav_path, audio, SAMPLE_RATE, subtype="PCM_16")
    convert_to_ogg(wav_path, ogg_path)
    if max_duration is None:
        max_duration = (
            MAX_COMBINED_DURATION_SECONDS
            if clip_type == "combined"
            else MAX_CLIP_DURATION_SECONDS
        )
    assert_ogg_format(ogg_path, max_duration=max_duration)


def remove_stale_audio(vocabulary: dict[str, Any]) -> list[Path]:
    """Remove only non-canonical .ogg files directly in managed clip folders."""

    canonical_ids = {concept["id"] for concept in vocabulary["concepts"]}
    removed: list[Path] = []
    for folder in CLIP_FOLDERS.values():
        folder_path = SOUND_ROOT / folder
        if not folder_path.is_dir():
            continue
        for path in folder_path.glob("*.ogg"):
            if path.is_file() and path.stem not in canonical_ids:
                path.unlink()
                removed.append(path)
    return removed


def _ensure_letter_bank_output_is_not_runtime(path: Path) -> Path:
    """Keep source-bank generation inputs out of packaged resources."""

    resolved = Path(path).resolve()
    runtime_root = RUNTIME_RESOURCES_ROOT.resolve()
    if resolved == runtime_root or resolved.is_relative_to(runtime_root):
        raise ValueError(
            "Letter-bank output must be outside runtime resources: "
            f"{resolved.relative_to(PROJECT_ROOT) if resolved.is_relative_to(PROJECT_ROOT) else resolved}"
        )
    return resolved


def generate_letter_bank(
    output_dir: Path = DEFAULT_LETTER_BANK_CANDIDATE_DIR,
    letters: Sequence[str] | None = None,
) -> None:
    """Generate isolated letter-name candidates for adult listening review.

    This command writes only OGG candidates. Temporary WAV files are created
    under the system temporary directory and removed before the command exits.
    Reviewers should copy the complete, approved set into
    ``tools/letter_bank/approved`` (or use ``approve-letter-bank``).
    """

    import tempfile

    import soundfile as sf
    from kokoro import KPipeline

    output_dir = _ensure_letter_bank_output_is_not_runtime(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    profile = load_json(VOICE_PROFILE_PATH)
    voice = profile["voice"]
    speed = float(profile["speed"])
    language_code = profile["language_code"]
    device = profile["device"]
    selected_letters = LETTER_BANK_LETTERS if letters is None else tuple(dict.fromkeys(letters))
    invalid_letters = [letter for letter in selected_letters if letter not in LETTER_BANK_LETTERS]
    if invalid_letters:
        raise ValueError(
            "Letter-bank candidates must be uppercase A–Z: "
            + ", ".join(repr(letter) for letter in invalid_letters)
        )
    if not selected_letters:
        raise ValueError("At least one letter-bank candidate must be selected")

    print("Loading Kokoro on CPU. The first run may download model and voice files.")
    pipeline = KPipeline(lang_code=language_code, device=device)
    with tempfile.TemporaryDirectory(prefix="minecraft-literacy-letter-bank-") as temp_dir:
        temp_root = Path(temp_dir)
        for letter in selected_letters:
            prompt = LETTER_CANDIDATE_PROMPT.format(letter=letter)
            print(
                f"Generating letter {letter} at voice speed {speed:g} "
                f"from context: {prompt}"
            )
            audio = synthesize_letter_candidate(pipeline, letter, voice, speed)
            wav_path = temp_root / f"{letter}.wav"
            ogg_path = output_dir / f"{letter}.ogg"
            sf.write(wav_path, audio, SAMPLE_RATE, subtype="PCM_16")
            convert_to_ogg(wav_path, ogg_path)
            assert_ogg_format(ogg_path)

    print(f"Generated {len(selected_letters)} letter-bank candidate(s) in {output_dir}")
    print("Listen to every candidate, then approve the complete set before generation.")


def approve_letter_bank(
    source_dir: Path,
    destination_dir: Path = APPROVED_LETTER_BANK_DIR,
) -> None:
    """Copy a fully reviewed candidate bank into the approved source location."""

    import shutil

    source_paths = validate_letter_bank(source_dir)
    destination_dir = _ensure_letter_bank_output_is_not_runtime(destination_dir)
    destination_dir.mkdir(parents=True, exist_ok=True)
    for letter in LETTER_BANK_LETTERS:
        shutil.copy2(source_paths[letter], destination_dir / f"{letter}.ogg")
    validate_letter_bank(destination_dir)
    print(f"Approved letter bank written to {destination_dir}")


def generate_audio(concept_id: str | None, reuse_word_audio: bool = False) -> None:
    vocabulary = validate_vocabulary()
    write_sounds_json(vocabulary)
    profile = load_json(VOICE_PROFILE_PATH)
    word_gap = float(profile.get("word_to_spelling_gap_seconds", 0.5))
    wanted = None if concept_id is None else {item.strip() for item in concept_id.split(",")}
    selected = [
        concept
        for concept in vocabulary["concepts"]
        if wanted is None or concept["id"] in wanted
    ]
    if wanted is not None:
        missing = wanted - {concept["id"] for concept in selected}
        if missing:
            raise ValueError("Unknown concept id(s): " + ", ".join(sorted(missing)))

    # Validate and decode once before loading Kokoro. A spelling regeneration is
    # not allowed to proceed with an incomplete bank, and the same letter arrays
    # are reused for every selected concept.
    letter_clips = load_letter_bank(APPROVED_LETTER_BANK_DIR)

    pipeline = None
    engine = profile.get("word_engine", {"provider": "kokoro"})
    if reuse_word_audio:
        print("Reusing packaged word clips; no speech engine will be loaded.")
    elif engine["provider"] == "deepinfra":
        print(f"Generating word clips with {engine['model']} (cloned voice {engine['voice_id']}).")
    else:
        from kokoro import KPipeline

        print("Loading Kokoro on CPU. The first run may download model and voice files.")
        pipeline = KPipeline(lang_code=profile["language_code"], device=profile["device"])
    WAV_SOURCE_DIR.mkdir(parents=True, exist_ok=True)

    display_changed = False
    for concept in selected:
        current_id = concept["id"]
        if reuse_word_audio:
            import soundfile as sf

            word_path = SOUND_ROOT / CLIP_FOLDERS["word"] / f"{current_id}.ogg"
            assert_ogg_format(word_path)
            word_audio, sample_rate = sf.read(word_path, dtype="float32", always_2d=False)
            if sample_rate != SAMPLE_RATE or word_audio.ndim != 1:
                raise ValueError(
                    f"Cannot reuse {word_path}: expected mono {SAMPLE_RATE} Hz audio"
                )
            print(f"Reusing {current_id} word clip")
        elif engine["provider"] == "deepinfra":
            print(f"Generating {current_id} word: {concept['audio']['word']['text']}")
            word_audio = match_loudness(
                trim_silence(synthesize_deepinfra(concept["audio"]["word"]["text"], engine)),
                letter_clips,
            )
        else:
            voice = profile["voice"]
            speed = float(profile["speed"])
            print(f"Generating {current_id} word: {concept['audio']['word']['text']}")
            word_audio = trim_silence(
                synthesize(pipeline, concept["audio"]["word"]["text"], voice, speed)
            )
        letters = normalize_spelling_letters(concept["spelling"], concept_id=current_id)
        print(f"Assembling {current_id} spelling from approved A–Z letter bank")
        spelling_audio = assemble_spelling(letters, letter_clips)
        combined_audio = join_with_gap([word_audio, spelling_audio], word_gap)
        if not reuse_word_audio:
            write_clip(word_audio, "word", current_id)
        write_clip(spelling_audio, "spelling", current_id)
        display = display_seconds_for(len(combined_audio) / SAMPLE_RATE)
        if display != concept.get("display_seconds"):
            display_changed = True
            if display is None:
                concept.pop("display_seconds", None)
            else:
                concept["display_seconds"] = display
                print(f"{current_id} combined clip needs a {display}s card")
        write_clip(combined_audio, "combined", current_id, max_duration=combined_limit(concept))
        print(f"Generating {current_id} combined: {concept['audio']['combined']['text']}")

    package_letters()
    write_timings(vocabulary)
    if display_changed:
        VOCABULARY_PATH.write_text(json.dumps(vocabulary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Updated display_seconds in {VOCABULARY_PATH.relative_to(PROJECT_ROOT)}")
    removed = remove_stale_audio(vocabulary)
    if removed:
        print("Removed stale packaged OGG clips:")
        for path in sorted(removed):
            print(f"  {path.relative_to(PROJECT_ROOT)}")
    print(f"Generated audio for {len(selected)} concept(s)")


def print_stats() -> None:
    """Current counts, so documentation can point here instead of hard-coding numbers."""

    from collections import Counter

    vocabulary = validate_vocabulary()
    concepts = vocabulary["concepts"]
    by_trigger: Counter = Counter()
    mappings: Counter = Counter()
    for concept in concepts:
        for trigger in concept["triggers"]:
            by_trigger[trigger["type"]] += 1
            mappings[trigger["type"]] += len(trigger["registry_ids"])
    oggs = sorted(SOUND_ROOT.rglob("*.ogg"))
    longest = max(concepts, key=lambda concept: len(concept["spelling"]))
    print(f"concepts: {len(concepts)}")
    for kind in sorted(by_trigger):
        print(f"  {kind}: {by_trigger[kind]} concepts, {mappings[kind]} registry ids")
    print(f"registry mappings: {sum(mappings.values())}")
    print(f"packaged OGG clips: {len(oggs)}")
    print(f"long-card concepts: {', '.join(c['id'] for c in concepts if c.get('display_seconds')) or 'none'}")
    print(f"longest spelling: {longest['word']} ({len(longest['spelling'])} letters)")
    engine = load_json(VOICE_PROFILE_PATH).get("word_engine", {"provider": "kokoro"})
    print(f"word voice: {engine.get('model', 'kokoro ' + load_json(VOICE_PROFILE_PATH)['voice'])}")


def write_review_slate(output_dir: Path, concept_ids: str | None, batch: int = 25) -> None:
    """Concatenate packaged combined clips into numbered WAV batches with a matching word list."""

    import numpy as np
    import soundfile as sf

    concepts = validate_vocabulary()["concepts"]
    if concept_ids:
        wanted = {item.strip() for item in concept_ids.split(",")}
        concepts = [concept for concept in concepts if concept["id"] in wanted]
    output_dir.mkdir(parents=True, exist_ok=True)
    for old in output_dir.glob("slate-*"):
        old.unlink()
    for start in range(0, len(concepts), batch):
        group = concepts[start:start + batch]
        name = f"slate-{start // batch + 1:02d}"
        parts, lines = [], []
        for offset, concept in enumerate(group, start=start + 1):
            audio, _ = sf.read(SOUND_ROOT / CLIP_FOLDERS["combined"] / f"{concept['id']}.ogg", dtype="float32")
            parts += [audio, silence(1.5)]
            lines.append(f"{offset:3d}  {concept['word']}")
        sf.write(output_dir / f"{name}.wav", np.concatenate(parts), SAMPLE_RATE)
        (output_dir / f"{name}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(concepts)} clips in {math.ceil(len(concepts) / batch)} slates to {output_dir}")


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("validate", help="Validate the canonical vocabulary")
    subparsers.add_parser(
        "validate-audio",
        help="Validate packaged OGG clips and sounds.json against canonical vocabulary",
    )
    letter_bank_parser = subparsers.add_parser(
        "validate-letter-bank",
        help="Validate the complete parent-approved A–Z OGG source bank",
    )
    letter_bank_parser.add_argument(
        "--directory",
        type=Path,
        default=APPROVED_LETTER_BANK_DIR,
        help=f"Bank directory (default: {APPROVED_LETTER_BANK_DIR})",
    )

    generate_bank_parser = subparsers.add_parser(
        "generate-letter-bank",
        help="Generate isolated A–Z OGG candidates for parent listening review",
    )
    generate_bank_parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_LETTER_BANK_CANDIDATE_DIR,
        help=f"Candidate directory (default: {DEFAULT_LETTER_BANK_CANDIDATE_DIR})",
    )
    generate_bank_parser.add_argument(
        "--letter",
        dest="letters",
        action="append",
        choices=LETTER_BANK_LETTERS,
        help="Regenerate one letter in place; repeat for multiple letters",
    )

    approve_bank_parser = subparsers.add_parser(
        "approve-letter-bank",
        help="Copy a fully reviewed A–Z candidate bank into the approved directory",
    )
    approve_bank_parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Complete candidate bank to validate and approve",
    )
    approve_bank_parser.add_argument(
        "--destination",
        type=Path,
        default=APPROVED_LETTER_BANK_DIR,
        help=f"Approved directory (default: {APPROVED_LETTER_BANK_DIR})",
    )

    review_parser = subparsers.add_parser(
        "review-voices", help="Generate the Milestone 0 Kokoro voice-review slate"
    )
    review_parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_REVIEW_DIR,
        help=f"Output directory (default: {DEFAULT_REVIEW_DIR})",
    )
    audio_parser = subparsers.add_parser(
        "generate-audio",
        help="Generate packaged OGG clips and sounds.json from the approved voice profile",
    )
    audio_parser.add_argument(
        "--concept",
        help="Generate one concept id, or comma-separated ids; omit to generate every canonical concept",
    )
    audio_parser.add_argument(
        "--reuse-word-audio",
        action="store_true",
        help="Preserve packaged word clips and regenerate only spelling/combined audio",
    )
    subparsers.add_parser("stats", help="Print live vocabulary, mapping, and packaged-audio counts")
    subparsers.add_parser(
        "write-timings", help="Package the letter clips and rewrite timings.json from packaged audio (offline)"
    )
    slate_parser = subparsers.add_parser(
        "review-slate", help="Write combined clips into numbered WAV batches for parent listening"
    )
    slate_parser.add_argument("--concept", help="Comma-separated ids; omit for every concept")
    slate_parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "build" / "review")
    voice_parser = subparsers.add_parser(
        "register-voice",
        help="Upload the profile's reference recording to DeepInfra and print the new voice_id",
    )
    voice_parser.add_argument("--name", default="af_heart_literacy")
    return parser


def main() -> None:
    args = create_parser().parse_args()
    if args.command == "validate":
        vocabulary = validate_vocabulary()
        print(f"Vocabulary is valid: {len(vocabulary['concepts'])} concepts")
    elif args.command == "validate-audio":
        validate_audio()
    elif args.command == "validate-letter-bank":
        paths = validate_letter_bank(args.directory.resolve())
        print(f"Letter bank is valid: {len(paths)} clips")
    elif args.command == "generate-letter-bank":
        generate_letter_bank(args.output, args.letters)
    elif args.command == "approve-letter-bank":
        approve_letter_bank(args.source, args.destination)
    elif args.command == "review-voices":
        review_voices(args.output.resolve())
    elif args.command == "generate-audio":
        generate_audio(args.concept, args.reuse_word_audio)
    elif args.command == "write-timings":
        package_letters()
        write_timings()
        print(f"Wrote letters and {TIMINGS_PATH.relative_to(PROJECT_ROOT)}")
    elif args.command == "stats":
        print_stats()
    elif args.command == "review-slate":
        write_review_slate(args.output.resolve(), args.concept)
    elif args.command == "register-voice":
        engine = load_json(VOICE_PROFILE_PATH)["word_engine"]
        print(register_voice(PROJECT_ROOT / engine["reference"], args.name))


if __name__ == "__main__":
    main()
