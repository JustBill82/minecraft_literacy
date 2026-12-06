#!/usr/bin/env python3
"""Summarize local PAL-derived JSONL sessions for parent/AI review, without sending any data."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path


def summarize(paths: list[Path]) -> dict:
    events: Counter = Counter()
    selected: Counter = Counter()
    unmapped: Counter = Counter()
    exposures: Counter = Counter()
    objects: Counter = Counter()
    sessions: dict[str, int] = {}
    seen: set[tuple[str, int]] = set()
    invalid = 0
    duplicates = 0
    for path in paths:
        with path.open(encoding="utf-8", errors="replace") as source:
            for line in source:
                try:
                    event = json.loads(line)
                    if not isinstance(event, dict) or event.get("schema_version") != 1:
                        raise ValueError("Unsupported event schema")
                    session = event["session_id"]
                    sequence = event["seq"]
                    elapsed = event["elapsed_ms"]
                    kind = event["type"]
                    data = event.get("data", {})
                    if (not isinstance(session, str) or not isinstance(sequence, int)
                            or not isinstance(elapsed, int) or elapsed < 0
                            or not isinstance(kind, str) or not isinstance(data, dict)):
                        raise ValueError("Invalid event fields")
                    identity = (session, sequence)
                    if identity in seen:
                        duplicates += 1
                        continue
                    seen.add(identity)
                    sessions[session] = max(sessions.get(session, 0), elapsed)
                    events[kind] += 1
                    if kind == "hotbar_selected" and not data.get("initial", False):
                        item = data.get("selected_item_id", "minecraft:air")
                        if item != "minecraft:air":
                            selected[item] += 1
                            if not data.get("selected_concept_id"):
                                unmapped[item] += 1
                    if kind == "literacy_exposure":
                        exposures[(data.get("concept_id", "unknown"), data.get("outcome", "unknown"))] += 1
                    if kind.endswith("_observed") or kind in {"attack_block", "attack_entity", "use_block", "use_entity", "use_item", "block_broken"}:
                        objects[(kind, data.get("registry_id", "unknown"))] += 1
                except (ValueError, KeyError, TypeError):
                    invalid += 1
    return {
        "files": len(paths),
        "sessions": len(sessions),
        "session_elapsed_minutes": round(sum(sessions.values()) / 60_000, 2),
        "invalid_lines": invalid,
        "duplicate_events_skipped": duplicates,
        "events": dict(events.most_common()),
        "hotbar_choices": dict(selected.most_common()),
        "unmapped_hotbar_choices": dict(unmapped.most_common()),
        "literacy_exposures": [
            {"concept_id": concept, "outcome": outcome, "count": count}
            for (concept, outcome), count in exposures.most_common()
        ],
        "actions_by_object": [
            {"action": action, "registry_id": registry, "count": count}
            for (action, registry), count in objects.most_common()
        ],
        "interpretation": "Actions indicate opportunities for speech, not attention, speech production, or learning. Callback attempts can repeat per hand; initial selections are excluded from choice counts. Session duration includes idle time. Inventory snapshots record changes, not individual UI clicks.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="A session JSONL file or directory containing sessions")
    args = parser.parse_args()
    paths = sorted(args.source.rglob("*.jsonl")) if args.source.is_dir() else [args.source]
    if not paths or any(not path.is_file() for path in paths):
        parser.error("No session JSONL files found")
    print(json.dumps(summarize(paths), indent=2))


if __name__ == "__main__":
    main()
