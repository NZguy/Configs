"""The shared status note in each agent tool's instructions file.

Run from the repo root: python -m unittest discover -s tools/review/tests -t tools
"""
import os
import shutil
import tempfile
import unittest

import install_note


class InstallNoteTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="install-note-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "new", "AGENTS.md")

    def read(self):
        with open(self.path, encoding="utf-8", newline="") as f:
            return f.read()

    def test_a_new_file_names_the_real_command(self):
        self.assertTrue(install_note.install(self.path))
        self.assertFalse(install_note.install(self.path), "a second run changes nothing")
        text = self.read()
        self.assertNotIn("{configs}", text)
        command = text.split("python ", 1)[1].split(" ", 1)[0]
        self.assertTrue(os.path.isfile(command), command)

    def test_the_users_own_text_stays(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w", encoding="utf-8", newline="") as f:
            f.write("# Mine\r\nKeep \\1 this.\r\n")
        install_note.install(self.path)
        with open(self.path, "a", encoding="utf-8", newline="") as f:
            f.write("After.\r\n")
        text = self.read()
        older = text.replace("The user follows work", "An older note")
        with open(self.path, "w", encoding="utf-8", newline="") as f:
            f.write(older)
        self.assertTrue(install_note.install(self.path))
        self.assertEqual(self.read(), text)
        self.assertTrue(text.startswith("# Mine\r\nKeep \\1 this.\r\n\r\n<!--") and text.endswith("end -->\r\nAfter.\r\n"))

    def test_half_a_note_is_left_alone(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w", encoding="utf-8", newline="") as f:
            f.write(install_note.START + "\nmine")
        self.assertRaises(ValueError, install_note.install, self.path)
        self.assertEqual(self.read(), install_note.START + "\nmine")


if __name__ == "__main__":
    unittest.main()
