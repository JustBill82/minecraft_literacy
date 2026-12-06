#!/usr/bin/env python3
"""Compile compact staged concepts into pack JSON using live registry dumps."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STAGING_ROOT = Path(__file__).resolve().parent
PACKS_DIR = STAGING_ROOT / "packs"
SOURCE_DIR = STAGING_ROOT / "source"
CANONICAL_PATH = PROJECT_ROOT / "content" / "vocabulary.json"
REGISTRY_DUMP = PROJECT_ROOT / "build" / "minecraft-registries.json"
GRADLEW = PROJECT_ROOT / "gradlew"

ADAPTER_STATUS = {
    "attack_block": "available",
    "place_block": "available",
    "use_block": "future",
    "attack_entity": "available",
    "spawn_entity": "available",
    "use_entity": "available",
    "held_item": "available",
    "pickup_item": "future",
}
REGISTRY_TRIGGER = {
    "blocks": "attack_block",
    "items": "held_item",
    "entity_types": "attack_entity",
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def ensure_registry_dump() -> dict[str, list[str]]:
    if not REGISTRY_DUMP.exists():
        command = [
            str(GRADLEW),
            "test",
            "--tests",
            "com.bill.minecraftliteracy.core.DumpMinecraftRegistriesTest",
        ]
        completed = subprocess.run(command, cwd=PROJECT_ROOT, check=False)
        if completed.returncode != 0 or not REGISTRY_DUMP.exists():
            raise SystemExit("Failed to dump Minecraft registries. Run the dump test first.")
    return read_json(REGISTRY_DUMP)


def spoken_text(word: str, spoken: str | None) -> str:
    if spoken:
        return spoken if spoken.endswith(".") else spoken + "."
    parts = word.split()
    head = parts[0].capitalize()
    tail = " ".join(part.lower() for part in parts[1:])
    return f"{head} {tail}.".replace("  ", " ") if tail else f"{head}."


def spelling_for(word: str) -> list[str]:
    letters = [letter for letter in word if letter != " "]
    if not letters:
        raise ValueError(f"Word has no letters: {word}")
    return letters


def compile_sound_parts(parts: list[Any]) -> list[dict[str, Any]]:
    compiled = []
    for part in parts:
        if isinstance(part, dict):
            print_text = part["print"]
            phoneme = part["phoneme"]
            kokoro_text = part["kokoro_text"]
        else:
            print_text, phoneme, kokoro_text = part
        compiled.append(
            {
                "print": print_text,
                "phoneme": phoneme,
                "kokoro_text": kokoro_text,
                "review_required": True,
            }
        )
    return compiled


def matches_select(registry_id: str, select: dict[str, Any]) -> bool:
    name = registry_id.split(":", 1)[1]
    equals = select.get("equals")
    if equals is not None:
        return registry_id in equals
    if "endswith" in select and not (registry_id.endswith(select["endswith"]) or name.endswith(select["endswith"])):
        return False
    if "startswith" in select and not registry_id.startswith(select["startswith"]):
        return False
    if "contains" in select and select["contains"] not in registry_id:
        return False
    for needle in select.get("exclude_contains", []):
        if needle in registry_id:
            return False
    if registry_id in set(select.get("exclude", [])):
        return False
    return True


def resolve_ids(
        spec: dict[str, Any],
        registries: dict[str, list[str]],
        used: set[tuple[str, str]],
        location: str,
) -> tuple[str, list[str]]:
    if "ids" in spec:
        registry_name = spec.get("registry")
        trigger_type = spec.get("trigger")
        raw_ids = list(spec["ids"])
        if trigger_type is None:
            if registry_name is None:
                raise ValueError(f"{location}: ids require registry or trigger")
            trigger_type = REGISTRY_TRIGGER[registry_name]
        if registry_name is None:
            registry_name = {
                "attack_block": "blocks",
                "place_block": "blocks",
                "use_block": "blocks",
                "attack_entity": "entity_types",
                "spawn_entity": "entity_types",
                "use_entity": "entity_types",
                "held_item": "items",
                "pickup_item": "items",
            }[trigger_type]
        known = set(registries[registry_name])
        missing = [item for item in raw_ids if item not in known]
        if missing:
            raise ValueError(f"{location}: unknown {registry_name} ids: {', '.join(missing)}")
        free = [item for item in raw_ids if (trigger_type, item) not in used]
        if not free:
            raise ValueError(f"{location}: all explicit ids are already mapped")
        return trigger_type, free

    select = spec["select"]
    registry_name = select["registry"]
    trigger_type = spec.get("trigger") or REGISTRY_TRIGGER[registry_name]
    known = registries[registry_name]
    if "equals" in select:
        missing = [item for item in select["equals"] if item not in known]
        if missing:
            raise ValueError(f"{location}: unknown {registry_name} ids: {', '.join(missing)}")
        candidates = list(select["equals"])
    else:
        candidates = [item for item in known if matches_select(item, select)]
    free = [item for item in candidates if (trigger_type, item) not in used]
    if not free:
        raise ValueError(f"{location}: no unused {registry_name} ids matched {select}")
    return trigger_type, sorted(set(free))


def compile_concept(
        spec: dict[str, Any],
        registries: dict[str, list[str]],
        used: set[tuple[str, str]],
        concept_ids: set[str],
) -> dict[str, Any]:
    concept_id = spec["id"]
    location = f"{spec['pack_id']}/{concept_id}"
    if concept_id in concept_ids:
        raise ValueError(f"Duplicate concept id: {location}")
    word = spec["word"]
    spelling = spelling_for(word)
    sound_parts = compile_sound_parts(spec["parts"])
    covered = "".join(part["print"] for part in sound_parts)
    if covered != "".join(spelling):
        raise ValueError(f"{location}: sound parts {covered} do not cover {''.join(spelling)}")

    trigger_type, registry_ids = resolve_ids(spec, registries, used, location)
    for registry_id in registry_ids:
        used.add((trigger_type, registry_id))
    concept_ids.add(concept_id)

    spoken = spoken_text(word, spec.get("spoken"))
    spelling_text = ", ".join(spelling) + "."
    concept = {
        "id": concept_id,
        "word": word,
        "spelling": spelling,
        "focus": spec["focus"],
        "sound_parts": sound_parts,
        "rhyme_family": spec.get("rhyme_family"),
        "contrast_words": spec.get("contrast_words", []),
        "review_links": spec.get("review_links", []),
        "triggers": [
            {
                "type": trigger_type,
                "registry_ids": registry_ids,
                "adapter_status": ADAPTER_STATUS[trigger_type],
            }
        ],
        "audio": {
            "word": {"text": spoken, "event": f"literacy:word.{concept_id}"},
            "spelling": {"text": spelling_text, "event": f"literacy:spelling.{concept_id}"},
            "combined": {
                "text": f"{spoken} {spelling_text}",
                "event": f"literacy:combined.{concept_id}",
            },
            "phonics": {
                "text": f"Listen and blend the sounds in {word}.",
                "event": f"literacy:phonics.{concept_id}",
                "review_required": True,
            },
        },
    }
    if spec.get("notes"):
        concept["notes"] = spec["notes"]
    return concept


def existing_usage() -> tuple[set[str], set[tuple[str, str]], dict[str, dict[str, Any]]]:
    concept_ids: set[str] = set()
    used: set[tuple[str, str]] = set()
    packs: dict[str, dict[str, Any]] = {}
    canonical = read_json(CANONICAL_PATH)
    for concept in canonical["concepts"]:
        concept_ids.add(concept["id"])
        for trigger in concept["triggers"]:
            for registry_id in trigger["registry_ids"]:
                used.add((trigger["type"], registry_id))
    for path in sorted(PACKS_DIR.glob("*.json")):
        pack = read_json(path)
        packs[pack["pack_id"]] = pack
        for concept in pack["concepts"]:
            concept_ids.add(concept["id"])
            for trigger in concept["triggers"]:
                for registry_id in trigger["registry_ids"]:
                    used.add((trigger["type"], registry_id))
    return concept_ids, used, packs


def load_promoted_ids() -> set[str]:
    path = SOURCE_DIR / "promoted.json"
    if not path.exists():
        return set()
    return set(read_json(path).get("ids", []))


def load_extra_module() -> tuple[list[dict[str, Any]], set[str], set[str]]:
    sys.path.insert(0, str(SOURCE_DIR))
    from extra_concepts import EXTRA, RETIRED_IDS  # type: ignore

    return list(EXTRA), set(RETIRED_IDS), load_promoted_ids()


def scrub_review_links(concept: dict[str, Any], retired: set[str]) -> None:
    concept["review_links"] = [
        link for link in concept.get("review_links", []) if link not in retired
    ]


def normalize_adapter_status(concept: dict[str, Any]) -> None:
    for trigger in concept["triggers"]:
        trigger["adapter_status"] = ADAPTER_STATUS[trigger["type"]]


def compile_extras() -> None:
    registries = ensure_registry_dump()
    concept_ids, used, packs = existing_usage()
    extras, retired, promoted = load_extra_module()
    added: dict[str, int] = {}
    remove_ids = {spec["id"] for spec in extras} | retired | promoted
    canonical_keys = {
        (trigger["type"], registry_id)
        for concept in read_json(CANONICAL_PATH)["concepts"]
        for trigger in concept["triggers"]
        for registry_id in trigger["registry_ids"]
    }
    for pack in packs.values():
        for concept in pack["concepts"]:
            if concept["id"] in remove_ids:
                for trigger in concept["triggers"]:
                    for registry_id in trigger["registry_ids"]:
                        key = (trigger["type"], registry_id)
                        if key not in canonical_keys:
                            used.discard(key)
                concept_ids.discard(concept["id"])
        pack["concepts"] = [concept for concept in pack["concepts"] if concept["id"] not in remove_ids]
        for concept in pack["concepts"]:
            scrub_review_links(concept, retired)
            normalize_adapter_status(concept)
    for spec in extras:
        if spec["id"] in promoted:
            continue
        pack_id = spec["pack_id"]
        if pack_id not in packs:
            raise ValueError(f"Unknown pack_id: {pack_id}")
        concept = compile_concept(spec, registries, used, concept_ids)
        scrub_review_links(concept, retired)
        packs[pack_id]["concepts"].append(concept)
        added[pack_id] = added.get(pack_id, 0) + 1
    for pack_id, pack in packs.items():
        write_json(PACKS_DIR / f"{pack_id}.json", pack)
        print(f"{pack_id}: {len(pack['concepts'])} concepts (+{added.get(pack_id, 0)})")
    print(f"Added {sum(added.values())} staged concepts")
    if retired:
        print(f"Retired {len(retired)} Minecraft-specific concepts")
    if promoted:
        print(f"Kept {len(promoted)} promoted concepts out of staging")


def print_coverage() -> None:
    registries = ensure_registry_dump()
    _concept_ids, used, packs = existing_usage()
    print(f"Staged packs: {len(packs)}")
    print(f"Concepts: {sum(len(pack['concepts']) for pack in packs.values())}")
    print(f"Mapped trigger keys: {len(used)}")
    for name in ("blocks", "items", "entity_types"):
        trigger_type = REGISTRY_TRIGGER[name]
        unused = [
            item
            for item in registries[name]
            if (trigger_type, item) not in used
        ]
        print(f"Unused {name}: {len(unused)} / {len(registries[name])}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("compile", "coverage"))
    args = parser.parse_args()
    if args.command == "compile":
        compile_extras()
    else:
        print_coverage()


if __name__ == "__main__":
    main()
