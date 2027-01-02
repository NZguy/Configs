"""The dashboard's own repo: its documents and roadmap on every project's dashboard, and the commands' default project.

Run from the repo root: python -m unittest discover -s tools/review/tests -t tools
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from .test_feature_status import StatusFixture
import docs_server
from .test_review import TOOLS, LocalFixture, git, manifest, progress, setUpModule  # noqa: F401

ORIGIN = "https://github.com/Example/Configs.git"
OWN = {"schema": 1, "epics": [{"id": "infra", "title": "Infrastructure", "page": "docs/epics/infra.md", "features": [
    {"slug": "moved", "title": "Moved", "summary": "Finished before the move"},
    {"slug": "shelved", "title": "Shelved", "summary": "Stopped"},
    {"slug": "later", "title": "Later", "summary": "Not started"}]}]}
DONE = progress("moved", stage="ready-for-review", updated="2026-12-20T10:00:00Z", gatesPassed=5)


def write(folder, rel, text):
    path = os.path.join(folder, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return path


class OwnRepo:
    """A stand-in for the dashboard's repo, with a roadmap and records, and DASHBOARD_HOME naming it."""

    def __init__(self, test):
        self.dir = tempfile.mkdtemp(prefix="own-repo-test-")
        test.addCleanup(shutil.rmtree, self.dir, True)
        self.home = self.copy("configs", ORIGIN)
        for rel, text in self.records().items():
            write(self.home, rel, text)
        patch = mock.patch.dict(os.environ, {"DASHBOARD_HOME": self.home})
        patch.start()
        test.addCleanup(patch.stop)

    def copy(self, name, origin):
        folder = os.path.join(self.dir, name)
        os.makedirs(folder)
        git(folder, "init", "-q")
        git(folder, "config", "remote.origin.url", origin)
        write(folder, "docs/roadmap.json", json.dumps(OWN))
        return folder

    @staticmethod
    def records():
        base = "docs/features"
        return {f"{base}/moved/progress.json": DONE, f"{base}/moved/acceptance.html": "<h1>Moved</h1>",
                f"{base}/moved/review.json": json.dumps(manifest("moved")),
                f"{base}/shelved/progress.json": progress("shelved", stage="parked", reason="Later", gatesPassed=0)}


class OwnDocumentTests(unittest.TestCase):
    def test_only_docs_and_the_readme_open_under_dashboard(self):
        fx = LocalFixture(self)
        patch = mock.patch.dict(os.environ, {"DASHBOARD_HOME": docs_server.CODE_ROOT})  # this repo's own documents
        patch.start()
        self.addCleanup(patch.stop)
        browser = {"Accept": "text/html,*/*", "Sec-Fetch-Dest": "document"}

        def read(path):
            status, body = fx.get(path, headers=browser)
            return status, body.decode("utf-8", "replace") if isinstance(body, bytes) else str(body)
        for path in ("/dashboard/README.md", "/dashboard/docs/plan.md", "/dashboard/docs/roadmap.json",
                     "/dashboard/docs/epics/"):
            status, body = read(path)
            self.assertEqual(status, 200, path)
            if not path.endswith(".json"):
                self.assertEqual(body.count('id="docs-menu"'), 1, path)
        self.assertIn("# Plan", read("/dashboard/docs/plan.md")[1])
        for path in ("/dashboard/tools/feature.py", "/dashboard/.git/config", "/dashboard/.gitignore", "/dashboard/AGENTS.md",
                     "/dashboard/", "/dashboard/docs/../tools/feature.py", "/dashboard/docs/%2e%2e/AGENTS.md",
                     "/dashboard/docs/..%5CAGENTS.md", "/dashboard/docs/%2e%2e%2f%2e%2e%2fAGENTS.md", "/dashboard/DOCS/plan.md"):
            self.assertIn(read(path)[0], (403, 404), path)
        status, body = read("/dashboard/docs/index.html")  # redirected to the one index
        self.assertEqual(status, 200)
        self.assertNotIn("docs-menu", body)


class OwnRoadmapTests(unittest.TestCase):
    def test_records_show_on_the_roadmap_with_a_link(self):
        OwnRepo(self)
        fx = StatusFixture(self)
        body = fx.roadmap()
        self.assertEqual(([e["id"] for e in body["epics"]], body["error"]), (["epic", "infra"], None))
        infra = body["epics"][1]
        self.assertEqual(infra["page"], f"http://127.0.0.1:{fx.port}/dashboard/docs/epics/infra.md")
        self.assertEqual([(f["slug"], f["shown"]["stage"], f.get("record")) for f in infra["features"]],
                         [("moved", "done", "/dashboard/docs/features/moved/acceptance.html"), ("shelved", "parked", None),
                          ("later", "planned", None)])
        self.assertEqual(infra["done"], 1)
        self.assertEqual(fx.rows("moved"), [])
        listed = fx.command()
        self.assertRegex(listed, r"Done +moved")
        self.assertRegex(listed, r"Parked +shelved")
        self.assertIn("Later: Designing", fx.command("later", "designing", "--session", "S"))

    def test_an_old_entry_for_the_same_roadmap_is_ignored(self):
        own = OwnRepo(self)
        other = own.copy("other-checkout", "git@github.com:example/configs.git")
        more = [{"path": os.path.join(folder, "docs", "roadmap.json"), "pages": "https://example.invalid/"}
                for folder in (other, own.home)]
        settings = {"projectName": "Game", "projectKey": "game", "moreRoadmaps": more}
        fx = StatusFixture(self, config_overrides=settings)
        fx.write("tools/review.config.json", json.dumps(settings))
        body = fx.roadmap()
        self.assertEqual(([e["id"] for e in body["epics"]], body["error"]), (["epic", "infra"], None))
        self.assertIn("/dashboard/", body["epics"][1]["page"])
        self.assertNotIn("already on a roadmap", fx.command())


class MovedRecordTests(unittest.TestCase):
    def test_an_older_branch_does_not_list_moved_records_as_new_work(self):
        own = OwnRepo(self)
        fx = StatusFixture(self)
        git(fx.root, "checkout", "-q", "-b", "older")
        for rel, text in own.records().items():
            fx.write(rel, text)
        fx.commit("A branch cut before the move")
        tree = os.path.join(fx.dir, "tree")
        git(fx.root, "worktree", "add", "-q", "--detach", tree, "older")
        self.assertEqual((fx.rows("moved"), fx.rows("shelved")), ([], []))
        with mock.patch.dict(os.environ, {"DASHBOARD_HOME": os.path.join(own.dir, "none")}):
            self.assertNotEqual(fx.rows("moved"), [], "without the records, it would count as new")
        # An edit that isn't committed is new work, and so is a newer status that is.
        fx.write("docs/features/moved/notes.md", "More")
        self.assertEqual(len(fx.rows("moved")), 1)
        os.remove(os.path.join(fx.root, "docs", "features", "moved", "notes.md"))
        fx.write("docs/features/moved/progress.json", progress("moved", stage="building", updated="2026-12-28T10:00:00Z"))
        fx.commit("A new round")
        self.assertEqual(len(fx.rows("moved")), 1)


class DefaultRootTests(unittest.TestCase):
    def test_the_commands_work_on_the_git_folder_they_are_run_in(self):
        fx = StatusFixture(self)
        inside = os.path.join(fx.root, "docs")

        def run(script, *args, folder=inside):
            done = subprocess.run([sys.executable, os.path.join(TOOLS, script), *args], cwd=folder, capture_output=True,
                                  text=True, encoding="utf-8")
            return done.returncode, done.stdout + done.stderr
        code, out = run("feature.py", "demo", "designing", "--session", "S")
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.isfile(os.path.join(fx.root, "docs", "features", "demo", "progress.json")), out)
        code, out = run("report.py", "demo", "--note", "Seen")
        self.assertEqual(code, 0, out)
        plain = tempfile.mkdtemp(prefix="plain-test-")
        self.addCleanup(shutil.rmtree, plain, True)
        code, out = run("feature.py", "loose", "designing", "--session", "S", "--title", "Loose", folder=plain)
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.isfile(os.path.join(plain, "docs", "features", "loose", "progress.json")), out)
