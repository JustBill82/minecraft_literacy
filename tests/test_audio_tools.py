from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import call, patch

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_audio_tools():
    path = PROJECT_ROOT / "tools" / "literacy_content.py"
    spec = importlib.util.spec_from_file_location("literacy_audio_tools_test_target", path)
    if spec is None or spec.loader is None:
        raise AssertionError(f"Unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


audio_tools = load_audio_tools()


class DisplaySecondsTests(unittest.TestCase):
    def test_only_clips_longer_than_the_default_card_get_an_override(self) -> None:
        self.assertIsNone(audio_tools.display_seconds_for(7.9))
        self.assertIsNone(audio_tools.display_seconds_for(8.0))
        self.assertEqual(audio_tools.display_seconds_for(9.323), 10.0)
        self.assertEqual(audio_tools.display_seconds_for(9.5), 10.0)
        self.assertEqual(audio_tools.display_seconds_for(9.6), 10.5)
        with self.assertRaises(ValueError):
            audio_tools.display_seconds_for(29.8)

    def test_validation_limit_follows_the_concept_override(self) -> None:
        self.assertEqual(audio_tools.combined_limit({}), 8.0)
        self.assertEqual(audio_tools.combined_limit({"display_seconds": 10.0}), 10.0)


class ReviewPromptTests(unittest.TestCase):
    def test_prompts_come_only_from_canonical_noun_then_spelling_text(self) -> None:
        vocabulary = {
            "concepts": [
                {
                    "id": "cow",
                    "audio": {
                        "word": {"text": "Cow."},
                        "combined": {"text": "Cow. C, O, W."},
                    },
                }
            ]
        }

        self.assertEqual(
            audio_tools.build_review_prompts(vocabulary),
            [("cow-word", "Cow."), ("cow-combined", "Cow. C, O, W.")],
        )


class StaleAudioCleanupTests(unittest.TestCase):
    def test_cleanup_removes_only_direct_noncanonical_managed_oggs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            sound_root = Path(directory) / "sounds"
            canonical = sound_root / "words" / "cow.ogg"
            stale = sound_root / "words" / "old.ogg"
            nested = sound_root / "words" / "review" / "keep.ogg"
            unrelated = sound_root / "review" / "keep.ogg"
            for path in (canonical, stale, nested, unrelated):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()

            with patch.object(audio_tools, "SOUND_ROOT", sound_root):
                removed = audio_tools.remove_stale_audio({"concepts": [{"id": "cow"}]})

            self.assertEqual(removed, [stale])
            self.assertTrue(canonical.exists())
            self.assertTrue(nested.exists())
            self.assertTrue(unrelated.exists())


class LetterBankValidationTests(unittest.TestCase):
    def test_context_generation_crops_only_the_timestamped_letter(self) -> None:
        source = np.arange(audio_tools.SAMPLE_RATE * 2, dtype="float32")
        result = SimpleNamespace(
            audio=source,
            tokens=[
                SimpleNamespace(text="The", start_ts=0.1, end_ts=0.2),
                SimpleNamespace(text="C.", start_ts=0.5, end_ts=0.75),
            ],
        )
        calls: list[tuple[str, str, float]] = []

        def pipeline(prompt: str, *, voice: str, speed: float):
            calls.append((prompt, voice, speed))
            return [result]

        clip = audio_tools.synthesize_letter_candidate(pipeline, "C", "af_heart", 0.9)

        expected_start = int(0.5 * audio_tools.SAMPLE_RATE)
        expected_end = int(round(
            (0.75 + audio_tools.LETTER_CANDIDATE_TRAILING_PAD_SECONDS)
            * audio_tools.SAMPLE_RATE
        ))
        np.testing.assert_array_equal(clip, source[expected_start:expected_end])
        self.assertEqual(calls, [("The letter is: C.", "af_heart", 0.9)])

    def test_context_generation_rejects_missing_target_timestamp(self) -> None:
        result = SimpleNamespace(
            audio=np.zeros(audio_tools.SAMPLE_RATE, dtype="float32"),
            tokens=[SimpleNamespace(text="The", start_ts=0.1, end_ts=0.2)],
        )

        with self.assertRaisesRegex(RuntimeError, "0 timestamped C tokens"):
            audio_tools.synthesize_letter_candidate(
                lambda *args, **kwargs: [result],
                "C",
                "af_heart",
                0.9,
            )

    def _create_names(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        for letter in audio_tools.LETTER_BANK_LETTERS:
            (directory / f"{letter}.ogg").touch()

    def test_requires_exactly_one_uppercase_ogg_per_letter(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            bank_dir = Path(directory)
            self._create_names(bank_dir)

            with patch.object(audio_tools, "assert_ogg_format") as assert_format:
                paths = audio_tools.validate_letter_bank(bank_dir)

            self.assertEqual(tuple(paths), audio_tools.LETTER_BANK_LETTERS)
            self.assertEqual(assert_format.call_count, 26)

    def test_rejects_missing_extra_and_non_ogg_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            bank_dir = Path(directory)
            self._create_names(bank_dir)
            (bank_dir / "M.ogg").unlink()
            (bank_dir / "AA.ogg").touch()
            (bank_dir / "notes.txt").touch()

            with patch.object(audio_tools, "assert_ogg_format"):
                with self.assertRaisesRegex(ValueError, r"(?s)missing clip\(s\).*M\.ogg.*unexpected file\(s\).*AA\.ogg.*notes\.txt"):
                    audio_tools.validate_letter_bank(bank_dir)

    def test_rejects_invalid_audio_clip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            bank_dir = Path(directory)
            self._create_names(bank_dir)

            def reject_b(path: Path, **_: object) -> None:
                if path.name == "B.ogg":
                    raise ValueError("codec opus")

            with patch.object(audio_tools, "assert_ogg_format", side_effect=reject_b):
                with self.assertRaisesRegex(ValueError, r"B\.ogg: .*codec opus"):
                    audio_tools.validate_letter_bank(bank_dir)

    def test_runtime_resource_tree_cannot_be_used_for_bank_output(self) -> None:
        runtime_path = audio_tools.SOUND_ASSET_ROOT / "letter_bank"

        with self.assertRaisesRegex(ValueError, "outside runtime resources"):
            audio_tools._ensure_letter_bank_output_is_not_runtime(runtime_path)

        with self.assertRaisesRegex(ValueError, "outside runtime resources"):
            audio_tools._ensure_letter_bank_output_is_not_runtime(
                audio_tools.RUNTIME_RESOURCES_ROOT / "unrelated"
            )


class LetterBankAssemblyTests(unittest.TestCase):
    def test_rock_uses_canonical_order_and_exact_250_ms_gaps(self) -> None:
        clips = {
            letter: np.full(3, index + 1, dtype="float32")
            for index, letter in enumerate("ROCK")
        }

        with patch.object(audio_tools, "trim_silence", side_effect=lambda audio: audio):
            assembled = audio_tools.assemble_spelling(list("ROCK"), clips)

        expected_gap = np.zeros(audio_tools.LETTER_BANK_GAP_SAMPLES, dtype="float32")
        expected = np.concatenate(
            [clips["R"], expected_gap, clips["O"], expected_gap, clips["C"], expected_gap, clips["K"]]
        )
        np.testing.assert_array_equal(assembled, expected)
        self.assertEqual(
            len(assembled),
            4 * 3 + 3 * audio_tools.LETTER_BANK_GAP_SAMPLES,
        )

    def test_bamboo_keeps_both_o_clips_and_multiword_order(self) -> None:
        clips = {
            letter: np.array([ord(letter)], dtype="float32")
            for letter in audio_tools.LETTER_BANK_LETTERS
        }

        with patch.object(audio_tools, "trim_silence", side_effect=lambda audio: audio):
            assembled = audio_tools.assemble_spelling(list("BAMBOO"), clips)

        gap = audio_tools.LETTER_BANK_GAP_SAMPLES
        starts = [index * (1 + gap) for index in range(6)]
        self.assertEqual([assembled[start] for start in starts], [ord(letter) for letter in "BAMBOO"])
        self.assertEqual(len(assembled), 6 + 5 * gap)

    def test_missing_requested_letter_fails_before_assembly(self) -> None:
        with self.assertRaisesRegex(ValueError, "missing clip for Z"):
            audio_tools.assemble_spelling(["Z"], {})

    def test_non_letter_spelling_fails_with_clear_error(self) -> None:
        clips = {"A": np.ones(3, dtype="float32")}

        with self.assertRaisesRegex(ValueError, "outside the approved A–Z letter bank"):
            audio_tools.assemble_spelling(["!"], clips)

    def test_runtime_expected_assets_never_include_source_bank(self) -> None:
        expected = audio_tools.expected_audio_files({"concepts": [{"id": "rock"}]})

        self.assertNotIn("A.ogg", expected)
        self.assertTrue(
            audio_tools.APPROVED_LETTER_BANK_DIR != audio_tools.SOUND_ROOT
            and not audio_tools.APPROVED_LETTER_BANK_DIR.is_relative_to(audio_tools.SOUND_ROOT)
        )


class GenerateAudioReuseTests(unittest.TestCase):
    def test_bank_rebuild_preserves_word_clip_and_skips_word_synthesis(self) -> None:
        vocabulary = {
            "concepts": [
                {
                    "id": "rock",
                    "spelling": list("ROCK"),
                    "audio": {
                        "word": {"text": "Rock."},
                        "combined": {"text": "Rock. R, O, C, K."},
                    },
                }
            ]
        }
        word_audio = np.ones(3, dtype="float32")
        spelling_audio = np.ones(4, dtype="float32")
        combined_audio = np.ones(8, dtype="float32")

        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(audio_tools, "validate_vocabulary", return_value=vocabulary),
                patch.object(audio_tools, "write_sounds_json"),
                patch.object(
                    audio_tools,
                    "load_json",
                    return_value={"word_to_spelling_gap_seconds": 0.5},
                ),
                patch.object(audio_tools, "load_letter_bank", return_value={}),
                patch.object(audio_tools, "assert_ogg_format"),
                patch("soundfile.read", return_value=(word_audio, audio_tools.SAMPLE_RATE)),
                patch.object(audio_tools, "assemble_spelling", return_value=spelling_audio),
                patch.object(audio_tools, "join_with_gap", return_value=combined_audio),
                patch.object(audio_tools, "write_clip") as write_clip,
                patch.object(audio_tools, "remove_stale_audio", return_value=[]),
                patch.object(audio_tools, "WAV_SOURCE_DIR", Path(directory)),
                patch.object(audio_tools, "VOCABULARY_PATH", Path(directory) / "vocabulary.json"),
                patch.object(audio_tools, "package_letters") as package_letters,
                patch.object(audio_tools, "write_timings") as write_timings,
            ):
                audio_tools.generate_audio(None, reuse_word_audio=True)
                # A short clip needs no card override, so the vocabulary is left untouched.
                self.assertFalse((Path(directory) / "vocabulary.json").exists())
                package_letters.assert_called_once()
                write_timings.assert_called_once_with(vocabulary)

        self.assertEqual(
            write_clip.call_args_list,
            [
                call(spelling_audio, "spelling", "rock"),
                call(combined_audio, "combined", "rock", max_duration=8.0),
            ],
        )


if __name__ == "__main__":
    unittest.main()
