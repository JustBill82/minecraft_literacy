#!/usr/bin/env python3
"""Validate and prepare inert future content for Minecraft Literacy."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STAGING_ROOT = Path(__file__).resolve().parent
PACKS_DIR = STAGING_ROOT / "packs"
PACK_SCHEMA_PATH = STAGING_ROOT / "pack.schema.json"
RUNTIME_SCHEMA_PATH = PROJECT_ROOT / "content" / "vocabulary.schema.json"
CANONICAL_PATH = PROJECT_ROOT / "content" / "vocabulary.json"
VOICE_PROFILE_PATH = PROJECT_ROOT / "tools" / "voice_profile.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "build" / "staged-content"
AUDIO_DIRECTORIES = {
    "word": "words",
    "spelling": "spellings",
    "combined": "combined",
    "phonics": "phonics",
}


@dataclass(frozen=True)
class StagedConcept:
    pack_id: str
    stage_order: int
    position: int
    data: dict[str, Any]


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def pack_paths() -> list[Path]:
    return sorted(PACKS_DIR.glob("*.json"))


def format_schema_errors(path: Path, errors: Iterable[Any]) -> list[str]:
    formatted = []
    for error in errors:
        location = ".".join(str(part) for part in error.absolute_path) or "<root>"
        formatted.append(f"{path.relative_to(PROJECT_ROOT)}:{location}: {error.message}")
    return formatted


def load_and_validate() -> tuple[list[dict[str, Any]], list[StagedConcept]]:
    from jsonschema import Draft202012Validator

    paths = pack_paths()
    if not paths:
        raise ValueError(f"No staged packs found in {PACKS_DIR}")

    schema_validator = Draft202012Validator(read_json(PACK_SCHEMA_PATH))
    packs = []
    schema_errors: list[str] = []
    for path in paths:
        pack = read_json(path)
        packs.append(pack)
        schema_errors.extend(
            format_schema_errors(
                path,
                sorted(
                    schema_validator.iter_errors(pack),
                    key=lambda error: tuple(str(part) for part in error.absolute_path),
                ),
            )
        )
    if schema_errors:
        raise ValueError("Staged pack schema validation failed:\n" + "\n".join(schema_errors))

    canonical = read_json(CANONICAL_PATH)
    concept_ids = {concept["id"] for concept in canonical["concepts"]}
    sound_events = {
        clip["event"]
        for concept in canonical["concepts"]
        for clip in concept["audio"].values()
    }
    trigger_keys = {
        (trigger["type"], registry_id)
        for concept in canonical["concepts"]
        for trigger in concept["triggers"]
        for registry_id in trigger["registry_ids"]
    }

    errors: list[str] = []
    pack_ids: dict[str, int] = {}
    staged: list[StagedConcept] = []
    positions: dict[str, tuple[int, int]] = {
        concept["id"]: (0, index)
        for index, concept in enumerate(canonical["concepts"])
    }

    for pack in packs:
        pack_id = pack["pack_id"]
        stage_order = pack["stage_order"]
        if pack_id in pack_ids:
            errors.append(f"Duplicate pack id: {pack_id}")
        pack_ids[pack_id] = stage_order
        expected_prefix = f"{stage_order:02d}_"
        if not pack_id.startswith(expected_prefix):
            errors.append(f"Pack {pack_id} does not match stage_order {stage_order}")
        for index, concept in enumerate(pack["concepts"]):
            staged.append(StagedConcept(pack_id, stage_order, index, concept))
            positions.setdefault(concept["id"], (stage_order, index))

    for pack in packs:
        for prerequisite in pack["prerequisites"]:
            if prerequisite not in pack_ids:
                errors.append(f"{pack['pack_id']} has unknown prerequisite {prerequisite}")
            elif pack_ids[prerequisite] >= pack["stage_order"]:
                errors.append(f"{pack['pack_id']} prerequisite is not earlier: {prerequisite}")

    for entry in staged:
        concept = entry.data
        concept_id = concept["id"]
        location = f"{entry.pack_id}/{concept_id}"
        if concept_id in concept_ids:
            errors.append(f"Duplicate or canonical concept id at {location}")
        concept_ids.add(concept_id)

        letters = "".join(concept["spelling"])
        word_letters = concept["word"].replace(" ", "")
        if letters != word_letters:
            errors.append(f"Spelling does not match word at {location}")
        sound_print = "".join(part["print"] for part in concept["sound_parts"])
        if sound_print != word_letters:
            errors.append(f"Sound parts do not cover the printed word at {location}: {sound_print}")

        expected_spelling = ", ".join(concept["spelling"]) + "."
        if concept["audio"]["spelling"]["text"] != expected_spelling:
            errors.append(f"Spelling prompt is not deterministic at {location}")
        expected_combined = f"{concept['audio']['word']['text']} {expected_spelling}"
        if concept["audio"]["combined"]["text"] != expected_combined:
            errors.append(f"Combined prompt is not deterministic at {location}")

        for clip_type, clip in concept["audio"].items():
            expected_event = f"literacy:{clip_type}.{concept_id}"
            if clip["event"] != expected_event:
                errors.append(f"Unexpected {clip_type} event at {location}: {clip['event']}")
            if clip["event"] in sound_events:
                errors.append(f"Duplicate sound event at {location}: {clip['event']}")
            sound_events.add(clip["event"])

        for trigger in concept["triggers"]:
            for registry_id in trigger["registry_ids"]:
                key = (trigger["type"], registry_id)
                if key in trigger_keys:
                    errors.append(f"Duplicate trigger at {location}: {key[0]} / {key[1]}")
                trigger_keys.add(key)

        current_position = (entry.stage_order, entry.position)
        for review_link in concept["review_links"]:
            linked_position = positions.get(review_link)
            if linked_position is None:
                errors.append(f"Unknown review link at {location}: {review_link}")
            elif linked_position >= current_position:
                errors.append(f"Review link is not earlier at {location}: {review_link}")

    if errors:
        raise ValueError("Staged content validation failed:\n" + "\n".join(errors))
    return packs, staged


def runtime_trigger_types() -> set[str]:
    trigger_type = read_json(RUNTIME_SCHEMA_PATH)["$defs"]["trigger"]["properties"]["type"]
    if "const" in trigger_type:
        return {trigger_type["const"]}
    return set(trigger_type.get("enum", []))


def select_entries(
        staged: list[StagedConcept],
        pack_ids: set[str],
        concept_ids: set[str],
) -> list[StagedConcept]:
    return [
        entry
        for entry in staged
        if (not pack_ids or entry.pack_id in pack_ids)
        and (not concept_ids or entry.data["id"] in concept_ids)
    ]


def runtime_concept(entry: StagedConcept, allowed_triggers: set[str]) -> dict[str, Any] | None:
    concept = entry.data
    triggers = [
        {
            "type": trigger["type"],
            "registry_ids": trigger["registry_ids"],
        }
        for trigger in concept["triggers"]
        if trigger["type"] in allowed_triggers
        and trigger["adapter_status"] == "available"
    ]
    if not triggers:
        return None
    audio = {
        clip_type: {
            "text": clip["text"],
            "event": clip["event"],
        }
        for clip_type, clip in concept["audio"].items()
        if clip_type in {"word", "spelling", "combined"}
    }
    return {
        "id": concept["id"],
        "word": concept["word"],
        "spelling": concept["spelling"],
        "cooldown_seconds": None,
        "triggers": triggers,
        "audio": audio,
    }


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def compose(args: argparse.Namespace, packs: list[dict[str, Any]], staged: list[StagedConcept]) -> None:
    from jsonschema import Draft202012Validator

    allowed_triggers = runtime_trigger_types()
    requested_packs = set(args.pack)
    requested_concepts = set(args.concept)
    known_packs = {pack["pack_id"] for pack in packs}
    known_concepts = {entry.data["id"] for entry in staged}
    reject_unknown_selections(
        requested_packs,
        requested_concepts,
        known_packs,
        known_concepts,
    )
    selected = select_entries(staged, requested_packs, requested_concepts)
    composed = [] if args.staged_only else list(read_json(CANONICAL_PATH)["concepts"])
    skipped = []
    for entry in selected:
        concept = runtime_concept(entry, allowed_triggers)
        if concept is None:
            skipped.append(entry.data["id"])
        else:
            composed.append(concept)

    output = {
        "$schema": "./vocabulary.schema.json",
        "schema_version": 1,
        "concepts": composed,
    }
    schema_errors = sorted(
        Draft202012Validator(read_json(RUNTIME_SCHEMA_PATH)).iter_errors(output),
        key=lambda error: tuple(str(part) for part in error.absolute_path),
    )
    if schema_errors:
        raise ValueError(
            "Composed runtime vocabulary is invalid:\n"
            + "\n".join(error.message for error in schema_errors)
        )
    write_json(args.output, output)
    print(
        f"Composed {len(composed)} runtime concepts at {args.output} "
        f"using trigger types {sorted(allowed_triggers)}"
    )
    if skipped:
        print(f"Kept {len(skipped)} concepts staged because their adapters are not supported")


def kokoro_manifest(args: argparse.Namespace, staged: list[StagedConcept]) -> None:
    requested_packs = set(args.pack)
    requested_concepts = set(args.concept)
    known_packs = {entry.pack_id for entry in staged}
    known_concepts = {entry.data["id"] for entry in staged}
    reject_unknown_selections(
        requested_packs,
        requested_concepts,
        known_packs,
        known_concepts,
    )
    selected = select_entries(staged, requested_packs, requested_concepts)
    concepts = []
    for entry in selected:
        concept = entry.data
        clips = []
        for clip_type, clip in concept["audio"].items():
            clips.append(
                {
                    "type": clip_type,
                    "text": clip["text"],
                    "event": clip["event"],
                    "output": (
                        f"assets/literacy/sounds/{AUDIO_DIRECTORIES[clip_type]}/"
                        f"{concept['id']}.ogg"
                    ),
                    "review_required": clip_type == "phonics",
                }
            )
        concepts.append(
            {
                "pack_id": entry.pack_id,
                "stage_order": entry.stage_order,
                "concept_id": concept["id"],
                "word": concept["word"],
                "clips": clips,
                "sound_parts": concept["sound_parts"],
            }
        )
    manifest = {
        "schema_version": 1,
        "voice_profile": read_json(VOICE_PROFILE_PATH),
        "phonics_policy": "Every phonics clip and sound-part cue requires adult listening review.",
        "concepts": concepts,
    }
    write_json(args.output, manifest)
    print(f"Wrote {len(concepts)} concepts to {args.output}")


def reject_unknown_selections(
        requested_packs: set[str],
        requested_concepts: set[str],
        known_packs: set[str],
        known_concepts: set[str],
) -> None:
    unknown_packs = sorted(requested_packs - known_packs)
    unknown_concepts = sorted(requested_concepts - known_concepts)
    errors = []
    if unknown_packs:
        errors.append(f"Unknown pack selection: {', '.join(unknown_packs)}")
    if unknown_concepts:
        errors.append(f"Unknown concept selection: {', '.join(unknown_concepts)}")
    if errors:
        raise ValueError("\n".join(errors))


def print_summary(packs: list[dict[str, Any]], staged: list[StagedConcept]) -> None:
    adapter_counts = Counter(
        trigger["type"]
        for entry in staged
        for trigger in entry.data["triggers"]
    )
    print(f"Staged library is valid: {len(packs)} packs, {len(staged)} concepts")
    for pack in packs:
        print(f"  {pack['pack_id']}: {len(pack['concepts'])} concepts")
    print("Adapter coverage:")
    for adapter, count in sorted(adapter_counts.items()):
        print(f"  {adapter}: {count} concepts")


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("validate", help="Validate schemas and cross-pack semantics")
    subparsers.add_parser("summary", help="Validate and summarize the staged library")

    compose_parser = subparsers.add_parser(
        "compose",
        help="Write a reviewable runtime vocabulary using currently supported trigger types",
    )
    compose_parser.add_argument("--pack", action="append", default=[], help="Pack id to include")
    compose_parser.add_argument("--concept", action="append", default=[], help="Concept id to include")
    compose_parser.add_argument("--staged-only", action="store_true", help="Omit canonical concepts")
    compose_parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_DIR / "vocabulary.json",
    )

    manifest_parser = subparsers.add_parser(
        "kokoro-manifest",
        help="Write prompts and target paths without synthesizing audio",
    )
    manifest_parser.add_argument("--pack", action="append", default=[], help="Pack id to include")
    manifest_parser.add_argument("--concept", action="append", default=[], help="Concept id to include")
    manifest_parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_DIR / "kokoro-prompts.json",
    )
    return parser


def main() -> None:
    args = create_parser().parse_args()
    packs, staged = load_and_validate()
    if args.command == "validate":
        print(f"Staged library is valid: {len(packs)} packs, {len(staged)} concepts")
    elif args.command == "summary":
        print_summary(packs, staged)
    elif args.command == "compose":
        compose(args, packs, staged)
    elif args.command == "kokoro-manifest":
        kokoro_manifest(args, staged)


if __name__ == "__main__":
    main()
