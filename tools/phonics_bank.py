#!/usr/bin/env python3
"""Prototype onset-phoneme ("initial sound") bank extracted from word clips.

Kokoro speaks whole words well but isolated phonemes badly, so this tool cuts
the first sound out of the project's existing Kokoro word clips instead:

1. Onset phoneme: Kokoro's own G2P (misaki, via ``KPipeline(model=False)``) on
   the exact ``audio.word.text`` Kokoro spoke, cross-checked with espeak-ng.
2. Coarse location: torchaudio ``MMS_FA`` character-level CTC forced alignment
   (16 kHz) gives the onset grapheme's characters and the next character.
3. Fine boundary: 5 ms acoustic frames (RMS, zero-crossing rate, normalized
   autocorrelation periodicity on a 1 kHz low-passed copy) find the burst,
   voicing onset and vowel onset inside the aligned window.
4. Cut with fades, RMS-normalize to the word clips' median level, stretch
   continuous sounds to ~400 ms with ffmpeg ``rubberband`` (pitch preserved),
   score, and group into a bank of mono 24 kHz OGG Vorbis clips.

Everything is written under ``build/phonics-candidates/`` (gitignored); the
canonical vocabulary, packaged audio and letter bank are only read.

torchaudio is not a project dependency, and PyPI's torchaudio wheel is a CUDA
build, so use the CPU index without touching ``uv.lock``::

    uv run --frozen --with torchaudio --index https://download.pytorch.org/whl/cpu \
        python tools/phonics_bank.py build

The first run downloads the ~1.2 GB MMS_FA checkpoint into ~/.cache/torch.
Dev tooling only; nothing here runs in the game.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

PROJECT_ROOT = Path(__file__).resolve().parents[1]
VOCABULARY_PATH = PROJECT_ROOT / "content" / "vocabulary.json"
WORD_OGG_DIR = PROJECT_ROOT / "src" / "main" / "resources" / "assets" / "literacy" / "sounds" / "words"
WORD_WAV_DIR = PROJECT_ROOT / "tools" / "audio_source" / "word"
LETTER_BANK_DIR = PROJECT_ROOT / "tools" / "letter_bank" / "approved"
OUT_DIR = PROJECT_ROOT / "build" / "phonics-candidates"

SR = 24_000
HOP_S = 0.005
WIN_S = 0.020
STRETCH_TARGET_S = 0.40
STOP_MAX_S = 0.120
PEAK_LIMIT = 10 ** (-1.0 / 20)  # -1 dBFS
CUE_WORD_GAP_S = 0.40
CUE_LETTER_GAP_S = 0.25
MAX_ALTERNATES = 3

# --------------------------------------------------------------------------
# Phoneme inventory
# --------------------------------------------------------------------------

CONSONANT_KEYS = {
    "p": "p", "b": "b", "t": "t", "d": "d", "k": "k", "ɡ": "g", "g": "g",
    "f": "f", "v": "v", "θ": "th", "ð": "dh", "s": "s", "z": "z",
    "ʃ": "sh", "ʒ": "zh", "h": "h", "m": "m", "n": "n", "ŋ": "ng",
    "l": "l", "ɹ": "r", "r": "r", "w": "w", "j": "y",
    "ʧ": "ch", "tʃ": "ch", "ʤ": "j", "dʒ": "j",
}
# Misaki uses single capitals for diphthongs; espeak uses IPA digraphs.
VOWEL_KEYS = {
    "æ": "a_short", "ɛ": "e_short", "e": "e_short", "ɪ": "i_short",
    "ɑ": "o_short", "ɒ": "o_short", "ʌ": "u_short", "ʊ": "oo_short",
    "A": "a_long", "eɪ": "a_long", "i": "e_long", "I": "i_long", "aɪ": "i_long",
    "O": "o_long", "oʊ": "o_long", "əʊ": "o_long", "u": "oo_long",
    "ɔ": "aw", "W": "ow", "aʊ": "ow", "Y": "oy", "ɔɪ": "oy",
    "ə": "schwa", "ᵊ": "schwa", "ɐ": "schwa", "ɜ": "er", "ɚ": "er", "a": "o_short",
}
R_CONTROLLED = {"o_short": "ar", "aw": "or", "er": "er"}

CLASS_OF = {
    **{k: "continuous" for k in ("s", "sh", "f", "v", "z", "zh", "m", "n", "ng", "l", "r", "th", "dh", "h")},
    **{k: "stop" for k in ("p", "b", "t", "d", "k", "g")},
    "kw": "stop_cluster",
    "ch": "affricate", "j": "affricate",
    "w": "glide", "y": "glide",
}
VOICELESS = {"s", "sh", "f", "th", "h", "p", "t", "k", "ch", "kw"}

LABELS = {
    "s": "/s/ sss", "sh": "/ʃ/ shh", "f": "/f/ fff", "v": "/v/ vvv", "z": "/z/ zzz",
    "zh": "/ʒ/", "m": "/m/ mmm", "n": "/n/ nnn", "ng": "/ŋ/", "l": "/l/ lll",
    "r": "/r/ rrr", "th": "/θ/ thh", "dh": "/ð/", "h": "/h/", "p": "/p/", "b": "/b/",
    "t": "/t/", "d": "/d/", "k": "/k/", "g": "/g/", "kw": "/kw/", "ch": "/tʃ/ ch",
    "j": "/dʒ/ j", "w": "/w/", "y": "/j/ y", "a_short": "short a /æ/",
    "e_short": "short e /ɛ/", "i_short": "short i /ɪ/", "o_short": "short o /ɑ/",
    "u_short": "short u /ʌ/", "oo_short": "/ʊ/", "a_long": "long a /eɪ/",
    "e_long": "long e /i/", "i_long": "long i /aɪ/", "o_long": "long o /oʊ/",
    "oo_long": "/u/", "aw": "/ɔ/", "ow": "/aʊ/", "oy": "/ɔɪ/", "schwa": "schwa /ə/",
    "er": "/ɝ/", "ar": "r-controlled /ɑr/", "or": "r-controlled /ɔr/",
}

# Leading graphemes, longest first. Value: phoneme keys this grapheme regularly
# spells; anything else is flagged irregular.
CONSONANT_GRAPHEMES = [
    ("sch", {"sk"}), ("tch", {"ch"}),
    ("sh", {"sh"}), ("ch", {"ch"}), ("th", {"th", "dh"}), ("wh", {"w"}),
    ("ph", {"f"}), ("kn", {"n"}), ("wr", {"r"}), ("gn", {"n"}), ("qu", {"kw"}),
    ("gh", {"g"}), ("ps", {"s"}), ("rh", {"r"}),
    ("b", {"b"}), ("c", {"k"}), ("d", {"d"}), ("f", {"f"}), ("g", {"g"}),
    ("h", {"h"}), ("j", {"j"}), ("k", {"k"}), ("l", {"l"}), ("m", {"m"}),
    ("n", {"n"}), ("p", {"p"}), ("r", {"r"}), ("s", {"s"}), ("t", {"t"}),
    ("v", {"v"}), ("w", {"w"}), ("x", {"z"}), ("y", {"y"}), ("z", {"z"}),
]
SILENT_LETTER = {"kn", "wr", "gn", "ps", "rh", "gh"}
DIGRAPHS = {"sh", "ch", "th", "wh", "ph", "tch", "sch"}
VOWEL_TEAMS = ["eau", "oa", "ai", "ay", "ea", "ee", "ie", "oe", "oo", "ou", "ow",
               "au", "aw", "ei", "ey", "eu", "ew", "oi", "oy"]


def fail(message: str) -> None:
    raise SystemExit(f"phonics_bank: {message}")


# --------------------------------------------------------------------------
# Pronunciation
# --------------------------------------------------------------------------

_STRIP = re.compile(r"[ˈˌːˑ.,!?;:'\"-]")


def tokenize_ipa(word_ipa: str) -> list[str]:
    """Split one word's IPA/misaki string into phones (affricates/diphthongs merged)."""
    s = _STRIP.sub("", word_ipa)
    phones: list[str] = []
    i = 0
    multi = ("tʃ", "dʒ", "eɪ", "aɪ", "oʊ", "əʊ", "aʊ", "ɔɪ")
    while i < len(s):
        two = s[i:i + 2]
        if two in multi:
            phones.append(two)
            i += 2
        else:
            phones.append(s[i])
            i += 1
    return phones


def phone_key(phone: str) -> tuple[str, bool]:
    """Return (key, is_vowel) for one phone."""
    if phone in CONSONANT_KEYS:
        return CONSONANT_KEYS[phone], False
    if phone in VOWEL_KEYS:
        return VOWEL_KEYS[phone], True
    return "?", False


def espeak_ipa(text: str) -> str | None:
    if not shutil.which("espeak-ng"):
        return None
    done = subprocess.run(
        ["espeak-ng", "-q", "-v", "en-us", "--ipa", text],
        capture_output=True, text=True, check=False,
    )
    return done.stdout.strip() or None if done.returncode == 0 else None


class Pronouncer:
    """Kokoro's misaki G2P (exactly what the clips were synthesized from)."""

    def __init__(self) -> None:
        from kokoro import KPipeline

        profile = json.loads((PROJECT_ROOT / "tools" / "voice_profile.json").read_text())
        self.pipeline = KPipeline(lang_code=profile["language_code"], model=False)

    def __call__(self, text: str) -> str:
        phonemes, _ = self.pipeline.g2p(text)
        return phonemes


@dataclass
class Onset:
    key: str
    klass: str
    phone: str
    grapheme: str
    letters: list[str]
    next_phone: str | None
    next_is_vowel: bool
    first_syllable_stressed: bool
    misaki: str
    espeak: str | None
    espeak_key: str | None
    flags: list[str] = field(default_factory=list)


def analyse_onset(concept: dict[str, Any], pron: Pronouncer) -> Onset:
    text = concept["audio"]["word"]["text"]
    word = concept["word"].split()[0].lower()
    misaki_all = pron(text)
    misaki_first = misaki_all.split()[0] if misaki_all.split() else ""
    phones = tokenize_ipa(misaki_first)
    flags: list[str] = []
    if not phones or phone_key(phones[0])[0] == "?":
        fail(f"no usable G2P onset for {concept['id']}: {misaki_all!r}")

    esp = espeak_ipa(text)
    esp_key = None
    if esp:
        esp_phones = tokenize_ipa(esp.split()[0])
        if esp_phones:
            esp_key = phone_key(esp_phones[0])[0]

    first, is_vowel = phone_key(phones[0])
    nxt = phones[1] if len(phones) > 1 else None
    next_key, next_vowel = phone_key(nxt) if nxt else ("", False)
    stressed = misaki_first.lstrip().startswith("ˈ") or (
        "ˈ" in misaki_first and misaki_first.index("ˈ") <= len(phones[0]) + 1
        and "ˌ" not in misaki_first[: misaki_first.index("ˈ")]
        and len([p for p in tokenize_ipa(misaki_first[: misaki_first.index("ˈ")]) if phone_key(p)[1]]) == 0
    )

    letter_name_word = bool(re.fullmatch(r"(?:[A-Z] )+[A-Z]\.?", text.strip()))
    if letter_name_word:
        flags.append("letter_name_word")

    if is_vowel:
        key = first
        klass = "vowel"
        if nxt == "ɹ" and first in R_CONTROLLED:
            key = R_CONTROLLED[first]
            flags.append("r_controlled")
        elif nxt == "ɹ":
            flags.append("vowel_before_r")
        if first == "schwa":
            flags.append("ambiguous")
        if first in {"a_long", "e_long", "i_long", "o_long", "oo_long"}:
            flags.append("long_vowel")
        grapheme = next((t for t in VOWEL_TEAMS if word.startswith(t)), word[0])
        if key in {"ar", "or", "er"} and len(word) > len(grapheme) and word[len(grapheme)] == "r":
            grapheme += "r"
        flags.append("vowel")
    else:
        key = first
        if first == "k" and nxt == "w" and word.startswith("qu"):
            key = "kw"
        klass = CLASS_OF.get(key, "continuous")
        grapheme = word[0]
        expected: set[str] = set()
        for g, keys in CONSONANT_GRAPHEMES:
            if word.startswith(g) and (key in keys or len(g) == 1):
                grapheme, expected = g, keys
                break
        if letter_name_word:
            grapheme = word[0]
        elif key not in expected:
            flags.append("irregular")
            if grapheme == "c" and key == "s":
                flags.append("soft_c")
            if grapheme == "g" and key in {"j", "zh"}:
                flags.append("soft_g")
        if grapheme in SILENT_LETTER:
            flags.append("silent_letter")
        if grapheme in DIGRAPHS:
            flags.append("digraph")
        if nxt and not next_vowel and key != "kw":
            flags.append("cluster")
        if key == "kw" and len(phones) > 2 and not phone_key(phones[2])[1]:
            flags.append("cluster")

    if " " in concept["word"].strip():
        flags.append("multi_word")
    if esp_key is not None and esp_key != first:
        flags.append("g2p_disagreement")
        if "ambiguous" not in flags:
            flags.append("ambiguous")
    if not stressed:
        flags.append("unstressed_onset")

    return Onset(
        key=key, klass=klass, phone=phones[0], grapheme=grapheme,
        letters=[c.upper() for c in grapheme], next_phone=nxt,
        next_is_vowel=next_vowel, first_syllable_stressed=bool(stressed),
        misaki=misaki_all, espeak=esp, espeak_key=esp_key, flags=flags,
    )


# --------------------------------------------------------------------------
# Audio helpers
# --------------------------------------------------------------------------

def run(cmd: list[str]) -> None:
    done = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        fail(f"command failed: {' '.join(cmd)}\n{done.stderr.strip()}")


def read_mono(path: Path) -> np.ndarray:
    audio, sr = sf.read(path, dtype="float32", always_2d=False)
    if audio.ndim != 1 or sr != SR:
        fail(f"{path} must be mono {SR} Hz (got {sr} Hz, ndim={audio.ndim})")
    return audio


def pick_source(concept_id: str) -> tuple[Path, str]:
    """Prefer the lossless Kokoro WAV when it matches the packaged OGG."""
    ogg = WORD_OGG_DIR / f"{concept_id}.ogg"
    wav = WORD_WAV_DIR / f"{concept_id}.wav"
    if not ogg.exists():
        fail(f"missing packaged word clip {ogg}")
    if wav.exists():
        wi, oi = sf.info(wav), sf.info(ogg)
        if wi.samplerate == SR and wi.channels == 1 and abs(wi.duration - oi.duration) <= 0.015:
            return wav, "wav"
    return ogg, "ogg"


def write_ogg(audio: np.ndarray, path: Path, work: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    wav = work / (path.stem + ".wav")
    sf.write(wav, np.clip(audio, -1, 1), SR, subtype="PCM_16")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav),
         "-ac", "1", "-ar", str(SR), "-c:a", "libvorbis", "-q:a", "4", str(path)])
    wav.unlink()


def fade(audio: np.ndarray, fade_in_s: float, fade_out_s: float) -> np.ndarray:
    out = audio.astype("float32").copy()
    for n, sl, rev in ((int(fade_in_s * SR), slice(None), False), (int(fade_out_s * SR), slice(None), True)):
        n = min(n, len(out) // 2)
        if n <= 0:
            continue
        ramp = (0.5 - 0.5 * np.cos(np.linspace(0, math.pi, n))).astype("float32")
        if rev:
            out[-n:] *= ramp[::-1]
        else:
            out[:n] *= ramp
    return out


def stretch(audio: np.ndarray, target_s: float, work: Path, name: str) -> np.ndarray:
    """Pitch-preserving time stretch via ffmpeg's rubberband filter."""
    cur = len(audio) / SR
    tempo = max(0.12, min(1.0, cur / target_s))
    src = work / f"{name}.stretch-in.wav"
    dst = work / f"{name}.stretch-out.wav"
    sf.write(src, audio, SR, subtype="FLOAT")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
         "-af", f"rubberband=tempo={tempo:.4f}:pitch=1:transients=smooth:detector=soft:window=long:formant=preserved",
         "-ar", str(SR), "-ac", "1", str(dst)])
    out, _ = sf.read(dst, dtype="float32", always_2d=False)
    src.unlink()
    dst.unlink()
    return out


@dataclass
class Frames:
    t: np.ndarray        # frame centre (s)
    rms: np.ndarray
    zcr: np.ndarray
    per: np.ndarray      # normalized autocorrelation peak, 100–400 Hz lags (1 kHz low-passed)
    hf: np.ndarray       # energy above 2 kHz (burst / frication)
    mid: np.ndarray      # energy 1–4 kHz (vowel F2/F3 onset)
    start: np.ndarray    # frame start sample


def frame_features(x: np.ndarray) -> Frames:
    import torch
    import torchaudio.functional as AF

    hop, win = int(HOP_S * SR), int(WIN_S * SR)
    n = max(1, 1 + (len(x) - 1) // hop)
    # Centre frames on hop * i so frame i describes time i * HOP_S.
    half = win // 2
    padded = np.concatenate([np.zeros(half, dtype="float32"), x, np.zeros(win, dtype="float32")])
    idx = np.arange(win)[None, :] + hop * np.arange(n)[:, None]
    frames = padded[idx]
    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    signs = np.sign(frames)
    signs[signs == 0] = 1
    zcr = np.mean(np.abs(np.diff(signs, axis=1)) / 2, axis=1)

    window = np.hanning(win).astype("float32")
    spec = np.abs(np.fft.rfft(frames * window, axis=1)) ** 2
    freqs = np.fft.rfftfreq(win, 1 / SR)
    tot = spec.sum(axis=1) + 1e-12
    hf = np.sqrt(spec[:, freqs >= 2000].sum(axis=1) / tot) * rms
    mid = np.sqrt(spec[:, (freqs >= 1000) & (freqs < 4000)].sum(axis=1) / tot) * rms

    lp = AF.lowpass_biquad(torch.from_numpy(x.copy()), SR, 1000.0)
    lp = AF.lowpass_biquad(lp, SR, 1000.0).numpy()
    lpf = np.concatenate([np.zeros(half, dtype="float32"), lp, np.zeros(win, dtype="float32")])[idx]
    wf = (lpf - lpf.mean(axis=1, keepdims=True)) * window
    nfft = 1 << (2 * win - 1).bit_length()
    ac = np.fft.irfft(np.abs(np.fft.rfft(wf, nfft, axis=1)) ** 2, nfft, axis=1)[:, :win]
    wac = np.fft.irfft(np.abs(np.fft.rfft(window, nfft)) ** 2, nfft)[:win]
    ac = ac / (ac[:, :1] + 1e-12) / (wac / wac[0] + 1e-6)
    lo, hi = int(SR / 400), int(SR / 100)
    per = np.clip(ac[:, lo:hi].max(axis=1), 0, 1)
    per[rms < rms.max() * 10 ** (-45 / 20)] = 0
    t = hop * np.arange(n) / SR
    return Frames(t=t, rms=rms, zcr=zcr, per=per, hf=hf, mid=mid, start=hop * np.arange(n))


def db(v: float) -> float:
    return 20 * math.log10(max(v, 1e-9))


def speech_bounds(f: Frames) -> tuple[int, int]:
    peak = f.rms.max()
    floor = np.percentile(f.rms, 1)
    thr = min(max(floor * 4, peak * 10 ** (-50 / 20)), peak * 10 ** (-32 / 20))
    active = np.flatnonzero(f.rms > thr)
    if active.size == 0:
        return 0, len(f.rms) - 1
    return int(active[0]), int(active[-1])


def active_rms(x: np.ndarray) -> float:
    if len(x) == 0:
        return 0.0
    f = frame_features(x)
    a, b = speech_bounds(f)
    return float(np.sqrt(np.mean(f.rms[a:b + 1] ** 2)))


# --------------------------------------------------------------------------
# Alignment
# --------------------------------------------------------------------------

class Aligner:
    """torchaudio MMS_FA character-level CTC forced alignment."""

    def __init__(self) -> None:
        try:
            import torch
            import torchaudio
        except Exception as error:  # pragma: no cover - environment guard
            fail(
                "torchaudio is unavailable or incompatible ("
                f"{error}). Run:\n  uv run --frozen --with torchaudio --index "
                "https://download.pytorch.org/whl/cpu python tools/phonics_bank.py build"
            )
        self.torch = torch
        self.F = torchaudio.functional
        bundle = torchaudio.pipelines.MMS_FA
        self.sr = bundle.sample_rate
        self.model = bundle.get_model(with_star=False).eval()
        self.labels = bundle.get_labels(star=None)
        self.dictionary = {c: i for i, c in enumerate(self.labels)}

    def align(self, audio: np.ndarray, words: list[str]) -> list[list[dict[str, float]]]:
        torch = self.torch
        wav = torch.from_numpy(audio.copy())[None]
        wav16 = self.F.resample(wav, SR, self.sr)
        with torch.inference_mode():
            emission, _ = self.model(wav16)
        tokens = [self.dictionary[c] for w in words for c in w]
        aligned, scores = self.F.forced_align(emission, torch.tensor([tokens], dtype=torch.int32), blank=0)
        spans = self.F.merge_tokens(aligned[0], scores[0].exp())
        sec_per_frame = wav16.shape[1] / emission.shape[1] / self.sr
        out: list[list[dict[str, float]]] = []
        i = 0
        for w in words:
            word_spans = []
            for _ in w:
                s = spans[i]
                word_spans.append({"start": s.start * sec_per_frame, "end": s.end * sec_per_frame, "score": float(s.score)})
                i += 1
            out.append(word_spans)
        return out


def transcript_words(text: str) -> list[str]:
    words = [re.sub(r"[^a-z]", "", w) for w in text.lower().split()]
    return [w for w in words if w]


# --------------------------------------------------------------------------
# Segmentation
# --------------------------------------------------------------------------

def frame_at(f: Frames, seconds: float) -> int:
    return int(np.clip(round(seconds / HOP_S), 0, len(f.t) - 1))


FRICATION = {"s", "sh", "f", "th", "h", "z", "v", "zh", "dh"}


def refine_burst(audio: np.ndarray, around_s: float) -> float:
    """Sample-level burst time: first 1 ms envelope of the differenced signal
    reaching 30% of its maximum within ±12 ms of the frame estimate."""
    a = max(0, int((around_s - 0.012) * SR))
    b = min(len(audio), int((around_s + 0.012) * SR))
    if b - a < 48:
        return around_s
    d = np.abs(np.diff(audio[a:b], prepend=audio[a]))
    k = int(0.001 * SR)
    env = np.convolve(d, np.ones(k) / k, mode="same")
    hit = np.flatnonzero(env >= 0.3 * env.max())
    return (a + int(hit[0])) / SR if hit.size else around_s


def segment(audio: np.ndarray, onset: Onset, spans: list[list[dict[str, float]]]) -> dict[str, Any]:
    """Return onset [start, end) in seconds plus detection notes."""
    f = frame_features(audio)
    s0, s1 = speech_bounds(f)
    speech_start = max(0.0, f.t[s0] - HOP_S)
    speech_end = min(len(audio) / SR, f.t[s1] + HOP_S)
    peak = float(f.rms.max())
    notes: list[str] = []
    flags: list[str] = []

    first = spans[0]
    g = 1 if "letter_name_word" in onset.flags else len(onset.grapheme)
    g = min(g, len(first))
    al_start = first[0]["start"]
    if len(first) > g:
        al_next = first[g]["start"]
    elif len(spans) > 1:
        al_next = spans[1][0]["start"]
    else:
        al_next = first[-1]["end"]
    align_score = float(np.mean([s["score"] for s in first[:g]]))
    sane = speech_start - 0.03 <= al_start < al_next <= speech_end + 0.02 and al_next - al_start >= 0.01
    if not sane:
        flags.append("alignment_fallback")
        al_next = min(speech_end, speech_start + 0.15)
        notes.append("alignment outside speech; used acoustic window only")

    audible = f.rms > peak * 10 ** (-45 / 20)
    vowel_like = (f.per > 0.55) & (f.zcr < 0.15) & (f.rms > peak * 10 ** (-20 / 20))
    horizon = min(frame_at(f, al_next + 0.08), s1)

    def first_vowel(i0: int, i1: int, run_len: int = 3) -> int | None:
        for i in range(max(0, i0), min(i1, len(vowel_like) - run_len) + 1):
            if vowel_like[i:i + run_len].all():
                return i
        return None

    def murmur_check(until: int) -> None:
        voiced = (f.per[s0:until] > 0.5) & audible[s0:until]
        if voiced.sum() * HOP_S >= 0.025:
            flags.append("kokoro_murmur_removed")
            notes.append(f"dropped {voiced.sum() * HOP_S * 1000:.0f} ms voiced murmur before the onset")

    klass, key = onset.klass, onset.key
    vowel_onset_s = None

    if klass in ("stop", "stop_cluster"):
        lhf = 20 * np.log10(f.hf + 1e-9)
        slope = lhf - np.concatenate([np.full(2, lhf[0]), lhf[:-2]])  # 10 ms rise
        region_end = max(s0 + 2, min(frame_at(f, max(al_next, speech_start + 0.08)), s1))
        cand = np.arange(s0, region_end + 1)
        cand = cand[audible[cand]] if audible[cand].any() else cand
        burst_i = int(cand[np.argmax(slope[cand])])
        burst_t = refine_burst(audio, f.t[burst_i] - HOP_S)
        murmur_check(burst_i - 2)
        start_s = max(0.0, burst_t - 0.008)
        notes.append("burst = steepest >2 kHz energy rise, refined to 1 ms envelope")
        v = first_vowel(burst_i + 1, min(horizon + 10, len(f.t) - 1))
        if v is None:
            end_s = start_s + 0.06
            flags.append("no_vowel_onset_found")
            notes.append("no voicing onset found; fixed 60 ms")
        else:
            vowel_onset_s = f.t[v] - HOP_S
            notes.append("vowel onset = first 15 ms of periodicity>0.55 & ZCR<0.15 & energy>-20 dB")
            if klass == "stop_cluster":
                end_s = min(vowel_onset_s + 0.06, al_next + 0.03)
                notes.append("kw keeps ~60 ms of the /w/ glide; vowel colour expected")
            else:
                end_s = vowel_onset_s + (0.008 if key in {"b", "d", "g"} else -0.003)
        end_s = min(end_s, start_s + STOP_MAX_S)
        end_s = max(end_s, start_s + 0.02)
    elif key in FRICATION or klass == "affricate":
        cand = np.arange(s0, max(s0 + 1, horizon) + 1)
        if key == "h":
            crit = (f.per < 0.5) & audible
            hits = cand[crit[cand]]
            seed = int(hits[0]) if hits.size else s0
            notes.append("h = aperiodic run (periodicity<0.5) until voicing")
        else:
            zc = np.where(audible[cand], f.zcr[cand], 0)
            seed = int(cand[np.argmax(zc)])
            thr = max(0.12, 0.45 * float(f.zcr[seed]))
            crit = (f.zcr > thr) & audible
            notes.append(f"frication = contiguous ZCR>{thr:.2f} run around the ZCR peak")
        left = right = seed
        while left - 1 >= 0 and crit[left - 1]:
            left -= 1
        while right + 1 < len(crit) and crit[right + 1]:
            right += 1
        murmur_check(left - 1)
        start_s = max(0.0, f.t[left] - HOP_S / 2 - (0.010 if klass == "affricate" else 0.0))
        end_s = f.t[right] + HOP_S / 2
        vowel_onset_s = end_s
        if onset.next_phone in {"p", "t", "k"}:
            notes.append("s-cluster: frication ends at the stop closure")
        if end_s - start_s < 0.03:
            flags.append("weak_frication")
    elif klass == "vowel":
        start_s = speech_start
        end_idx = frame_at(f, al_next)
        seg_peak_i = s0 + int(np.argmax(f.rms[s0:max(s0 + 1, end_idx + 1)]))
        e = end_idx
        for i in range(seg_peak_i, min(end_idx + 6, s1)):
            if f.rms[i] < f.rms[seg_peak_i] * 10 ** (-6 / 20) or f.zcr[i] > 0.2:
                e = i
                break
        end_s = min(f.t[e], start_s + 0.30)
        notes.append("vowel end = aligned next letter, 6 dB energy drop, or ZCR rise")
    else:
        # Nasals, liquids and glides are periodic like vowels; the vowel shows
        # up as a sharp rise of 1–4 kHz (F2/F3) energy.
        start_s = speech_start
        lmid = 20 * np.log10(f.mid + 1e-9)
        slope = np.concatenate([lmid[4:] - lmid[:-4], np.zeros(4)])  # 20 ms rise
        a = frame_at(f, speech_start + 0.04)
        b = min(frame_at(f, al_next + 0.05), s1)
        if b > a + 1:
            i = a + int(np.argmax(slope[a:b]))
            rise = float(slope[i])
        else:
            i, rise = frame_at(f, al_next), 0.0
        if rise >= 6.0:
            vowel_onset_s = f.t[i] + 0.010
            notes.append(f"vowel onset = steepest 1–4 kHz rise ({rise:.1f} dB/20 ms)")
        else:
            vowel_onset_s = al_next
            flags.append("boundary_from_alignment")
            notes.append("weak spectral rise; boundary from MMS_FA next-letter start")
        end_s = vowel_onset_s - 0.010

    start_s = max(0.0, start_s)
    end_s = min(end_s, len(audio) / SR)
    if end_s - start_s < 0.015:
        flags.append("degenerate_span")
        end_s = start_s + 0.03
    return {
        "speech": [round(speech_start, 4), round(speech_end, 4)],
        "aligned_onset": [round(al_start, 4), round(al_next, 4)],
        "align_score": round(align_score, 3),
        "span": [round(start_s, 4), round(end_s, 4)],
        "vowel_onset": None if vowel_onset_s is None else round(vowel_onset_s, 4),
        "notes": notes,
        "flags": flags,
        "features": f,
        "peak_rms": peak,
    }


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------

def score_candidate(audio: np.ndarray, cut: np.ndarray, onset: Onset, seg: dict[str, Any]) -> dict[str, Any]:
    f: Frames = seg["features"]
    a, b = seg["span"]
    inside = np.flatnonzero((f.t - WIN_S / 2 >= a - 0.002) & (f.t + WIN_S / 2 <= b + 0.002))
    if inside.size == 0:
        inside = np.flatnonzero((f.t >= a) & (f.t <= b))
    if inside.size == 0:
        inside = np.array([frame_at(f, (a + b) / 2)])
    rms_f, per_f, zcr_f = f.rms[inside], f.per[inside], f.zcr[inside]
    word_peak = seg["peak_rms"]
    dur = b - a
    rms_db = db(float(np.sqrt(np.mean(cut ** 2)))) if len(cut) else -120
    ib = frame_at(f, b)
    after = f.rms[ib:ib + int(0.2 / HOP_S)]
    vowel_peak = float(after.max()) if after.size else word_peak
    tail = f.rms[max(0, frame_at(f, b - 0.02)):ib + 1]
    tail_rel_db = db(float(tail.mean()) if tail.size else 0) - db(vowel_peak)
    voiced_frac = float(np.mean((per_f > 0.55) & (rms_f > word_peak * 10 ** (-30 / 20))))
    vowelish_frac = float(np.mean((per_f > 0.55) & (zcr_f < 0.15) & (rms_f > word_peak * 10 ** (-20 / 20))))
    clipped = int(np.sum(np.abs(audio[int(a * SR):int(b * SR)]) >= 0.999))

    penalties: dict[str, float] = {}
    klass, key = onset.klass, onset.key
    if klass in ("stop", "stop_cluster"):
        lo_d, hi_d = 0.02, STOP_MAX_S
        allowance = 0.06 if klass == "stop_cluster" else (0.010 if key in {"b", "d", "g"} else 0.0)
        excess_ms = 0.0
        if seg["vowel_onset"] is not None:
            excess_ms = max(0.0, (b - seg["vowel_onset"] - allowance) * 1000)
        leakage = min(1.0, excess_ms / 20 + (vowelish_frac if klass == "stop" else 0) * 0.5)
        penalties["vowel_leakage"] = min(40, leakage * 40)
    elif klass == "vowel":
        lo_d, hi_d = 0.08, 0.30
        leakage = float(np.mean(zcr_f > 0.2))
        penalties["consonant_intrusion"] = leakage * 40
    elif key in VOICELESS or klass == "affricate":
        lo_d, hi_d = 0.05, 0.28
        leakage = vowelish_frac if key == "j" else voiced_frac
        penalties["vowel_leakage"] = min(45, leakage * 90)
    elif key in {"z", "v", "zh", "dh"}:
        lo_d, hi_d = 0.05, 0.25
        leakage = vowelish_frac
        penalties["vowel_leakage"] = min(40, leakage * 80)
    else:
        lo_d, hi_d = 0.05, 0.25
        # Nasals/liquids sit 5–15 dB below the vowel; a tail at vowel level leaked.
        leakage = max(0.0, min(1.0, (tail_rel_db + 10) / 10))
        penalties["vowel_leakage"] = leakage * 35
    if dur < lo_d:
        penalties["too_short"] = min(25, (lo_d - dur) * 600)
    if dur > hi_d:
        penalties["too_long"] = min(25, (dur - hi_d) * 300)
    if rms_db < -45:
        penalties["quiet_source"] = min(15, (-45 - rms_db))
    if clipped:
        penalties["clipping"] = min(20, clipped)
    if "cluster" in onset.flags and key not in {"s", "sh", "f"}:
        penalties["cluster_coarticulation"] = 8
    if not onset.first_syllable_stressed:
        penalties["unstressed_onset"] = 8
    if "multi_word" in onset.flags:
        penalties["multi_word"] = 2
    if "g2p_disagreement" in onset.flags:
        penalties["g2p_disagreement"] = 10
    if {"alignment_fallback", "degenerate_span"} & set(seg["flags"]):
        penalties["alignment"] = 25
    if "boundary_from_alignment" in seg["flags"]:
        penalties["weak_boundary"] = 6
    if "weak_frication" in seg["flags"]:
        penalties["weak_frication"] = 10
    if seg["align_score"] < 0.3:
        penalties["low_align_confidence"] = (0.3 - seg["align_score"]) * 30
    if "letter_name_word" in onset.flags:
        penalties["letter_name_word"] = 15
    score = max(0.0, 100 - sum(penalties.values()))
    return {
        "score": round(score, 1),
        "duration_ms": round(dur * 1000, 1),
        "rms_dbfs": round(rms_db, 1),
        "leakage": round(leakage, 3),
        "voiced_frame_fraction": round(voiced_frac, 3),
        "vowel_like_fraction": round(vowelish_frac, 3),
        "tail_vs_vowel_db": round(tail_rel_db, 1),
        "clipped_samples": clipped,
        "penalties": {k: round(v, 1) for k, v in penalties.items() if v > 0},
    }


def normalize(x: np.ndarray, target_rms: float) -> tuple[np.ndarray, float]:
    r = float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    if r <= 0 or peak <= 0:
        return x, 1.0
    gain = min(target_rms / r, PEAK_LIMIT / peak)
    return (x * gain).astype("float32"), gain


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------

def reset_dir(path: Path) -> None:
    resolved = path.resolve()
    if OUT_DIR.resolve() not in (resolved, *resolved.parents):
        fail(f"refusing to clear {path}")
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)


def rel(p: Path) -> str:
    return str(p.resolve().relative_to(PROJECT_ROOT))


def build(args: argparse.Namespace) -> None:
    vocab = json.loads(VOCABULARY_PATH.read_text())["concepts"]
    if args.concept:
        wanted = set(args.concept.split(","))
        vocab = [c for c in vocab if c["id"] in wanted]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    work = OUT_DIR / ".work"
    for sub in ("candidates", "bank", "demo", ".work"):
        reset_dir(OUT_DIR / sub)

    print(f"Loading Kokoro G2P and MMS_FA for {len(vocab)} concepts ...", flush=True)
    pron = Pronouncer()
    aligner = Aligner()

    # Loudness reference: median active RMS of the packaged word clips.
    ref_levels = [active_rms(read_mono(WORD_OGG_DIR / f"{c['id']}.ogg")) for c in vocab]
    target_rms = float(np.median(ref_levels))
    print(f"Target RMS {db(target_rms):.1f} dBFS (median of word clips)")

    records: list[dict[str, Any]] = []
    for concept in vocab:
        cid = concept["id"]
        onset = analyse_onset(concept, pron)
        src, src_kind = pick_source(cid)
        audio = read_mono(src)
        words = transcript_words(concept["audio"]["word"]["text"])
        spans = aligner.align(audio, words)
        seg = segment(audio, onset, spans)
        a, b = seg["span"]
        pre = 0.010 if onset.klass in ("stop", "stop_cluster") else 0.015
        ca = max(0, int((a - (0 if onset.klass in ("stop", "stop_cluster") else pre)) * SR))
        cb = min(len(audio), int(b * SR))
        raw = audio[ca:cb].copy()
        raw_scores = score_candidate(audio, raw, onset, seg)
        fade_in = 0.003 if onset.klass in ("stop", "stop_cluster", "affricate") else 0.008
        fade_out = 0.006 if onset.klass in ("stop", "stop_cluster") else 0.010
        raw = fade(raw, fade_in, fade_out)
        raw, gain = normalize(raw, target_rms)
        # 20 ms of leading/trailing silence so players do not clip the attack.
        pad = np.zeros(int(0.02 * SR), dtype="float32")
        raw_out = np.concatenate([pad, raw, pad])
        raw_path = OUT_DIR / "candidates" / f"{cid}.{onset.key}.raw.ogg"
        write_ogg(raw_out, raw_path, work)

        stretch_path = None
        if onset.klass in ("continuous", "vowel", "glide") or onset.key == "sh":
            body = audio[max(0, int(a * SR)):cb].copy()
            st = stretch(fade(body, 0.004, 0.004), STRETCH_TARGET_S, work, cid)
            st = fade(st, 0.010, 0.030)
            st, _ = normalize(st, target_rms)
            stretch_path = OUT_DIR / "candidates" / f"{cid}.{onset.key}.stretch.ogg"
            write_ogg(np.concatenate([pad, st, pad]), stretch_path, work)

        flags = sorted(set(onset.flags + seg["flags"]))
        records.append({
            "id": cid,
            "word": concept["word"],
            "spoken_text": concept["audio"]["word"]["text"],
            "onset_phoneme": onset.key,
            "onset_ipa": onset.phone,
            "label": LABELS.get(onset.key, onset.key),
            "class": onset.klass,
            "grapheme": onset.grapheme,
            "letters": onset.letters,
            "next_phone": onset.next_phone,
            "g2p_misaki": onset.misaki,
            "g2p_espeak": onset.espeak,
            "espeak_onset": onset.espeak_key,
            "source_clip": rel(src),
            "source_kind": src_kind,
            "speech": seg["speech"],
            "aligned_onset": seg["aligned_onset"],
            "align_score": seg["align_score"],
            "span": seg["span"],
            "vowel_onset": seg["vowel_onset"],
            "detection_notes": seg["notes"],
            "gain_db": round(db(gain), 1),
            **raw_scores,
            "flags": flags,
            "raw_clip": rel(raw_path),
            "stretched_clip": rel(stretch_path) if stretch_path else None,
            "bank_clip": None,
            "bank_rank": None,
        })
        print(f"  {cid:<16} {onset.key:<9} {onset.grapheme:<4} {raw_scores['score']:5.1f}  {','.join(flags)}", flush=True)

    bank = build_bank(records)
    demos = build_demo(records, bank, work)
    shutil.rmtree(work, ignore_errors=True)

    manifest = {
        "generator": "tools/phonics_bank.py",
        "aligner": "torchaudio.pipelines.MMS_FA (character CTC) + acoustic boundary refinement",
        "pronunciation": "Kokoro misaki G2P (KPipeline model=False) on audio.word.text; espeak-ng en-us cross-check",
        "sample_rate_hz": SR,
        "target_rms_dbfs": round(db(target_rms), 1),
        "stretch_target_ms": STRETCH_TARGET_S * 1000,
        "concepts": records,
        "bank": bank,
        "demo": demos,
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    write_review(manifest)
    covered = sum(1 for r in records if r["onset_phoneme"] in bank)
    print(f"Wrote {len(records)} candidates, {len(bank)} bank phonemes, "
          f"{covered}/{len(records)} concepts covered -> {rel(OUT_DIR)}")


BANK_EXCLUDE = {"letter_name_word", "alignment_fallback", "degenerate_span"}


def build_bank(records: list[dict[str, Any]]) -> dict[str, Any]:
    by_key: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        by_key.setdefault(r["onset_phoneme"], []).append(r)
    bank: dict[str, Any] = {}
    for key, group in sorted(by_key.items()):
        eligible = [r for r in group if not BANK_EXCLUDE & set(r["flags"])]
        # Prefer regular spellings for the canonical exemplar.
        ranked = sorted(eligible, key=lambda r: (
            "irregular" in r["flags"] or "g2p_disagreement" in r["flags"], -r["score"]))
        if not ranked:
            continue
        entries = []
        for rank, r in enumerate(ranked[: 1 + MAX_ALTERNATES]):
            primary_src = r["stretched_clip"] or r["raw_clip"]
            name = key if rank == 0 else f"alternates/{key}.alt{rank}"
            dest = OUT_DIR / "bank" / f"{name}.ogg"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(PROJECT_ROOT / primary_src, dest)
            raw_dest = None
            if r["stretched_clip"]:
                raw_dest = OUT_DIR / "bank" / f"{name}.raw.ogg"
                shutil.copyfile(PROJECT_ROOT / r["raw_clip"], raw_dest)
            r["bank_rank"] = rank
            if rank == 0:
                r["bank_clip"] = rel(dest)
            entries.append({"rank": rank, "concept": r["id"], "word": r["word"],
                            "score": r["score"], "clip": rel(dest),
                            "raw_clip": rel(raw_dest) if raw_dest else None})
        for r in group:
            if r["bank_clip"] is None:
                r["bank_clip"] = entries[0]["clip"]
        bank[key] = {
            "label": LABELS.get(key, key),
            "class": ranked[0]["class"],
            "graphemes": sorted({r["grapheme"] for r in group}),
            "concepts": [r["id"] for r in group],
            "exemplars": entries,
        }
    return bank


DEMO_PICKS = [
    ("continuous", ["sand", "snow", "seed", "moss", "fish"]),
    ("stop", ["cow", "cat", "pig", "bed"]),
    ("digraph", ["sheep", "shell", "chest", "chain"]),
    ("vowel", ["apple", "axe", "egg", "ink"]),
    ("soft_c", ["cyan"]),
    ("multi_word", ["lightning_rod", "polar_bear", "oak_tree"]),
]


def build_demo(records: list[dict[str, Any]], bank: dict[str, Any], work: Path) -> list[dict[str, Any]]:
    by_id = {r["id"]: r for r in records}
    demos = []
    for kind, options in DEMO_PICKS:
        r = next((by_id[o] for o in options if o in by_id and by_id[o]["onset_phoneme"] in bank), None)
        if r is None:
            continue
        bank_clip = PROJECT_ROOT / bank[r["onset_phoneme"]]["exemplars"][0]["clip"]
        parts: list[tuple[str, float | Path]] = [("file", WORD_OGG_DIR / f"{r['id']}.ogg"),
                                                 ("gap", CUE_WORD_GAP_S), ("file", bank_clip),
                                                 ("gap", CUE_LETTER_GAP_S)]
        for i, letter in enumerate(r["letters"]):
            if i:
                parts.append(("gap", CUE_LETTER_GAP_S))
            parts.append(("file", LETTER_BANK_DIR / f"{letter}.ogg"))
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
        labels = []
        for n, (kind_part, value) in enumerate(parts):
            if kind_part == "file":
                cmd += ["-i", str(value)]
            else:
                cmd += ["-f", "lavfi", "-t", f"{value:.3f}", "-i", f"anullsrc=r={SR}:cl=mono"]
            labels.append(f"[{n}:a]aresample={SR},aformat=channel_layouts=mono[a{n}]")
        graph = ";".join(labels) + ";" + "".join(f"[a{n}]" for n in range(len(parts))) + \
            f"concat=n={len(parts)}:v=0:a=1[out]"
        dest = OUT_DIR / "demo" / f"{r['id']}.ogg"
        cmd += ["-filter_complex", graph, "-map", "[out]", "-ac", "1", "-ar", str(SR),
                "-c:a", "libvorbis", "-q:a", "4", str(dest)]
        run(cmd)
        spoken = f"{r['word'].title()}. {LABELS.get(r['onset_phoneme'], r['onset_phoneme'])}. {'. '.join(r['letters'])}."
        demos.append({"kind": kind, "concept": r["id"], "clip": rel(dest), "cue": spoken})
    return demos


def write_review(m: dict[str, Any]) -> None:
    records = m["concepts"]
    bank = m["bank"]
    by_id = {r["id"]: r for r in records}
    lines = [
        "# Onset sound bank: parent review",
        "",
        "Generated by `tools/phonics_bank.py build`. These are prototype candidates cut from existing Kokoro "
        "word clips. None of them is packaged in the mod.",
        "",
        f"- Aligner: {m['aligner']}",
        f"- Pronunciation: {m['pronunciation']}",
        f"- Level: RMS normalized to {m['target_rms_dbfs']} dBFS (median of word clips), peak ≤ -1 dBFS; "
        f"continuous sounds and vowels stretched to ~{int(m['stretch_target_ms'])} ms with rubberband "
        "(the unstretched cut is `*.raw.ogg`).",
        "",
        "## Bank (listen to each `bank/<phoneme>.ogg`)",
        "",
        "| Phoneme | Clip | Class | Graphemes in vocabulary | Source word | Score | Flags | Alternates |",
        "|---|---|---|---|---|---:|---|---|",
    ]
    for key, entry in bank.items():
        top = entry["exemplars"][0]
        r = by_id[top["concept"]]
        flags = ", ".join(f for f in r["flags"] if f not in {"vowel"}) or "—"
        alts = ", ".join(f"{e['word']} ({e['score']:.0f})" for e in entry["exemplars"][1:]) or "—"
        lines.append(
            f"| {entry['label']} | `bank/{key}.ogg` | {entry['class']} | {', '.join(entry['graphemes'])} | "
            f"{r['word']} | {top['score']:.0f} | {flags} | {alts} |"
        )
    decisions = [r for r in records if {"ambiguous", "irregular", "letter_name_word", "g2p_disagreement",
                                        "r_controlled", "vowel_before_r", "silent_letter", "unstressed_onset"}
                 & set(r["flags"])]
    lines += [
        "",
        "## Onsets that need a parent decision",
        "",
        "These have an irregular spelling-to-sound match, an unstressed or schwa first vowel, an r-colored vowel, "
        "or disagreement between Kokoro's G2P and espeak-ng. Decide whether the cue should use the sound, the letter "
        "name only, or be left out.",
        "",
        "| Word | Grapheme | Onset (Kokoro G2P) | espeak-ng onset | Flags |",
        "|---|---|---|---|---|",
    ]
    for r in decisions:
        flags = ", ".join(f for f in r["flags"] if f not in {"vowel"})
        lines.append(f"| {r['word']} | {r['grapheme'].upper()} | {r['label']} (`{r['g2p_misaki']}`) | "
                     f"{r['espeak_onset'] or '—'} | {flags} |")
    covered = [r for r in records if r["onset_phoneme"] in bank]
    clean = [r for r in covered if not ({"ambiguous", "irregular", "letter_name_word"} & set(r["flags"]))]
    by_class: dict[str, int] = {}
    for r in records:
        by_class[r["class"]] = by_class.get(r["class"], 0) + 1
    low = sorted((r for r in records if r["bank_rank"] == 0 and r["score"] < 60), key=lambda r: r["score"])
    lines += [
        "",
        "## Coverage",
        "",
        f"- Concepts: {len(records)}; with a bank sound for their onset: {len(covered)} "
        f"({100 * len(covered) / max(1, len(records)):.0f}%); of those, regular and unambiguous: {len(clean)}.",
        f"- Bank phonemes: {len(bank)} (primary clips) plus up to {MAX_ALTERNATES} alternates each in `bank/alternates/`.",
        "- Onset classes: " + ", ".join(f"{k} {v}" for k, v in sorted(by_class.items())) + ".",
        "- Bank primaries scoring under 60 (listen to these first): "
        + (", ".join(f"{r['onset_phoneme']} from {r['word']} ({r['score']:.0f})" for r in low) or "none") + ".",
        "",
        "## Demo cues",
        "",
        "Each `demo/<word>.ogg` = word clip, 400 ms, bank onset sound, 250 ms, letter name(s) from "
        "`tools/letter_bank/approved`.",
        "",
    ]
    for d in m["demo"]:
        lines.append(f"- {d['kind']}: `{d['clip'].split('phonics-candidates/')[1]}`: {d['cue']}")
    lines += [
        "",
        "## How the scores work",
        "",
        "Scores start at 100 and lose points for vowel leakage, duration outside the class range, clipping, a "
        "quiet source, clusters (for example BR- or CL-), an unstressed first syllable, a weak acoustic boundary, "
        "low alignment confidence, or disagreement between the two pronunciation sources. For voiceless sounds, "
        "leakage is the share of frames with voicing (periodicity > 0.55). For stops, it is the milliseconds kept "
        "after the detected vowel onset. For nasals, liquids and glides, it is how close the last 20 ms is to "
        "the level of the following vowel. The scores only rank the clips. Your ears decide.",
        "",
    ]
    (OUT_DIR / "REVIEW.md").write_text("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="Extract candidates, bank, manifest, REVIEW.md and demo cues")
    b.add_argument("--concept", help="Comma-separated concept ids (debug subset)")
    args = parser.parse_args()
    if args.command == "build":
        build(args)


if __name__ == "__main__":
    main()
