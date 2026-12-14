import json
import tempfile
import unittest
from pathlib import Path

import plugin_doctor as doctor

DETAILS = """demo 1.0
Component inventory
  Skills (2)  help, review
  Agents (1)  reviewer
  MCP servers (1)  search  (tool schemas resolved at runtime; not counted)
Projected token cost
  Always-on:   ~1,991 tok   added to every session
"""


class PluginDoctorTest(unittest.TestCase):
    def test_parse_details(self):
        self.assertEqual(doctor.parse_details(DETAILS), (1991, {"help", "review", "reviewer"}, True))

    def test_unreadable_cost_is_unknown_not_zero(self):
        self.assertIsNone(doctor.parse_details("new format")[0])

    def test_reads_default_and_manifest_hooks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "hooks").mkdir()
            (root / ".claude-plugin").mkdir()
            hook = {"hooks": {"Stop": [{"hooks": [{"command": "mem", "args": ["stop"]}]}]}}
            (root / "hooks/hooks.json").write_text(json.dumps(hook))
            extra = {"hooks": {"SessionStart": [{"hooks": [{"command": "x", "statusMessage": "Loading"}]}]}}
            (root / "hooks/extra.json").write_text(json.dumps(extra))
            (root / ".claude-plugin/plugin.json").write_text('{"hooks": ["./hooks/extra.json"]}')
            self.assertEqual(
                doctor.plugin_hook_labels(root),
                {("Stop", "mem stop"), ("SessionStart", "x"), ("SessionStart", "Loading")},
            )

    def test_plain_stdout_counts_only_where_the_model_sees_it(self):
        self.assertEqual(doctor.injected_text({"hookEvent": "SessionStart", "stdout": "hi"}), "hi")
        self.assertEqual(doctor.injected_text({"hookEvent": "PostToolUse", "stdout": "hi"}), "")

    def test_measure_hooks_counts_each_text_once(self):
        output = json.dumps({"hookSpecificOutput": {"additionalContext": "abcd"}})
        records = [
            {"type": "hook_success", "hookEvent": "SessionStart", "command": "go", "stdout": output, "durationMs": 10},
            {"type": "hook_additional_context", "hookEvent": "SessionStart", "content": ["abcd"]},
            {"type": "hook_additional_context", "hookEvent": "UserPromptSubmit", "content": ["abcdef"]},
        ]
        owners = {("SessionStart", "go"): {"b", "a"}, ("UserPromptSubmit", "p"): {"a"}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.jsonl"
            path.write_text("".join(json.dumps({"attachment": r}) + "\n" for r in records) + '{"hook_success"')
            stats, used = doctor.measure_hooks([path], owners)
        self.assertEqual(used, 1)
        self.assertEqual(
            dict(stats), {("SessionStart", "a | b"): [1, 4, 10], ("UserPromptSubmit", "one of: a"): [1, 6, 0]}
        )

    def test_find_overlaps(self):
        self.assertEqual(doctor.find_overlaps({"a": {"x", "y"}, "b": {"x"}}), {"x": ["a", "b"]})


if __name__ == "__main__":
    unittest.main()
