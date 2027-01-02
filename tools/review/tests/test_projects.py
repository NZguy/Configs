"""Tests for several projects in one dashboard. Throwaway folders only, never the real work database.

The fixtures set AGENT_WORK_HOME to a folder of their own, and DASHBOARD_HOME is already a folder that is not there
(see __init__.py).
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from . import test_review as base
from .test_review import LocalFixture, git, manifest, progress, remove_read_only, setUpModule  # noqa: F401
from review import gitops
from review.config import Config
from review.gitops import FolderGit, GitError
from review.projects import Projects
from work import client
from work import store as work_store
from work.store import Store


def write(folder, rel, text):
    full = os.path.join(folder, *rel.split("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return full


def temp(test):
    folder = tempfile.mkdtemp(prefix="projects-test-")
    test.addCleanup(shutil.rmtree, folder, onerror=remove_read_only)
    return folder


def repo(folder, branch="main", files=None, commit=True):
    """A repo of its own with no remote."""
    os.makedirs(folder, exist_ok=True)
    git(folder, "init", "-q", "-b", branch)
    for rel, text in (files or {"README.md": "game\n"}).items():
        write(folder, rel, text)
    if commit:
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", "base")
    return folder


def state_of(folder):
    """Everything a git command could have changed: refs, worktrees, HEAD, status and settings."""
    with open(os.path.join(folder, ".git", "config"), encoding="utf-8") as f:
        settings = f.read()
    return (git(folder, "for-each-ref"), git(folder, "worktree", "list", "--porcelain"),
            git(folder, "status", "--porcelain", "--untracked-files=all"), git(folder, "symbolic-ref", "HEAD"), settings)


class FolderGitTests(unittest.TestCase):
    def test_reads_the_projects_own_branches_and_refuses_everything_else(self):
        folder = repo(os.path.join(temp(self), "game"), "master",
                      {"docs/roadmap.json": "{}", "docs/features/one/acceptance.html": "<h1>One</h1>"})
        git(folder, "branch", "review/one")
        config = Config(folder, {})
        config.main_branch = gitops.find_main(folder)
        self.assertEqual(config.main_branch, "master")
        reader = FolderGit(config)
        before = state_of(folder)
        self.assertTrue(reader.ready())
        sha = git(folder, "rev-parse", "HEAD")
        self.assertEqual(reader.main_sha(), sha)
        self.assertEqual((reader.remote_branches(), reader.feature_branches()), ({}, {}))
        self.assertEqual(reader.main_features(), {"one"})
        self.assertEqual(reader.show(sha, "docs/roadmap.json"), b"{}")
        self.assertEqual(reader.uncommitted(folder), [])
        tree = os.path.join(os.path.dirname(folder), "tree")
        for refused in (lambda: reader.clone(), lambda: reader.fetch(), lambda: reader.commit_all(folder, "x"),
                        lambda: reader.throw_away(folder), lambda: reader.add_worktree("one", tree),
                        lambda: reader.checkout_main(tree, sha), lambda: reader.commit_file(folder, "README.md", "x"),
                        lambda: reader.delete_remote("one")):
            with self.assertRaises(GitError):
                refused()
        # These ask and do not check, so they are refused rather than run.
        for refused in (lambda: reader.remove_worktree("one", tree), lambda: reader.push(folder, "one"),
                        lambda: reader.rebase_onto_remote(folder, "one")):
            with self.assertRaises(GitError):
                refused()
        self.assertEqual(state_of(folder), before)
        self.assertFalse(os.path.exists(tree))

    def test_which_branch_is_main(self):
        top = temp(self)
        self.assertEqual(gitops.find_main(repo(os.path.join(top, "a"), "main")), "main")
        self.assertEqual(gitops.find_main(repo(os.path.join(top, "b"), "master")), "master")
        other = repo(os.path.join(top, "c"), "trunk")
        self.assertIsNone(gitops.find_main(other))
        self.assertTrue(gitops.has_commits(other))
        self.assertIsNone(gitops.find_main(top))  # no repo at all

    def test_a_repo_with_no_commit(self):
        folder = repo(os.path.join(temp(self), "new"), commit=False)
        config = Config(folder, {})
        reader = FolderGit(config)
        self.assertTrue(reader.ready())
        self.assertFalse(gitops.has_commits(folder))
        self.assertIsNone(reader.main_sha())
        self.assertEqual(reader.main_features(), set())

    def test_a_project_that_is_a_subfolder_of_its_repo(self):
        top = repo(os.path.join(temp(self), "many"), files={"games/one/docs/features/a/acceptance.html": "<h1>A</h1>",
                                                           "docs/features/b/acceptance.html": "<h1>B</h1>"})
        folder = os.path.join(top, "games", "one")
        reader = FolderGit(Config(folder, {}))
        self.assertTrue(reader.ready())
        self.assertEqual(reader.main_features(), {"a"})
        self.assertEqual(reader.show(reader.main_sha(), "docs/features/a/acceptance.html"), b"<h1>A</h1>")
        self.assertEqual(reader.own_files(reader.main_sha()), set())


def rows(path):
    """Every row of every table that existed before this feature."""
    db = sqlite3.connect(path)
    try:
        names = ("projects", "epics", "features", "sessions", "folders", "updates", "attachments")
        return [db.execute(f"SELECT * FROM {n} ORDER BY id").fetchall() for n in names]
    finally:
        db.close()


class DatabaseTests(unittest.TestCase):
    def test_todays_database_opens_unchanged_and_an_older_dashboard_still_opens_it(self):
        home = temp(self)
        path = os.path.join(home, "work.db")
        with open(os.path.join(base.TOOLS, "work", "schema.sql"), encoding="utf-8") as f:
            schema = f.read()
        db = sqlite3.connect(path)  # as the dashboard before this feature made it
        db.executescript(schema)
        db.execute("INSERT INTO projects (key, title) VALUES ('shootscroll', 'ShootScroll')")
        db.execute("INSERT INTO features (project_id, slug, title, changed_at) VALUES (1, 'guns', 'Guns', '2026-12-01T00:00:00Z')")
        db.commit()
        db.close()
        before = rows(path)
        store = Store(home)
        self.assertEqual(store.listed(), [])
        store.set_folder("shootscroll", home)
        self.assertEqual([(r["key"], r["name"], r["hidden"]) for r in store.listed()], [("shootscroll", "ShootScroll", False)])
        store.set_hidden("shootscroll", True)
        store.set_folder("shootscroll", home, show=False)
        self.assertTrue(store.listed()[0]["hidden"], "a restart doesn't show a removed project")
        store.close()
        self.assertEqual(rows(path), before)
        # What the older dashboard checks when it opens the file.
        db = sqlite3.connect(path)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], work_store.VERSION)
        self.assertEqual((work_store.VERSION, db.execute("PRAGMA quick_check").fetchone()[0]), (1, "ok"))
        db.close()


class RegistryTests(unittest.TestCase):
    def registry(self, names=("one", "two"), **settings):
        top = temp(self)
        home = os.path.join(top, "work")
        folders = [repo(os.path.join(top, name)) for name in names]
        projects = Projects(folders[0], None, home, "http://127.0.0.1:1/dashboard/")
        projects.fresh = True
        self.addCleanup(projects.first.service.stop)
        for folder in folders[1:]:
            projects.add(folder)
        return top, home, projects

    def test_a_broken_project_shows_why_and_the_others_still_load(self):
        top, home, projects = self.registry(("one", "two", "three", "four"))
        write(os.path.join(top, "one"), "docs/features/here/brief.md", "# Here")
        write(os.path.join(top, "four"), "docs/features/there/brief.md", "# There")
        shutil.rmtree(os.path.join(top, "two"), onerror=remove_read_only)
        write(os.path.join(top, "three"), "tools/review.config.json", "not json")
        answer = projects.builds()
        states = {p["key"]: (p["state"], " ".join(p["errors"])) for p in answer["projects"]}
        self.assertEqual([states[k][0] for k in ("one", "two", "three", "four")], ["ok", "problem", "problem", "ok"])
        self.assertIn("The folder is gone", states["two"][1])
        self.assertIn("tools/review.config.json", states["three"][1])
        self.assertEqual(sorted((r["key"], r["slug"]) for r in answer["rows"]), [("four", "there"), ("one", "here")])
        self.assertEqual([(e["key"]) for e in projects.roadmap()["epics"]], [])
        self.assertFalse(os.path.exists(os.path.join(top, "two")), "a removed folder is never made again")
        # Put right, it loads again with no restart.
        os.remove(os.path.join(top, "three", "tools", "review.config.json"))
        self.assertEqual({p["key"]: p["state"] for p in projects.builds()["projects"]}["three"], "ok")

    def test_the_first_project_keeps_its_key_and_the_list_survives_a_restart(self):
        top, home, projects = self.registry()
        projects.hide("two", True)
        projects.first.service.stop()
        again = Projects(os.path.join(top, "one"), None, home, "")
        self.addCleanup(again.first.service.stop)
        self.assertEqual([(p.key, p.hidden, p.first) for p in again.all], [("one", False, True), ("two", True, False)])
        with open(os.path.join(home, "projects.json"), encoding="utf-8") as f:
            self.assertEqual([p["key"] for p in json.load(f)["projects"]], ["one", "two"])


class FolderNotesTests(unittest.TestCase):
    """Notes and "Looks good" for work with no pulled copy, on a published-nowhere feature in its own folder."""

    def ready(self, **kwargs):
        fx = LocalFixture(self, **kwargs)
        folder = os.path.join(fx.dir, "work")
        git(fx.root, "worktree", "add", "-q", "-b", "feature/bank-shot", folder, "main")
        fx.write("docs/features/bank-shot/progress.json", progress("bank-shot", stage="ready-for-review"), folder)
        fx.write("docs/features/bank-shot/review.json", json.dumps(manifest("bank-shot")), folder)
        fx.write("code.txt", "one", folder)
        fx.commit("ready", folder)
        return fx, folder

    def post(self, fx, name, body, slug="bank-shot"):
        return fx.post(f"/api/review/branches/{slug}/{name}", body)

    def detail(self, fx):
        return fx.get("/api/review/local/bank-shot")[1]

    def test_notes_from_folder(self):
        """AC-06"""
        fx, folder = self.ready()
        self.assertEqual(self.post(fx, "run-here", {"suite": "quick"})[0], 202)
        fx.wait_job()
        before = (state_of(fx.root), git(fx.root, "worktree", "list"), git(folder, "rev-parse", "HEAD"))
        status, answer = self.post(fx, "notes", {"text": "Too fast."})
        self.assertEqual((status, answer["sent"], os.path.samefile(answer["folder"], folder)), (200, True, True), answer)
        with open(os.path.join(folder, "docs", "features", "bank-shot", "playtest-notes.md"), encoding="utf-8") as f:
            self.assertIn("Too fast.", f.read())
        self.assertEqual((state_of(fx.root), git(fx.root, "worktree", "list"), git(folder, "rev-parse", "HEAD")), before)
        seen = self.detail(fx)
        self.assertIn("Too fast.", seen["notes"])
        self.assertEqual(seen["uncommitted"], 0, "the note is not counted")
        self.assertTrue(seen["ready"]["hereResults"]["quick"]["current"])
        # The file is rewritten: the dashboard's copy is shown.
        fx.write("docs/features/bank-shot/playtest-notes.md", "# Playtest notes: bank-shot\n", folder)
        self.assertIn("Too fast.", self.detail(fx)["notes"])
        # Refused: another branch open, and work that is on main. Nothing is written or made.
        git(folder, "switch", "-q", "-c", "elsewhere")
        status, answer = self.post(fx, "notes", {"text": "Again."})
        self.assertEqual(status, 409, answer)
        self.assertIn("feature/bank-shot", answer["error"])
        git(folder, "switch", "-q", "feature/bank-shot")
        git(fx.root, "merge", "-q", "--no-ff", "-m", "merge", "feature/bank-shot")
        git(fx.root, "push", "-q", "origin", "main")
        fx.refresh()
        os.remove(os.path.join(folder, "docs", "features", "bank-shot", "playtest-notes.md"))
        status, answer = self.post(fx, "notes", {"text": "Again."})
        self.assertEqual((status, "already on main" in answer["error"]), (409, True), answer)
        self.assertFalse(os.path.exists(os.path.join(folder, "docs", "features", "bank-shot", "playtest-notes.md")))

    def test_notes_never_follow_a_link(self):
        fx, folder = self.ready()
        outside = os.path.join(fx.dir, "outside.txt")
        write(fx.dir, "outside.txt", "mine")
        os.link(outside, os.path.join(folder, "docs", "features", "bank-shot", "playtest-notes.md"))
        status, answer = self.post(fx, "notes", {"text": "Nope."})
        self.assertEqual((status, "link" in answer["error"]), (409, True), answer)
        with open(outside, encoding="utf-8") as f:
            self.assertEqual(f.read(), "mine")

    def test_looks_good_version(self):
        """AC-07"""
        fx, folder = self.ready()

        def good():
            row = fx.row("bank-shot")
            self.assertEqual(row["shown"]["stage"], "ready-for-review")
            return row["looksGood"]

        def approve():
            status, answer = self.post(fx, "mark", {"approved": True})
            self.assertEqual((status, answer["approved"], answer["playtested"]), (200, True, True), answer)
            self.assertTrue(good())

        self.assertFalse(good())
        main = git(fx.root, "rev-parse", "main")
        approve()
        self.assertEqual(self.post(fx, "notes", {"text": "Nice."})[0], 200)
        self.assertTrue(good(), "a note keeps it")
        git(folder, "add", "docs")
        git(folder, "commit", "-qm", "note")
        self.assertTrue(good(), "committing only the note keeps it")
        fx.write("code.txt", "two", folder)
        self.assertFalse(good(), "an edit ends it")
        self.assertFalse(self.detail(fx)["approved"])
        approve()
        git(folder, "commit", "-qam", "two")
        self.assertFalse(good(), "committing what was uncommitted ends it")
        approve()
        git(folder, "commit", "-q", "--allow-empty", "-m", "same files")
        self.assertTrue(good())
        git(folder, "push", "-q", "origin", "feature/bank-shot:review/bank-shot")
        fx.refresh()
        self.assertFalse(good(), "a newer published version ends it")
        self.assertEqual(git(fx.root, "rev-parse", "main"), main, "it never merges")


class ReportLookupTests(unittest.TestCase):
    """The report commands find a folder's key in the dashboard's list when its settings don't give one."""

    def command(self, name, cwd, *args):
        done = subprocess.run([sys.executable, os.path.join(base.TOOLS, name), *args], cwd=cwd, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        return done.returncode, done.stdout + done.stderr

    def test_report_without_settings_file(self):
        """AC-09: from the folder, from another worktree, and as a subfolder of a repo."""
        top = temp(self)
        home = os.path.join(top, "work-home")
        first, plain = repo(os.path.join(top, "first")), repo(os.path.join(top, "plain"))
        mono = repo(os.path.join(top, "mono"), files={"game/code.txt": "one", "other.txt": "two"})
        with mock.patch.dict(os.environ, {"AGENT_WORK_HOME": home}):
            projects = Projects(first, None, home, "")
            self.addCleanup(projects.first.service.stop)
            projects.fresh = True
            projects.add(plain)
            projects.add(os.path.join(mono, "game"))
            projects.first.service.stop()  # off: reports wait in the outbox

            tree = os.path.join(top, "elsewhere")
            git(plain, "worktree", "add", "-q", "-b", "feature/x", tree, "main")
            mono_tree = os.path.join(top, "mono-tree")
            git(mono, "worktree", "add", "-q", "-b", "feature/y", mono_tree, "main")
            for cwd, slug, key in ((plain, "one", "plain"), (tree, "two", "plain"), (os.path.join(mono, "game"), "three", "game"),
                                   (os.path.join(mono_tree, "game"), "four", "game")):
                code, out = self.command("feature.py", cwd, slug, "building", "--title", slug, "--session", "One")
                self.assertEqual((code, "Saved" in out), (0, True), out)
                self.assertTrue(os.path.isfile(os.path.join(cwd, "docs", "features", slug, "progress.json")), out)
                self.assertEqual(client.project(cwd)["key"], key)
                code, out = self.command("report.py", cwd, slug, "--note", f"note on {slug}", "--session", "One")
                self.assertEqual(code, 0, out)
            self.assertIsNone(client.project(mono)["key"], "the rest of that repo is not listed")
            self.assertIsNone(client.project(top)["key"])
            again = Projects(first, None, home, "")
            self.addCleanup(again.first.service.stop)
            for slug, key in (("one", "plain"), ("two", "plain"), ("three", "game"), ("four", "game")):
                notes = [u["message"] for u in again.first.service.work.store.feature(key, slug)["updates"] if u["kind"] == "note"]
                self.assertEqual(notes, [f"note on {slug}"])
            # A blocked item is kept for a folder with no settings file too.
            code, out = self.command("feature.py", plain, "one", "--blocked", "Which art?", "--session", "One")
            self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
