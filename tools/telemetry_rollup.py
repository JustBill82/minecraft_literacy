#!/usr/bin/env python3
"""Roll raw literacy JSONL sessions into compact per-day summaries and archive old raw sessions.

Each local calendar day (by session start) becomes one mergeable JSON of counters and play-flow
metrics under <root>/rollups/. Sessions that started before the retention cutoff are packed into
<root>/archive/YYYY-MM.tar.zst and removed from the raw directory. No network access.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo("America/New_York")
CREATIVE = "CreativeModeInventoryScreen"
ACTIVITY = {"hotbar_selected", "inventory_snapshot", "screen_changed", "attack_block", "attack_entity",
            "use_block", "use_entity", "use_item", "place_block_observed", "spawn_entity_observed"}
ACTIONS = {"attack_block", "attack_entity", "use_block", "use_entity", "use_item", "block_broken",
           "place_block_observed", "spawn_entity_observed", "use_entity_observed"}


def parse_time(stamp: str) -> float:
    base, _, frac = stamp.rstrip("Z").partition(".")
    whole = datetime.fromisoformat(base + "+00:00").timestamp()
    return whole + float("0." + (frac or "0"))


def session_id(path: Path) -> str:
    return path.name.removeprefix("session-").removesuffix(".jsonl").rsplit("-", 1)[0]


def read_session(paths: list[Path]) -> list[dict]:
    seen, events = set(), []
    for path in paths:
        with path.open(encoding="utf-8", errors="replace") as source:
            for line in source:
                try:
                    event = json.loads(line)
                    identity = (event["session_id"], event["seq"])
                except (ValueError, KeyError, TypeError):
                    continue
                if identity not in seen:
                    seen.add(identity)
                    events.append(event)
    events.sort(key=lambda event: event["seq"])
    return events


def new_day() -> dict:
    return {"sessions": 0, "wall_minutes": 0.0, "engaged_minutes": Counter(), "events": Counter(),
            "creative_visits": {"count": 0, "durations_s": [], "items_taken": Counter()},
            "hotbar_choices": Counter(), "unmapped_hotbar_choices": Counter(), "spawns": Counter(),
            "exposures": defaultdict(Counter), "actions_by_object": Counter()}


def add_session(day: dict, events: list[dict]) -> None:
    day["sessions"] += 1
    start, end = parse_time(events[0]["t"]), parse_time(events[-1]["t"])
    day["wall_minutes"] += (end - start) / 60
    screen, visit_start, inventory, at_open = "none", None, Counter(), None
    minutes: dict[int, set[str]] = defaultdict(set)
    last_position = None
    visits = day["creative_visits"]
    for event in events:
        kind, data, moment = event["type"], event.get("data") or {}, parse_time(event["t"])
        day["events"][kind] += 1
        if kind == "inventory_snapshot":
            inventory = Counter(slot["item_id"] for slot in data.get("slots", []))
        if kind == "screen_changed":
            new = data.get("screen", "none")
            if screen == CREATIVE and new != CREATIVE and visit_start is not None:
                visits["count"] += 1
                visits["durations_s"].append(round(moment - visit_start, 1))
                for item in inventory:
                    if inventory[item] > at_open[item]:
                        visits["items_taken"][item] += 1
            if new == CREATIVE and screen != CREATIVE:
                visit_start, at_open = moment, Counter(inventory)
            screen = new
        moved = False
        if kind == "player_state":
            position = tuple(round(data.get(axis, 0)) for axis in ("x", "y", "z"))
            moved = last_position is not None and position != last_position
            last_position = position
        if kind in ACTIVITY or moved:
            minutes[int(moment // 60)].add(screen)
        if kind == "hotbar_selected" and not data.get("initial"):
            item = data.get("selected_item_id", "minecraft:air")
            if item != "minecraft:air":
                day["hotbar_choices"][item] += 1
                if not data.get("selected_concept_id"):
                    day["unmapped_hotbar_choices"][item] += 1
        if kind == "spawn_entity_observed":
            day["spawns"][data.get("registry_id", "unknown")] += 1
        if kind == "literacy_exposure":
            day["exposures"][data.get("word", "unknown")][data.get("outcome", "unknown")] += 1
        if kind in ACTIONS:
            day["actions_by_object"][f"{kind}|{data.get('registry_id', 'unknown')}"] += 1
    for screens in minutes.values():
        for name in screens:
            day["engaged_minutes"][name] += 1 / len(screens)


def finish(day: dict) -> dict:
    durations = sorted(day["creative_visits"]["durations_s"])
    pick = lambda q: durations[int(q * (len(durations) - 1))] if durations else None
    visits = day["creative_visits"]
    return {
        "sessions": day["sessions"],
        "wall_minutes": round(day["wall_minutes"], 1),
        "engaged_minutes": {k: round(v, 1) for k, v in day["engaged_minutes"].most_common()},
        "creative_visits": {"count": visits["count"], "total_minutes": round(sum(durations) / 60, 1),
                            "median_s": pick(0.5), "p90_s": pick(0.9), "durations_s": durations,
                            "items_taken": dict(visits["items_taken"].most_common())},
        "events": dict(day["events"].most_common()),
        "hotbar_choices": dict(day["hotbar_choices"].most_common()),
        "unmapped_hotbar_choices": dict(day["unmapped_hotbar_choices"].most_common()),
        "spawns": dict(day["spawns"].most_common()),
        "exposures": {word: dict(c) for word, c in sorted(day["exposures"].items(),
                                                          key=lambda item: -sum(item[1].values()))},
        "actions_by_object": dict(day["actions_by_object"].most_common()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Telemetry root holding raw/, rollups/, archive/")
    parser.add_argument("--keep-days", type=int, default=7, help="Raw sessions newer than this stay unarchived")
    args = parser.parse_args()
    raw, rollups, archive = args.root / "raw", args.root / "rollups", args.root / "archive"
    rollups.mkdir(parents=True, exist_ok=True)
    archive.mkdir(parents=True, exist_ok=True)

    groups: dict[str, list[Path]] = defaultdict(list)
    for path in sorted(raw.glob("session-*.jsonl")):
        groups[session_id(path)].append(path)
    days: dict[str, dict] = defaultdict(new_day)
    starts: dict[str, datetime] = {}
    for sid, paths in groups.items():
        events = read_session(paths)
        if not events:
            continue
        starts[sid] = datetime.fromtimestamp(parse_time(events[0]["t"]), LOCAL)
        add_session(days[starts[sid].strftime("%Y-%m-%d")], events)
    # Rollups are rebuilt only for days whose raw sessions are all still present.
    for key, day in sorted(days.items()):
        (rollups / f"{key}.json").write_text(json.dumps({"date": key, **finish(day)}, indent=1) + "\n")

    cutoff = datetime.now(LOCAL).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=args.keep_days)
    old = defaultdict(list)
    for sid, start in starts.items():
        if start < cutoff:
            old[start.strftime("%Y-%m")].extend(groups[sid])
    for month, paths in sorted(old.items()):
        target = archive / f"{month}.tar.zst"
        with tempfile.TemporaryDirectory(dir=archive) as scratch:
            tar_path = Path(scratch) / f"{month}.tar"
            if target.exists():
                subprocess.run(["zstd", "-dq", str(target), "-o", str(tar_path)], check=True)
            with tarfile.open(tar_path, "a") as bundle:
                present = set(bundle.getnames())
                for path in paths:
                    if path.name not in present:
                        bundle.add(path, arcname=path.name)
            with tarfile.open(tar_path) as bundle:
                missing = {p.name for p in paths} - set(bundle.getnames())
            if missing:
                raise SystemExit(f"Archive {month} is missing {len(missing)} sessions; raw files kept")
            subprocess.run(["zstd", "-19", "-T0", "-qf", str(tar_path), "-o", str(target)], check=True)
        for path in paths:
            path.unlink()
        print(f"archived {len(paths)} files into {target.name}")
    print(f"rollups for {len(days)} days in {rollups}; {sum(map(len, old.values()))} raw files archived")


if __name__ == "__main__":
    main()
