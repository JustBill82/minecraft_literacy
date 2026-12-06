import json
from pathlib import Path
import tempfile
import unittest

from tools.summarize_actions import summarize


class ActionSummaryTest(unittest.TestCase):
    def test_choices_suppression_duplicates_and_truncated_crash_tail(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "session.jsonl"
            events = [
                ("hotbar_selected", {"selected_item_id": "minecraft:llama_spawn_egg", "initial": True}),
                ("hotbar_selected", {"selected_item_id": "minecraft:llama_spawn_egg", "selected_concept_id": "llama"}),
                ("hotbar_selected", {"selected_item_id": "minecraft:unmapped"}),
                ("literacy_exposure", {"concept_id": "llama", "outcome": "cooldown"}),
            ]
            lines = [json.dumps({"schema_version": 1, "session_id": "s", "seq": i,
                                 "elapsed_ms": i * 1000, "type": kind, "data": data})
                     for i, (kind, data) in enumerate(events)]
            path.write_text("\n".join(lines + [lines[1], '{"truncated":']) + "\n")
            result = summarize([path])
            self.assertEqual(result["sessions"], 1)
            self.assertEqual(result["hotbar_choices"]["minecraft:llama_spawn_egg"], 1)
            self.assertEqual(result["unmapped_hotbar_choices"], {"minecraft:unmapped": 1})
            self.assertEqual(result["literacy_exposures"], [{"concept_id": "llama", "outcome": "cooldown", "count": 1}])
            self.assertEqual(result["invalid_lines"], 1)
            self.assertEqual(result["duplicate_events_skipped"], 1)

    def test_separate_sessions_are_retained(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name in ["first", "second"]:
                path = Path(folder) / (name + ".jsonl")
                path.write_text(json.dumps({"schema_version": 1, "session_id": name, "seq": 1,
                                            "elapsed_ms": 60_000, "type": "session_end"}) + "\n")
                paths.append(path)
            result = summarize(paths)
            self.assertEqual(result["sessions"], 2)
            self.assertEqual(result["session_elapsed_minutes"], 2.0)


if __name__ == "__main__":
    unittest.main()
