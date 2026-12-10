import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import call, patch

import monitor


class MonitorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state_file = Path(temp.name) / "state.json"
        state_patch = patch.object(monitor, "STATE_FILE", self.state_file)
        state_patch.start()
        self.addCleanup(state_patch.stop)

    def write_state(self, **state):
        self.state_file.write_text(json.dumps(state))

    def check(self, vps, chat=None):
        checks = [call("https://eclipse.style/api/verify")]
        if vps:
            checks.append(call("https://eclipse.style/api/health/chat", True))
        output = io.StringIO()
        with (
            patch.object(monitor, "request_ok", side_effect=[vps, chat]) as probe,
            patch.object(monitor, "notify") as notify,
            redirect_stdout(output),
        ):
            monitor.main()
        self.assertEqual(probe.call_args_list, checks)
        return json.loads(self.state_file.read_text()), notify.call_args_list, output.getvalue()

    def test_skipped_chat_preserves_last_healthy_result(self):
        self.write_state(vps=True, chat=True)
        state, alerts, log = self.check(False)
        self.assertIs(state["chat"], True)
        self.assertEqual(alerts, [call("vps")])
        self.assertIn("Chat: skipped", log)
        self.assertEqual(self.check(True, False)[1], [call("chat")])
        self.assertEqual(self.check(True, False)[1], [])
        self.check(True, True)
        self.assertEqual(self.check(True, False)[1], [call("chat")])

    def test_already_observed_chat_failure_stays_deduplicated(self):
        self.write_state(vps=True, chat=False)
        state, alerts, _ = self.check(False)
        self.assertIs(state["chat"], False)
        self.assertEqual(alerts, [call("vps")])
        self.assertEqual(self.check(True, False)[1], [])

    def test_legacy_false_after_skipped_check_is_unknown(self):
        self.write_state(vps=False, chat=False)
        state, alerts, _ = self.check(False)
        self.assertNotIn("chat", state)
        self.assertEqual(alerts, [])
        self.assertEqual(self.check(True, False)[1], [call("chat")])

    def test_legacy_false_migrates_even_if_site_already_recovered(self):
        self.write_state(vps=False, chat=False)
        self.assertEqual(self.check(True, False)[1], [call("chat")])

    def test_no_chat_result_is_created_on_first_skipped_check(self):
        state, alerts, _ = self.check(False)
        self.assertNotIn("chat", state)
        self.assertEqual(alerts, [call("vps")])


if __name__ == "__main__":
    unittest.main()
