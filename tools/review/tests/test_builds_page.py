"""The Builds panel in the browser, with no browser: builds_panel.js runs the real script on a stand-in page."""
import os
import shutil
import subprocess
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "builds_panel.js")


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class BuildsPanelTests(unittest.TestCase):
    def test_buttons_keep_their_project_and_redraws_keep_clicks(self):
        done = subprocess.run(["node", SCRIPT], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
