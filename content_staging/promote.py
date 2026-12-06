#!/usr/bin/env python3
"""Copy selected staged concepts into the canonical runtime vocabulary."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STAGING_ROOT = Path(__file__).resolve().parent
SOURCE_DIR = STAGING_ROOT / "source"
CANONICAL_PATH = PROJECT_ROOT / "content" / "vocabulary.json"
PROMOTED_PATH = SOURCE_DIR / "promoted.json"

# Ordinary overworld blocks a child actually hits.
FIRST_WAVE = [
    "sand", "mud", "bed", "pot", "moss", "red", "web", "tuff",
    "pink", "lamp", "bell", "nest", "gravel", "melon",
    "chest", "bush", "torch", "chain", "path",
    "grass", "brick", "planks", "slab", "fence", "black", "glass", "flower", "stairs",
    "cake", "rail", "wool", "snow", "leaf", "wheat", "ice", "vine", "cane", "gate", "fire", "wood", "hay",
    "cactus", "door", "fern", "ladder", "gold", "wall", "sign",
    "pumpkin", "mushroom", "campfire", "lantern", "barrel", "honey", "tulip",
]

ORE_WAVE = ["coal", "iron", "copper", "diamond", "emerald"]

ENTITY_WAVE = [
    "zombie", "pig", "cow", "chicken", "sheep", "spider", "skeleton",
    "bee", "cat", "fox", "bat", "frog", "wolf", "rabbit",
]

TOOLS_WAVE = ["sword", "pickaxe", "axe", "shovel", "hoe"]

# Remaining held-item catalog after the five-tool pilot. Keep this exact named
# wave so promotion is one bulk step and does not use the general remaining wave.
HELD_WAVE = [
    "egg", "map", "pod", "ink", "rod", "milk",
    "leather", "shears", "shield", "brush", "feather", "shell",
    "dust", "spear", "stick", "string", "flint", "bread", "clock",
    "bone", "boat", "seed", "frame", "dye", "lead", "pie", "bowl", "book", "boots", "mace",
    "bow", "pearl", "heart", "paper", "sugar", "saddle", "bottle", "armor", "horn", "raw",
    "snowball", "firework", "bone_meal", "helmet", "leggings",
    "apple", "carrot", "potato", "cookie", "bucket", "compass", "spyglass", "trident", "arrow",
]

# Generic ORE is too vague. LIGHT is the invisible light block. CUBE is magma/sulfur cubes.
# WATER and LAVA are fluids and cannot be targeted by the attack-block callback.
SKIP_REMAINING = {"ore", "light", "cube", "water", "lava"}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def used_trigger_keys(canonical: dict) -> set[tuple[str, str]]:
    return {
        (trigger["type"], registry_id)
        for concept in canonical["concepts"]
        for trigger in concept["triggers"]
        for registry_id in trigger["registry_ids"]
    }


def runtime_shape(
        concept: dict,
        allowed_types: set[str],
        used: set[tuple[str, str]],
) -> dict | None:
    triggers = []
    for trigger in concept["triggers"]:
        if trigger["type"] not in allowed_types:
            continue
        registry_ids = [
            registry_id
            for registry_id in trigger["registry_ids"]
            if (trigger["type"], registry_id) not in used
        ]
        if registry_ids:
            triggers.append({"type": trigger["type"], "registry_ids": registry_ids})
            used.update((trigger["type"], registry_id) for registry_id in registry_ids)
    if not triggers:
        return None
    return {
        "id": concept["id"],
        "word": concept["word"],
        "spelling": concept["spelling"],
        "cooldown_seconds": None,
        "triggers": triggers,
        "audio": {
            clip_type: {"text": clip["text"], "event": clip["event"]}
            for clip_type, clip in concept["audio"].items()
            if clip_type in {"word", "spelling", "combined"}
        },
    }


def load_staged_by_id() -> dict[str, dict]:
    found = {}
    for path in sorted((STAGING_ROOT / "packs").glob("*.json")):
        pack = read_json(path)
        for concept in pack["concepts"]:
            found[concept["id"]] = concept
    return found


def remaining_liveable_ids() -> list[str]:
    live = {concept["id"] for concept in read_json(CANONICAL_PATH)["concepts"]}
    leftover = []
    for path in sorted((STAGING_ROOT / "packs").glob("*.json")):
        pack = read_json(path)
        for concept in pack["concepts"]:
            if concept["id"] in live or concept["id"] in SKIP_REMAINING:
                continue
            if any(trigger["type"] in {"attack_block", "attack_entity"} for trigger in concept["triggers"]):
                leftover.append(concept["id"])
    return leftover


def promote(ids: list[str]) -> None:
    skipped = sorted(set(ids) & SKIP_REMAINING)
    if skipped:
        names = ", ".join(skipped)
        raise ValueError(
            f"Cannot promote SKIP_REMAINING concept(s): {names}. "
            "They are reserved from promotion."
        )

    staged = load_staged_by_id()
    canonical = read_json(CANONICAL_PATH)
    existing = {concept["id"] for concept in canonical["concepts"]}
    promoted = set(read_json(PROMOTED_PATH).get("ids", []))
    used = used_trigger_keys(canonical)
    added = []
    skipped = []
    for concept_id in ids:
        if concept_id in existing:
            continue
        if concept_id not in staged:
            raise ValueError(f"Staged concept not found: {concept_id}")
        shaped = runtime_shape(
            staged[concept_id],
            {"attack_block", "attack_entity", "held_item"},
            used,
        )
        if shaped is None:
            skipped.append(concept_id)
            continue
        canonical["concepts"].append(shaped)
        existing.add(concept_id)
        promoted.add(concept_id)
        added.append(concept_id)
    write_json(CANONICAL_PATH, canonical)
    write_json(PROMOTED_PATH, {"ids": sorted(promoted)})
    print(f"Promoted {len(added)} concepts into {CANONICAL_PATH.relative_to(PROJECT_ROOT)}")
    if added:
        print(" " + ", ".join(added))
    if skipped:
        print("Skipped with no unused live triggers: " + ", ".join(skipped))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--wave",
        choices=("first", "ores", "entities", "tools", "held", "remaining"),
        help="Named promotion batch",
    )
    parser.add_argument("--concept", action="append", default=[], help="Promote specific ids")
    args = parser.parse_args()
    waves = {
        "first": FIRST_WAVE,
        "ores": ORE_WAVE,
        "entities": ENTITY_WAVE,
        "tools": TOOLS_WAVE,
        "held": HELD_WAVE,
        "remaining": remaining_liveable_ids(),
    }
    if args.concept:
        ids = args.concept
    elif args.wave:
        ids = waves[args.wave]
    else:
        raise SystemExit("Pass --wave or --concept")
    promote(ids)


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        sys.exit(str(error))
