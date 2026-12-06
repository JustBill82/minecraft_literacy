from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STAGING_ROOT = PROJECT_ROOT / "content_staging"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise AssertionError(f"Unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


pack_compiler = load_module(
    "staging_pack_compiler_test_target",
    STAGING_ROOT / "pack_compiler.py",
)
promote = load_module(
    "staging_promote_test_target",
    STAGING_ROOT / "promote.py",
)
staging_content = load_module(
    "staging_content_test_target",
    STAGING_ROOT / "staging_content.py",
)


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def sound_parts(word: str) -> list[tuple[str, str, str]]:
    return [(letter, f"/{letter.lower()}/", f"{letter} sound") for letter in word]


def extra_spec(
    pack_id: str,
    concept_id: str,
    word: str,
    registry_id: str,
    registry: str = "entity_types",
) -> dict:
    return {
        "pack_id": pack_id,
        "id": concept_id,
        "word": word,
        "focus": ["test_focus"],
        "parts": sound_parts(word),
        "ids": [registry_id],
        "registry": registry,
    }


class PackCompilerTests(unittest.TestCase):
    def test_live_triggers_are_available_in_compiler_and_pack_schema(self) -> None:
        for trigger_type in (
            "attack_entity",
            "place_block",
            "spawn_entity",
            "use_entity",
            "held_item",
        ):
            self.assertEqual(pack_compiler.ADAPTER_STATUS[trigger_type], "available")

        try:
            from jsonschema import Draft202012Validator
        except ImportError as error:  # pragma: no cover - project dependency
            self.skipTest(f"jsonschema is unavailable: {error}")

        schema = json.loads(
            (STAGING_ROOT / "pack.schema.json").read_text(encoding="utf-8")
        )
        validator = Draft202012Validator(schema["$defs"]["trigger"])
        for trigger_type, registry_id in (
            ("attack_entity", "minecraft:zombie"),
            ("place_block", "minecraft:stone"),
            ("spawn_entity", "minecraft:zombie"),
            ("use_entity", "minecraft:zombie"),
            ("held_item", "minecraft:iron_sword"),
        ):
            with self.subTest(trigger_type=trigger_type):
                valid = {
                    "type": trigger_type,
                    "registry_ids": [registry_id],
                    "adapter_status": "available",
                }
                self.assertEqual(list(validator.iter_errors(valid)), [])
                invalid = {**valid, "adapter_status": "future"}
                self.assertTrue(list(validator.iter_errors(invalid)))

    def test_compiled_entity_trigger_is_available(self) -> None:
        spec = extra_spec("01_test", "zombie", "ZOMBIE", "minecraft:zombie")
        concept = pack_compiler.compile_concept(
            spec,
            {"blocks": [], "items": [], "entity_types": ["minecraft:zombie"]},
            set(),
            set(),
        )
        self.assertEqual(concept["triggers"][0]["type"], "attack_entity")
        self.assertEqual(concept["triggers"][0]["adapter_status"], "available")

    def test_compiled_item_trigger_is_available(self) -> None:
        spec = extra_spec(
            "01_test",
            "sword",
            "SWORD",
            "minecraft:iron_sword",
            registry="items",
        )
        concept = pack_compiler.compile_concept(
            spec,
            {
                "blocks": [],
                "items": ["minecraft:iron_sword"],
                "entity_types": [],
            },
            set(),
            set(),
        )
        self.assertEqual(concept["triggers"][0]["type"], "held_item")
        self.assertEqual(concept["triggers"][0]["adapter_status"], "available")

    def test_coverage_counts_registry_ids_for_their_trigger_only(self) -> None:
        registries = {
            "blocks": ["minecraft:shared"],
            "items": ["minecraft:shared"],
            "entity_types": ["minecraft:shared"],
        }
        usage = {("attack_block", "minecraft:shared")}
        packs = {"01_test": {"concepts": []}}
        output = io.StringIO()
        with (
            patch.object(pack_compiler, "ensure_registry_dump", return_value=registries),
            patch.object(pack_compiler, "existing_usage", return_value=(set(), usage, packs)),
            contextlib.redirect_stdout(output),
        ):
            pack_compiler.print_coverage()

        report = output.getvalue()
        self.assertIn("Unused blocks: 0 / 1", report)
        self.assertIn("Unused items: 1 / 1", report)
        self.assertIn("Unused entity_types: 1 / 1", report)

    def test_compile_extras_does_not_recompile_promoted_specs(self) -> None:
        promoted_spec = extra_spec(
            "01_test", "promoted_extra", "CAT", "minecraft:cat"
        )
        new_spec = extra_spec("01_test", "new_extra", "DOG", "minecraft:dog")
        initial_pack = {
            "pack_id": "01_test",
            "concepts": [
                {
                    "id": "promoted_extra",
                    "review_links": [],
                    "triggers": [
                        {
                            "type": "attack_entity",
                            "registry_ids": ["minecraft:cat"],
                        }
                    ],
                },
                {
                    "id": "keep",
                    "review_links": [],
                    "triggers": [
                        {
                            "type": "attack_block",
                            "registry_ids": ["minecraft:stone"],
                        }
                    ],
                },
            ],
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packs_dir = root / "packs"
            pack_path = packs_dir / "01_test.json"
            canonical_path = root / "vocabulary.json"
            write_json(pack_path, initial_pack)
            write_json(canonical_path, {"concepts": []})

            with (
                patch.object(pack_compiler, "PACKS_DIR", packs_dir),
                patch.object(pack_compiler, "CANONICAL_PATH", canonical_path),
                patch.object(
                    pack_compiler,
                    "ensure_registry_dump",
                    return_value={
                        "blocks": ["minecraft:stone"],
                        "items": [],
                        "entity_types": ["minecraft:cat", "minecraft:dog"],
                    },
                ),
                patch.object(
                    pack_compiler,
                    "load_extra_module",
                    return_value=([promoted_spec, new_spec], set(), {"promoted_extra"}),
                ),
            ):
                pack_compiler.compile_extras()
                first = json.loads(pack_path.read_text(encoding="utf-8"))
                pack_compiler.compile_extras()
                second = json.loads(pack_path.read_text(encoding="utf-8"))

        self.assertEqual(
            [concept["id"] for concept in first["concepts"]],
            ["keep", "new_extra"],
        )
        self.assertEqual(
            first["concepts"][0]["triggers"][0]["adapter_status"],
            "available",
        )
        self.assertEqual(second, first)


class PromotionTests(unittest.TestCase):
    def test_named_waves_exclude_protected_ids(self) -> None:
        for wave in (
            promote.FIRST_WAVE,
            promote.ORE_WAVE,
            promote.ENTITY_WAVE,
            promote.TOOLS_WAVE,
            promote.HELD_WAVE,
        ):
            self.assertEqual(set(wave) & promote.SKIP_REMAINING, set())

        self.assertEqual(
            promote.TOOLS_WAVE,
            ["sword", "pickaxe", "axe", "shovel", "hoe"],
        )
        self.assertEqual(len(promote.HELD_WAVE), 54)
        self.assertEqual(len(set(promote.HELD_WAVE)), 54)
        self.assertEqual(set(promote.HELD_WAVE) & set(promote.TOOLS_WAVE), set())

    def test_runtime_shape_accepts_held_item(self) -> None:
        staged = {
            "id": "sword",
            "word": "SWORD",
            "spelling": list("SWORD"),
            "triggers": [
                {
                    "type": "held_item",
                    "registry_ids": ["minecraft:iron_sword"],
                    "adapter_status": "available",
                }
            ],
            "audio": {
                "word": {"text": "Sword.", "event": "literacy:word.sword"},
                "spelling": {
                    "text": "S, W, O, R, D.",
                    "event": "literacy:spelling.sword",
                },
                "combined": {
                    "text": "Sword. S, W, O, R, D.",
                    "event": "literacy:combined.sword",
                },
                "phonics": {
                    "text": "Blend sword.",
                    "event": "literacy:phonics.sword",
                },
            },
        }

        shaped = promote.runtime_shape(staged, {"held_item"}, set())

        self.assertIsNotNone(shaped)
        self.assertEqual(
            shaped["triggers"],
            [{"type": "held_item", "registry_ids": ["minecraft:iron_sword"]}],
        )

    def test_skip_remaining_is_rejected_before_any_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packs_dir = root / "packs"
            canonical_path = root / "vocabulary.json"
            promoted_path = root / "promoted.json"
            pack_path = packs_dir / "01_test.json"
            write_json(pack_path, {"pack_id": "01_test", "concepts": []})
            write_json(canonical_path, {"concepts": []})
            write_json(promoted_path, {"ids": []})
            before = {
                path: path.read_bytes()
                for path in (pack_path, canonical_path, promoted_path)
            }

            with (
                patch.object(promote, "STAGING_ROOT", root),
                patch.object(promote, "CANONICAL_PATH", canonical_path),
                patch.object(promote, "PROMOTED_PATH", promoted_path),
            ):
                with self.assertRaisesRegex(
                    ValueError,
                    r"SKIP_REMAINING.*cube.*lava.*light.*ore.*water",
                ):
                    promote.promote(
                        ["new_concept", "cube", "water", "lava", "ore", "light"]
                    )

            self.assertEqual(
                {path: path.read_bytes() for path in before},
                before,
            )
        self.assertEqual(
            promote.SKIP_REMAINING,
            {"ore", "light", "cube", "water", "lava"},
        )


class ComposeTests(unittest.TestCase):
    def test_compose_includes_available_attack_entity(self) -> None:
        concept = {
            "id": "zombie",
            "word": "ZOMBIE",
            "spelling": list("ZOMBIE"),
            "focus": ["test_focus"],
            "sound_parts": [
                {
                    "print": letter,
                    "phoneme": f"/{letter.lower()}/",
                    "kokoro_text": f"{letter} sound",
                    "review_required": True,
                }
                for letter in "ZOMBIE"
            ],
            "rhyme_family": None,
            "contrast_words": [],
            "review_links": [],
            "triggers": [
                {
                    "type": "attack_entity",
                    "registry_ids": ["minecraft:zombie"],
                    "adapter_status": "available",
                }
            ],
            "audio": {
                "word": {"text": "Zombie.", "event": "literacy:word.zombie"},
                "spelling": {
                    "text": "Z, O, M, B, I, E.",
                    "event": "literacy:spelling.zombie",
                },
                "combined": {
                    "text": "Zombie. Z, O, M, B, I, E.",
                    "event": "literacy:combined.zombie",
                },
                "phonics": {
                    "text": "Blend zombie.",
                    "event": "literacy:phonics.zombie",
                    "review_required": True,
                },
            },
        }
        entry = staging_content.StagedConcept("01_test", 1, 0, concept)
        args = type(
            "ComposeArgs",
            (),
            {
                "pack": [],
                "concept": [],
                "staged_only": True,
                "output": None,
            },
        )()

        with tempfile.TemporaryDirectory() as directory:
            args.output = Path(directory) / "composed.json"
            staging_content.compose(args, [{"pack_id": "01_test"}], [entry])
            composed = json.loads(args.output.read_text(encoding="utf-8"))

        self.assertEqual(
            composed["concepts"][0]["triggers"],
            [{"type": "attack_entity", "registry_ids": ["minecraft:zombie"]}],
        )

    def test_compose_includes_available_held_item(self) -> None:
        concept = {
            "id": "sword",
            "word": "SWORD",
            "spelling": list("SWORD"),
            "focus": ["test_focus"],
            "sound_parts": [
                {
                    "print": letter,
                    "phoneme": f"/{letter.lower()}/",
                    "kokoro_text": f"{letter} sound",
                    "review_required": True,
                }
                for letter in "SWORD"
            ],
            "rhyme_family": None,
            "contrast_words": [],
            "review_links": [],
            "triggers": [
                {
                    "type": "held_item",
                    "registry_ids": ["minecraft:iron_sword"],
                    "adapter_status": "available",
                }
            ],
            "audio": {
                "word": {"text": "Sword.", "event": "literacy:word.sword"},
                "spelling": {
                    "text": "S, W, O, R, D.",
                    "event": "literacy:spelling.sword",
                },
                "combined": {
                    "text": "Sword. S, W, O, R, D.",
                    "event": "literacy:combined.sword",
                },
                "phonics": {
                    "text": "Blend sword.",
                    "event": "literacy:phonics.sword",
                    "review_required": True,
                },
            },
        }
        entry = staging_content.StagedConcept("01_test", 1, 0, concept)
        args = type(
            "ComposeArgs",
            (),
            {
                "pack": [],
                "concept": [],
                "staged_only": True,
                "output": None,
            },
        )()

        with tempfile.TemporaryDirectory() as directory:
            args.output = Path(directory) / "composed.json"
            staging_content.compose(args, [{"pack_id": "01_test"}], [entry])
            composed = json.loads(args.output.read_text(encoding="utf-8"))

        self.assertEqual(
            composed["concepts"][0]["triggers"],
            [{"type": "held_item", "registry_ids": ["minecraft:iron_sword"]}],
        )


if __name__ == "__main__":
    unittest.main()
