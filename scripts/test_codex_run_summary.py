import json
import tempfile
import unittest
from pathlib import Path

from codex_run_summary import summarize, write_summary


class TestRunSummary(unittest.TestCase):
    def test_completed_and_payload_omitted(self):
        result = summarize([
            '{"type":"thread.started","thread_id":"thread-1"}',
            '{"type":"turn.started"}',
            '{"type":"item.completed","item":{"text":"secret payload"}}',
            '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":3}}',
        ], 0)
        self.assertEqual(result["outcome"], "completed")
        self.assertEqual(result["reported_usage"]["input_tokens"], 10)
        self.assertTrue(result["usage_incomplete"])
        self.assertNotIn("secret payload", json.dumps(result))

    def test_failed_interrupt_and_incomplete(self):
        self.assertEqual(summarize(['{"type":"turn.failed"}'], 0)["outcome"], "failed")
        self.assertEqual(summarize([], 130)["outcome"], "interrupted")
        self.assertEqual(summarize([], 0)["outcome"], "incomplete")
        self.assertEqual(summarize(["not-json"], 1)["malformed_lines"], 1)

    def test_new_turn_drops_prior_terminal(self):
        result = summarize([
            '{"type":"turn.completed","usage":{"input_tokens":2}}',
            '{"type":"turn.started"}',
        ], 0)
        self.assertEqual(result["outcome"], "incomplete")
        self.assertIsNone(result["reported_usage"])

    def test_output_replaces_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "summary.json"
            path.write_text("old")
            summary = summarize([], 1)
            write_summary(summary, path)
            self.assertEqual(json.loads(path.read_text()), summary)
            self.assertEqual(list(path.parent.iterdir()), [path])
