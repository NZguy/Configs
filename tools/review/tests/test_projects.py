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
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid
from unittest import mock

from . import projects_demo as demo
from . import test_review as base
import docs_server
from .test_review import LocalFixture, git, manifest, progress, remove_read_only, setUpModule  # noqa: F401
from review import gitops
from review.config import Config
from review.gitops import FolderGit, GitError
from review.projects import Projects
from work import client
from work.sessions import Sessions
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


    def test_a_report_for_an_unknown_project_is_refused_and_its_folder_remembered(self):
        store = Store(temp(self))
        self.addCleanup(store.close)
        report = {"key": str(uuid.uuid4()), "feature": "door", "kind": "note", "message": "Hello",
                  "created_at": "2026-12-27T21:00:00Z", "folder": "C:\\games\\jam"}
        with self.assertRaises(work_store.NoProject):
            store.report("jam", report)
        with self.assertRaises(work_store.NoProject):
            store.report("jam", {**report, "key": str(uuid.uuid4()), "created_at": "2026-12-26T00:00:00Z"})
        self.assertEqual(store.unlisted("2026-12-01T00:00:00Z"), [("C:\\games\\jam", "jam", "2026-12-27T21:00:00Z")])
        self.assertEqual(store.unlisted("2026-12-28T00:00:00Z"), [])
        self.assertEqual(store.keys(), set(), "nothing else is stored")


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

    def test_godot_is_only_missed_by_a_project_with_a_command_that_uses_it(self):
        top, home, projects = self.registry(("one", "two", "three"))
        write(os.path.join(top, "two"), "project.godot", "")  # a Godot game with no commands
        write(os.path.join(top, "three"), "tools/review.config.json", json.dumps({"play": ["{godot}"]}))
        with mock.patch.object(Config, "resolve_godot", return_value=None):
            missing = [p["key"] for p in projects.builds()["projects"] if any("Godot was not found" in e for e in p["errors"])]
        self.assertEqual(missing, ["three"])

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


class Dash:
    """A dashboard over HTTP on made-up projects with no GitHub copy. The first is the one the server is started for."""

    def __init__(self, test, main="main", poll=False):
        self.test, self.top, self.main = test, temp(test), main
        self.home = os.path.join(self.top, "work-home")
        patches = mock.patch.dict(os.environ, {"AGENT_WORK_HOME": self.home, "STUB_GAME_SECONDS": "4"})
        patches.start()
        test.addCleanup(patches.stop)
        for left in ("STUB_RECORD", "STUB_FAIL_FLAG"):  # another test's, whose folder is gone
            os.environ.pop(left, None)
        self.first = self.game("first")
        self.port = base.free_port()
        self.httpd, self.service = docs_server.make_server(self.first, self.port, "tools/review.config.json", poll=poll)
        self.projects = self.httpd.projects
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        test.addCleanup(self.close)
        self.token = self.call("GET", "/api/review/token")[1]["token"]

    def close(self):
        for p in self.projects.all:
            service = p.service
            if not service:
                continue
            job = service.runner.busy_with()
            if job:
                service.runner.cancel()
            for name in list(service.games.procs):
                deadline = time.time() + 20
                while service.games.running(name) and time.time() < deadline:
                    time.sleep(0.1)
        self.service.stop()
        self.httpd.shutdown()
        self.httpd.server_close()

    def game(self, name, key=True, commands=True, ready=True, main=None):
        """A Git folder with stand-in commands, and a feature that is ready for review in a worktree of its own."""
        folder = repo(os.path.join(self.top, name), branch=main or self.main, files={
            "tools/review.config.json": demo.settings(name.title(), name if key else None, play=commands, tests=commands),
            ".gitignore": "TestResults/\n"})
        if ready:
            tree = os.path.join(self.top, name + "-door")
            git(folder, "worktree", "add", "-q", "-b", "feature/door", tree)
            demo.write(tree, "docs/features/door/progress.json", progress("door", stage="ready-for-review"))
            for rel, text in demo.ready_files("door", f"{name.title()} door").items():
                demo.write(tree, f"docs/features/door/{rel}", text)
            demo.commit(tree, "ready")
        return folder

    def call(self, method, path, body=None, headers=None):
        sent = {"Origin": f"http://127.0.0.1:{self.port}", "X-Review-Token": getattr(self, "token", ""),
                "Content-Type": "application/json"} if method == "POST" else {}
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                                         data=json.dumps(body or {}).encode() if method == "POST" else None,
                                         headers={**sent, **(headers or {})})
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                return answer.status, json.load(answer)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def add(self, folder):
        status, answer = self.call("POST", "/api/review/projects", {"folder": folder})
        self.test.assertEqual(status, 200, answer)
        return answer["key"]

    def builds(self):
        return self.call("GET", "/api/review/builds")[1]

    def state(self, key):
        return next(p for p in self.builds()["projects"] if p["key"] == key)

    def action(self, key, name, body=None, slug="door"):
        return self.call("POST", f"/api/review/branches/{slug}/{name}?project={key}", body)

    def finish(self, key):
        deadline = time.time() + 60
        while time.time() < deadline:
            job = self.call("GET", f"/api/review/job?project={key}")[1]["job"]
            if not job or job["state"] != "running":
                if job and job["state"] == "failed":
                    print("\n".join(job["lines"]))
                return job
            time.sleep(0.2)
        raise AssertionError("the job did not end")


def listing(folder):
    """Every file in a folder and its size, and what Git says of it."""
    files = sorted((os.path.relpath(os.path.join(d, f), folder), os.path.getsize(os.path.join(d, f)))
                   for d, _, names in os.walk(folder) if ".git" not in d.split(os.sep) for f in names)
    return files, state_of(folder), git(folder, "worktree", "list")


class SeveralProjectsEndToEnd(unittest.TestCase):
    def test_two_games_from_add_to_run(self):
        """AC-11"""
        dash = Dash(self)
        other = dash.game("second")
        before = listing(other)
        status, found = dash.call("POST", "/api/review/projects", {"folder": other, "check": True})
        self.assertEqual((status, found["key"], [c["name"] for c in found["commands"]]),
                         (200, "second", ["build", "tests.quick", "tests.full", "tests.named", "play", "playDemo"]), found)
        self.assertEqual(len(dash.builds()["projects"]), 1, "looking adds nothing")
        self.assertEqual(dash.add(other), "second")
        self.assertEqual(listing(other), before, "adding writes nothing into the folder")
        rows = [(r["key"], r["slug"], r["group"]) for r in dash.builds()["rows"]]
        self.assertEqual(rows, [("first", "door", "ready"), ("second", "door", "ready")])
        for key in ("first", "second"):
            status, answer = dash.action(key, "play-here", {"mode": "demo"})
            self.assertEqual(status, 202, answer)
            self.assertEqual(dash.finish(key)["state"], "passed")
        running = [r for r in ("first", "second") if dash.call("GET", f"/api/review/local/door?project={r}")[1]["ready"]["gameRunning"]]
        self.assertEqual(running, ["first", "second"], "both games run at once")
        for key in ("first", "second"):
            status, answer = dash.action(key, "notes", {"text": f"Note for {key}"})
            self.assertEqual(status, 200, answer)
        with open(os.path.join(dash.top, "second-door", "docs", "features", "door", "playtest-notes.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("Note for second", text)
        self.assertNotIn("Note for first", text)

    def test_no_commands(self):
        """AC-08"""
        dash = Dash(self)
        plain = dash.game("plain", commands=False)
        os.remove(os.path.join(dash.top, "plain-door", "docs", "features", "door", "review.json"))
        demo.commit(os.path.join(dash.top, "plain-door"), "no review.json")
        key = dash.add(plain)
        state = dash.state(key)
        self.assertEqual((state["state"], state["commands"], state["errors"]), ("ok", [], []))
        self.assertIn((key, "door"), [(r["key"], r["slug"]) for r in dash.builds()["rows"]])
        self.assertEqual(dash.action(key, "play-here", {"mode": "start"})[0], 409)
        self.assertEqual(dash.action(key, "run-here", {"suite": "quick"})[0], 409)
        self.assertFalse(os.path.exists(os.path.join(dash.top, "plain-review", "repo")), "no review copy")
        self.assertEqual([p["errors"] for p in dash.call("GET", "/api/review/roadmap")[1]["projects"]][1], [])

    def test_demo_room_of_a_game_that_is_not_godot(self):
        """The command takes what Builds takes: a plain name for the room."""
        dash = Dash(self)
        folder = dash.game("second")
        done = subprocess.run([sys.executable, os.path.join(base.TOOLS, "feature.py"), "--root", os.path.join(dash.top, "second-door"),
                               "door", "ready-for-review", "--session", "me"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_project_with_no_name_is_called_after_its_folder(self):
        dash = Dash(self)
        plain = repo(os.path.join(dash.top, "My Game"), files={"README.md": "# My Game"})
        status, found = dash.call("POST", "/api/review/projects", {"folder": plain, "check": True})
        self.assertEqual((status, found["name"], found["key"]), (200, "My Game", "my-game"), found)
        self.assertEqual(dash.state(dash.add(plain))["name"], "My Game")

    def test_files_stay_inside_the_feature(self):
        """AC-13"""
        dash = Dash(self)
        key = dash.add(dash.game("second"))
        dash.builds()

        def status(path):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{dash.port}{path}", timeout=30) as answer:
                    return answer.status
            except urllib.error.HTTPError as e:
                return e.code

        base_path = f"/projects/{key}/local-files/door/"
        self.assertEqual(status(base_path + "acceptance.html"), 200)
        for rest in ("..%2f..%2f..%2f.git", "..%2f..%2f..%2ftools%2freview.config.json", "%2e%2e/%2e%2e/%2e%2e/README.md",
                     "..%5c..%5c..%5ctools%5creview.config.json", "C:%5cWindows%5cwin.ini"):
            self.assertIn(status(base_path + rest), (400, 403, 404), rest)
        self.assertEqual(status("/projects/nobody/local-files/door/design.html"), 404)

    def test_documents_of_another_project(self):
        """AC-13: only its docs/ and README.md open, and only while it is listed."""
        dash = Dash(self)
        folder = dash.game("second")
        write(folder, "docs/guide.md", "# The guide")
        write(folder, "README.md", "# Second")
        key = dash.add(folder)

        def read(path):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{dash.port}{path}", timeout=30) as answer:
                    return answer.status, answer.read().decode()
            except urllib.error.HTTPError as e:
                return e.code, ""

        self.assertEqual(read(f"/projects/{key}/docs/guide.md"), (200, "# The guide"))
        self.assertEqual(read(f"/projects/{key}/README.md"), (200, "# Second"))
        for rest in ("docs/../tools/review.config.json", "docs/%2e%2e/tools/review.config.json", "tools/review.config.json",
                     ".gitignore", "docs/..%5ctools%5creview.config.json", "docs/%2e%2e%2f%2e%2e%2fwork-home/work.db",
                     "docs/.hidden", "DOCS/guide.md"):
            self.assertIn(read(f"/projects/{key}/{rest}")[0], (403, 404), rest)
        self.assertEqual(read("/projects/nobody/docs/guide.md")[0], 404)
        dash.call("POST", "/api/review/projects", {"key": key, "hidden": True})
        self.assertEqual(read(f"/projects/{key}/docs/guide.md")[0], 404)

    def test_docs_list_has_every_project(self):
        """AC-17"""
        dash = Dash(self)
        own = temp(self)
        write(own, "docs/dashboard.md", "# The dashboard")
        write(own, "docs/index.html", "<title>Index</title>")
        patch = mock.patch.dict(os.environ, {"DASHBOARD_HOME": own})
        patch.start()
        self.addCleanup(patch.stop)
        write(dash.first, "docs/plan.html", "<title>The &amp; plan</title>")
        folder = dash.game("second")
        write(folder, "docs/guide.md", "# The guide")
        write(folder, "docs/.secret.md", "no")
        write(folder, "docs/data.json", "{}")
        key = dash.add(folder)

        def listed():
            status, answer = dash.call("GET", "/api/review/docs")
            self.assertEqual(status, 200)
            return {(d["key"], d["path"]): (d["title"], d["url"]) for d in answer["docs"]}

        self.assertEqual(listed(), {("first", "docs/plan.html"): ("The & plan", "/docs/plan.html"),
                                    ("first", "dashboard/docs/dashboard.md"): ("The dashboard", "/dashboard/docs/dashboard.md"),
                                    (key, "docs/guide.md"): ("The guide", f"/projects/{key}/docs/guide.md")})
        write(folder, "README.md", "# Read me")  # a new file shows with no restart
        self.assertEqual(listed()[(key, "README.md")], ("Read me", f"/projects/{key}/README.md"))
        for _, url in listed().values():
            with urllib.request.urlopen(f"http://127.0.0.1:{dash.port}{url}", timeout=30) as answer:
                self.assertEqual(answer.status, 200, url)
        dash.call("POST", "/api/review/projects", {"key": key, "hidden": True})
        self.assertNotIn(key, [k for k, _ in listed()])

    def test_unlisted_report_waits_then_lands(self):
        """AC-19, direct and through the outbox."""
        dash = Dash(self)
        jam = dash.game("jam")
        tree = jam + "-door"

        def note(text):
            subprocess.run([sys.executable, os.path.join(base.TOOLS, "report.py"), "door", "--root", tree, "--note", text,
                            "--session", "Jam"], check=True, capture_output=True)

        self.assertEqual(dash.builds()["unlisted"], [])
        note("while the dashboard is on")
        with mock.patch.dict(os.environ, {"AGENT_WORK_HOME": dash.home}):
            os.rename(os.path.join(dash.home, "server.json"), os.path.join(dash.home, "server.away"))
            note("while it is off")
            os.rename(os.path.join(dash.home, "server.away"), os.path.join(dash.home, "server.json"))
        dash.projects.first.service.work.check()  # takes in what waits, as each check does
        found = dash.builds()["unlisted"]
        self.assertEqual([os.path.normcase(f["folder"]) for f in found], [os.path.normcase(jam)],
                         "the worktree that reported is offered as its main folder")
        self.assertGreater(found[0]["lastReport"], time.time() - 600)
        outbox = os.path.join(dash.home, "outbox")
        self.assertEqual(len([n for n in os.listdir(outbox) if n.endswith(".json")]), 2)
        with mock.patch("review.projects.UNLISTED_SECONDS", -600):
            self.assertEqual(dash.builds()["unlisted"], [], "after 30 days it is no longer offered")
        key = dash.add(found[0]["folder"])
        self.assertEqual(key, "jam")
        self.assertEqual([n for n in os.listdir(outbox) if n.endswith(".json")], [])
        updates = dash.call("GET", "/api/v1/projects/jam/features/door")[1]["updates"]
        self.assertEqual(sorted(u["message"] for u in updates if u["message"]), ["while it is off", "while the dashboard is on"])
        self.assertEqual(dash.builds()["unlisted"], [])

    def test_session_project(self):
        """AC-18: by the working folder or the feature, across projects, and an old sessions.json loads unchanged."""
        dash = Dash(self)
        os.makedirs(dash.home, exist_ok=True)
        old = {"gone": {"name": "Old", "state": "idle", "since": 1, "atLeast": False, "unseen": True, "goneAt": 1}}
        sessions = dash.projects.first.service.sessions
        with open(sessions.path, "w") as f:
            json.dump(old, f)
        self.assertEqual(sessions._load()[0], old)
        second = dash.game("second")
        key = dash.add(second)
        elsewhere = temp(self)

        def entry(sid, cwd):
            return {"id": sid, "name": sid, "state": "working", "waitingFor": None, "note": None, "cwd": cwd}

        report = {"key": str(uuid.uuid4()), "feature": "door", "kind": "note", "message": "Hi", "title": "Door",
                  "created_at": "2026-12-27T21:00:00Z", "session": {"id": "reported", "name": "Reporter"}}
        self.assertEqual(dash.call("POST", f"/api/v1/projects/{key}/reports", report)[0], 201)
        with mock.patch.object(sessions.source, "read", return_value=[
                entry("folder", os.path.join(second, "tools")), entry("worktree", second + "-door"), entry("first", dash.first),
                entry("reported", elsewhere), entry("none", elsewhere), entry("no-folder", None)]):
            sessions.read_once()

        def projects():
            return {r["id"]: (r["project"], r["feature"] and r["feature"]["slug"])
                    for r in dash.call("GET", "/api/v1/sessions")[1]["sessions"]}

        self.assertEqual(projects(), {"folder": (key, None), "worktree": (key, None), "first": ("first", None),
                                      "reported": (key, "door"), "none": (None, None), "no-folder": (None, None)})
        with open(sessions.path, encoding="utf-8") as f:
            self.assertEqual({k for r in json.load(f).values() for k in r}, set(old["gone"]), "the file keeps its fields")
        dash.call("POST", "/api/review/projects", {"key": key, "hidden": True})
        self.assertEqual({sid: p for sid, (p, _) in projects().items() if p}, {"first": "first"})

    def test_no_commits(self):
        """AC-08"""
        dash = Dash(self)
        empty = os.path.join(dash.top, "empty")
        os.makedirs(empty)
        git(empty, "init", "-q")
        write(empty, "docs/features/idea/brief.md", "# Idea")
        key = dash.add(empty)
        self.assertEqual((dash.state(key)["state"], dash.state(key)["errors"]), ("ok", []))
        self.assertEqual([r["slug"] for r in dash.builds()["rows"] if r["key"] == key], ["idea"])

    def test_no_remote(self):
        """AC-05"""
        for main in ("main", "master"):
            with self.subTest(main=main):
                dash = Dash(self, main=main)
                folder = dash.game("second")
                key = dash.add(folder)
                tree = os.path.join(dash.top, "second-door")
                before = (listing(folder)[1:], git(tree, "status", "--porcelain"), git(tree, "rev-parse", "HEAD"))
                row = next(r for r in dash.builds()["rows"] if r["key"] == key)
                self.assertEqual((row["group"], dash.state(key)["remote"]), ("ready", False))
                for name, body in (("run-here", {"suite": "quick"}), ("play-here", {"mode": "demo"})):
                    status, answer = dash.action(key, name, body)
                    self.assertEqual(status, 202, answer)
                    self.assertEqual(dash.finish(key)["state"], "passed", name)
                off = [dash.call("POST", f"/api/review/{route}?project={key}", {"confirm": "door", "message": "x"}) for route in
                       ("setup", "branches/door/pull", "branches/door/run", "branches/door/play", "branches/door/commit",
                        "branches/door/throw-away", "branches/door/discard", "branches/door/clean-up",
                        "branches/door/delete-remote", "merged/door/run", "merged/door/play")]
                self.assertEqual({status for status, _ in off}, {409}, off)
                self.assertEqual((listing(folder)[1:], git(tree, "status", "--porcelain"), git(tree, "rev-parse", "HEAD")), before)
                self.assertFalse(os.path.exists(os.path.join(dash.top, "second-review", "repo")))
                # Merged into its main branch by hand, it is done work.
                git(folder, "merge", "-q", "--no-ff", "-m", "merge", "feature/door")
                self.assertEqual([r["group"] for r in dash.builds()["rows"] if r["key"] == key], ["done"])

    def test_gains_remote(self):
        dash = Dash(self)
        folder = dash.game("second")
        key = dash.add(folder)
        self.assertFalse(dash.state(key)["remote"])
        bare = os.path.join(dash.top, "second.git")
        git(dash.top, "init", "-q", "--bare", "-b", "main", bare)
        git(folder, "remote", "add", "origin", bare)
        git(folder, "push", "-q", "origin", "main")
        dash.builds()  # reads it again, which asks for its review copy
        self.assertEqual(dash.finish(key)["state"], "passed")
        state = dash.state(key)
        self.assertEqual((state["remote"], state["cloneReady"]), (True, True), state)
        self.assertTrue(os.path.isdir(os.path.join(dash.top, "second-review", "repo")))

    def test_add_refuses(self):
        dash = Dash(self)
        plain = os.path.join(dash.top, "not-git")
        os.makedirs(plain)
        inside = os.path.join(dash.top, "first-review", "inside")
        os.makedirs(inside)
        git(inside, "init", "-q")
        bad = repo(os.path.join(dash.top, "bad"), files={"tools/review.config.json": '{"projectKey": "Bad Key"}'})
        taken = repo(os.path.join(dash.top, "taken"), files={"tools/review.config.json": '{"projectKey": "first"}'})
        shared = repo(os.path.join(dash.top, "shared"), files={"tools/review.config.json": '{"reviewHome": "../first-review"}'})
        nested = repo(os.path.join(dash.top, "nested"), files={"tools/review.config.json": '{"reviewHome": "../first/review"}'})
        for folder, why in ((os.path.join(dash.top, "nowhere"), "no folder"), (plain, "git init"), ("relative", "full path"),
                            ("", "full path"), (inside, "review copy"), (dash.first, "already listed"), (bad, "projectKey"),
                            (taken, "belongs to First"), (shared, "reviewHome"), (nested, "reviewHome"),
                            ("\\\\server\\share\\game", "network"), ("//server/share/game", "network")):
            status, answer = dash.call("POST", "/api/review/projects", {"folder": folder, "check": True})
            self.assertIn(status, (400, 409), folder)
            self.assertIn(why, answer["error"], folder)
            self.assertIn(dash.call("POST", "/api/review/projects", {"folder": folder})[0], (400, 409), folder)
        other = dash.game("second")
        for headers in ({"X-Review-Token": "wrong"}, {"Origin": "http://evil.example"}):
            self.assertEqual(dash.call("POST", "/api/review/projects", {"folder": other}, headers)[0], 403)
        self.assertEqual([p["key"] for p in dash.builds()["projects"]], ["first"])

    def test_the_dashboards_roadmap_is_shown_once(self):
        """Its own epics are beside the first project's until its repo is listed, then only there."""
        dash = Dash(self)
        own = dash.game("tooling", ready=False)
        write(own, "docs/roadmap.json", json.dumps({"schema": 1, "epics": [{"id": "infra", "title": "Infrastructure", "features": [
            {"slug": "later", "title": "Later", "summary": "Not started"}]}]}))
        demo.commit(own, "roadmap")
        patch = mock.patch.dict(os.environ, {"DASHBOARD_HOME": own})
        patch.start()
        self.addCleanup(patch.stop)

        def shown():
            dash.builds()
            return json.dumps(dash.call("GET", "/api/review/roadmap")[1]).count('"title": "Infrastructure"')

        dash.projects.first.press()
        self.assertEqual(shown(), 1)
        key = dash.add(own)
        self.assertEqual(shown(), 1)
        dash.call("POST", "/api/review/projects", {"key": key, "hidden": True})
        self.assertEqual(shown(), 1)

    def test_hide_and_add_again(self):
        dash = Dash(self)
        other = dash.game("second")
        key = dash.add(other)
        self.assertEqual(dash.action(key, "mark", {"approved": True})[0], 200)
        before = listing(other)
        self.assertEqual(dash.call("POST", "/api/review/projects", {"key": key, "hidden": True})[0], 200)
        answer = dash.builds()
        self.assertEqual([r["key"] for r in answer["rows"]], ["first"])
        self.assertEqual([(p["key"], p["state"]) for p in answer["projects"]], [("first", "ok"), (key, "hidden")])
        self.assertEqual(dash.call("GET", f"/api/review/local/door?project={key}")[0], 404)
        self.assertEqual(listing(other), before, "nothing is deleted")
        self.assertEqual(dash.add(other), key)
        row = next(r for r in dash.builds()["rows"] if r["key"] == key)
        self.assertTrue(row["looksGood"], "it comes back with what was kept")

    def test_same_feature_name(self):
        """AC-10"""
        dash = Dash(self)
        key = dash.add(dash.game("second"))
        rows = {r["key"]: r for r in dash.builds()["rows"]}
        self.assertEqual({k: (r["slug"], r["title"]) for k, r in rows.items()},
                         {"first": ("door", "Feature door"), key: ("door", "Feature door")})
        folders = [dash.call("GET", f"/api/review/local/door{asked}")[1]["folder"] for asked in ("", f"?project={key}")]
        self.assertEqual([os.path.basename(f) for f in folders], ["first-door", "second-door"])

    def test_old_command_copy_reports(self):
        """An older copy of the commands posts to its settings' key, as before."""
        dash = Dash(self)
        dash.add(dash.game("second"))
        for key in ("first", "second"):
            report = {"key": str(uuid.uuid4()), "feature": "door", "kind": "note", "message": f"old {key}",
                      "created_at": "2026-12-27T21:00:00Z", "title": "Door"}
            self.assertEqual(dash.call("POST", f"/api/v1/projects/{key}/reports", report)[0], 201)
            updates = dash.call("GET", f"/api/v1/projects/{key}/features/door")[1]["updates"]
            self.assertIn(f"old {key}", [u["message"] for u in updates])

    def test_subfolder_projects_keep_their_own_branches(self):
        """Two projects in one repo: a feature branch shows only in the one whose folder it changed."""
        dash = Dash(self)
        top = repo(os.path.join(dash.top, "mono"), files={
            "games/one/tools/review.config.json": demo.settings("One", "one"),
            "games/two/tools/review.config.json": demo.settings("Two", "two")})
        tree = os.path.join(dash.top, "mono-one")
        git(top, "worktree", "add", "-q", "-b", "feature/onlyone", tree)
        demo.write(tree, "games/one/docs/features/onlyone/progress.json", progress("onlyone"))
        demo.commit(tree, "one only")
        git(top, "branch", "feature/closed", "feature/onlyone")  # the same work, open nowhere
        for name in ("one", "two"):
            dash.add(os.path.join(top, "games", name))
        found = sorted((r["key"], r["slug"]) for r in dash.builds()["rows"] if r["key"] != "first")
        self.assertEqual(found, [("one", "closed"), ("one", "onlyone")])
        # Work not committed yet counts too.
        demo.write(tree, "games/two/notes.txt", "started")
        demo.write(tree, "games/two/docs/features/onlyone/brief.md", "# Both")
        for p in dash.projects.all:
            if p.service:
                p.service.local.forget()
        self.assertIn(("two", "onlyone"), [(r["key"], r["slug"]) for r in dash.builds()["rows"]])

    def test_the_first_project_cannot_be_removed(self):
        dash = Dash(self)
        status, answer = dash.call("POST", "/api/review/projects", {"key": "first", "hidden": True})
        self.assertEqual(status, 409, answer)
        self.assertEqual([(p["key"], p["hidden"]) for p in dash.builds()["projects"]], [("first", False)])

    def test_a_review_home_clash_is_found_before_the_others_are_read(self):
        """Just after a restart the other projects have no service yet."""
        dash = Dash(self)
        shared = os.path.join(dash.top, "shared-home")

        def game(name):
            folder = dash.game(name, ready=False)
            data = json.loads(demo.settings(name, name))
            write(folder, "tools/review.config.json", json.dumps({**data, "reviewHome": shared}))
            return folder

        one, two = game("one"), game("two")
        dash.add(one)
        again = Projects(dash.first, None, dash.home, "")
        self.addCleanup(again.first.service.stop)
        self.assertIsNone(next(p for p in again.all if p.key == "one").service)
        with self.assertRaisesRegex(Exception, "reviewHome"):
            again.look(two)

    def test_checks_and_a_request_share_one_service(self):
        """A settings change makes the service again, once, however the two meet."""
        dash = Dash(self)
        other = dash.game("second", ready=False)
        key = dash.add(other)
        projects = dash.projects
        projects.builds()
        write(other, "tools/review.config.json", demo.settings("Second", "second", play=False))
        made, real = [], projects._service

        def slow(p, config=None):
            time.sleep(0.5)
            made.append(p.key)
            return real(p, config)

        projects._service = slow
        projects._poll_wake.wait = lambda *a: projects._stop.set() or False  # one round
        asked = threading.Thread(target=projects.service, args=(key,))
        asked.start()
        projects._checks()
        asked.join()
        projects._stop.clear()
        self.assertEqual(made, [key])

    def test_a_missing_roadmap_names_the_main_branch(self):
        dash = Dash(self, main="master")
        errors = dash.state("first")["errors"]
        dash.call("GET", "/api/review/roadmap")
        plan = dash.call("GET", "/api/review/roadmap")[1]
        self.assertEqual(plan["error"], "docs/roadmap.json is not on master yet.", errors)
        dash.add(dash.game("second", ready=False))
        self.assertEqual([p["errors"] for p in dash.call("GET", "/api/review/roadmap")[1]["projects"] if p["key"] == "second"], [[]])

    def test_refresh_with_12_projects(self):
        """AC-20: the answer comes at once; a report shows within 15 s, and an unreported change in a quiet project."""
        dash = Dash(self, poll=True)
        dash.projects.busy_every, dash.projects.quiet_every, dash.projects.in_use_seconds = 2, 8, 3
        folders = [dash.game(f"game-{n}", ready=False) for n in range(11)]
        keys = [dash.add(f) for f in folders]

        def wait(check, seconds):
            deadline = time.time() + seconds
            while time.time() < deadline:
                if check():
                    return True
                time.sleep(0.3)
            return False

        self.assertTrue(wait(lambda: all(p["state"] == "ok" for p in dash.builds()["projects"]), 90))
        longest = 0
        for _ in range(5):
            start = time.time()
            self.assertEqual(len(dash.builds()["projects"]), 12)
            longest = max(longest, time.time() - start)
        self.assertLess(longest, 1)

        def has(key, slug):
            return (key, slug) in [(r["key"], r["slug"]) for r in dash.builds()["rows"]]

        write(folders[3], "docs/features/quiet/brief.md", "# Quiet")  # nobody reports this
        self.assertTrue(wait(lambda: has(keys[3], "quiet"), 30))
        write(folders[7], "docs/features/told/progress.json", progress("told"))
        report = {"key": str(uuid.uuid4()), "feature": "told", "kind": "note", "message": "Here",
                  "created_at": "2026-12-27T21:00:00Z", "title": "Told"}
        self.assertEqual(dash.call("POST", f"/api/v1/projects/{keys[7]}/reports", report)[0], 201)
        told = time.time()
        self.assertTrue(wait(lambda: has(keys[7], "told"), 15))
        self.assertLess(time.time() - told, 5, "a report wakes the reading turn and goes first")

        # Reading three projects takes 2 s each. The answer still comes at once, just after they reported.
        slow = [p for p in dash.projects.all if p.key in keys[:3]]
        real = {p: p.service.builds for p in slow}
        for p in slow:
            p.service.builds = lambda read=real[p]: time.sleep(2) or read()
        for key in keys[:3]:
            self.assertEqual(dash.call("POST", f"/api/v1/projects/{key}/reports", {**report, "key": str(uuid.uuid4())})[0], 201)
        start = time.time()
        dash.builds()
        self.assertLess(time.time() - start, 1)
        for p in slow:
            p.service.builds = real[p]

    def test_buttons_follow_a_job_and_a_game_ending(self):
        dash = Dash(self, poll=True)
        key = dash.add(dash.game("second"))
        detail = lambda: dash.call("GET", f"/api/review/local/door?project={key}")[1]["ready"]
        self.assertEqual(dash.action(key, "play-here", {"mode": "start"})[0], 202)
        self.assertEqual(dash.finish(key)["state"], "passed")
        self.assertIsNone(dash.state(key)["job"], "the job's end shows")
        self.assertTrue(detail()["gameRunning"])
        deadline = time.time() + 30
        while detail()["gameRunning"] and time.time() < deadline:
            time.sleep(0.5)
        self.assertFalse(detail()["gameRunning"], "the game's end shows, so Play is offered again")
        self.assertEqual(dash.action(key, "run-here", {"suite": "quick"})[0], 202)
        self.assertEqual(dash.finish(key)["state"], "passed")
        self.assertIsNone(dash.state(key)["job"])
        self.assertTrue(detail()["hereResults"]["quick"]["passed"])

    def approved_then_pulled(self, newer=False):
        """A published feature given "Looks good" for its folder, then pulled. The folder may have moved on first."""
        fx = LocalFixture(self)
        fx.feature("demo", stage="ready-for-review")
        fx.publish("demo")
        if newer:
            fx.write("newer.txt", "not published")
            fx.commit("newer, unpublished")
        mark = "/api/review/branches/demo/mark"
        self.assertEqual(fx.post(mark, {"playtested": True, "approved": True})[0], 200)
        self.assertEqual(fx.post("/api/review/branches/demo/pull")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        detail = fx.get("/api/review/branches/demo")[1]
        self.assertEqual((detail["pulled"], detail["playtested"], detail["approved"]), (True, False, False), "its own marks")
        return fx, mark

    def test_the_folders_looks_good_is_never_the_pulled_copys(self):
        self.approved_then_pulled(newer=True)

    def test_playtested_never_gives_or_takes_an_approval(self):
        fx, mark = self.approved_then_pulled()
        detail = lambda: fx.get("/api/review/branches/demo")[1]
        # With only the folder's mark, and a request that changes neither box among them.
        for ticked in (True, True, False, False, True):
            fx.post(mark, {"playtested": ticked, "approved": False})
            self.assertEqual((detail()["playtested"], detail()["approved"], fx.row("demo")["looksGood"]), (ticked, False, True))
        # With neither mark.
        self.assertEqual(fx.post(mark, {"takeBack": True})[0], 200)
        self.assertEqual((detail()["playtested"], detail()["approved"]), (True, False), "the copy's boxes stay")
        self.assertFalse(fx.row("demo")["looksGood"])
        for ticked in (False, True):
            fx.post(mark, {"playtested": ticked, "approved": False})
            self.assertEqual((detail()["approved"], fx.row("demo")["looksGood"]), (False, False))
        # With the copy's own mark, which Playtested leaves alone.
        fx.post(mark, {"playtested": True, "approved": True})
        fx.post(mark, {"playtested": False, "approved": True})  # the page's request: the server keeps Playtested ticked
        self.assertEqual((detail()["approved"], fx.row("demo")["looksGood"]), (True, True))

    def test_the_folders_looks_good_ends_when_its_work_changes(self):
        fx, mark = self.approved_then_pulled()
        fx.post(mark, {"playtested": True, "approved": False})
        fx.write("game.gd", "a real change")
        fx.commit("change after approval")
        self.assertFalse(fx.row("demo")["looksGood"])
        self.assertFalse(fx.get("/api/review/branches/demo")[1]["approved"])

    def test_looks_good_is_taken_back_on_the_pulled_copy(self):
        """Given for the folder, then pulled. The mark answer holds only what it always did."""
        fx, mark = self.approved_then_pulled()
        self.assertTrue(fx.row("demo")["looksGood"])
        for bad in ({"takeBack": "yes"}, {"takeBack": 1}, {"takeBack": None},
                    {"takeBack": True, "approved": False}, {"takeBack": True, "playtested": True}):
            self.assertEqual(fx.post(mark, bad)[0], 400, bad)
        self.assertTrue(fx.row("demo")["looksGood"], "a refused request changes nothing")
        status, answer = fx.post(mark, {"takeBack": True})
        self.assertEqual(status, 200)
        self.assertLessEqual(set(answer), {"playtested", "approved", "pulledSha", "builtSha", "lastJob", "tests", "results",
                                           "hereResults", "notesError"})
        self.assertFalse(fx.row("demo")["looksGood"])
        self.assertFalse(fx.get("/api/review/branches/demo")[1]["approved"])

    def test_an_approved_pulled_copy_says_nothing_about_newer_work_in_the_folder(self):
        fx, mark = self.approved_then_pulled()
        self.assertEqual(fx.post(mark, {"playtested": True, "approved": True})[0], 200)
        good = lambda: fx.row("demo")["looksGood"]
        notes, status = "docs/features/demo/playtest-notes.md", "docs/features/demo/progress.json"
        self.assertTrue(good())
        fx.write(notes, "Felt good.")
        fx.commit("notes only")
        self.assertTrue(good(), "a commit of only the notes")
        with open(os.path.join(fx.root, status), encoding="utf-8") as f:
            text = f.read()
        fx.write(status, text + "\n")
        self.assertTrue(good(), "the status file, not committed")
        fx.commit("status only")
        self.assertTrue(good(), "a commit of only the status file")
        fx.write("game.gd", "edited")
        self.assertFalse(good(), "an edit")
        os.remove(os.path.join(fx.root, "game.gd"))
        self.assertTrue(good())
        fx.write("game.gd", "committed")
        fx.commit("newer in the folder")
        self.assertFalse(good(), "a commit")
        self.assertTrue(fx.get("/api/review/branches/demo")[1]["approved"], "the copy's own box stays")

    def test_looks_good_is_taken_back_with_no_pulled_copy(self):
        fx = LocalFixture(self)
        fx.feature("demo", stage="ready-for-review")
        fx.publish("demo")
        mark = "/api/review/branches/demo/mark"
        self.assertEqual(fx.post(mark, {"playtested": True, "approved": True})[0], 200)
        status, answer = fx.post(mark, {"takeBack": True})
        self.assertEqual((status, answer["playtested"], answer["approved"]), (200, True, False))
        self.assertFalse(fx.row("demo")["looksGood"])

    def test_reports_from_one_project_never_starve_the_others(self):
        dash = Dash(self)
        for name in ("a", "b"):
            dash.add(dash.game(name, ready=False))
        projects = dash.projects
        projects.builds()
        projects.busy_every = projects.quiet_every = 10
        first, a, b = projects.all
        now = time.monotonic()
        first.read, a.read, b.read = now, now - 1, now - 15
        a.due, a.asked = True, now
        self.assertIs(projects._next(), a, "a report goes before a project that is only due")
        b.read = now - 25
        self.assertIs(projects._next(), b, "one more than twice overdue goes before it")

    def test_a_session_on_a_network_share_is_not_touched(self):
        looked = []
        with mock.patch.object(client, "listed", side_effect=lambda *a: looked.append(a)):
            found = Sessions(None, None, None)._project_of(r"\\deadhost\share\game", [{"key": "a"}])
        self.assertEqual((found, looked), (None, []))

if __name__ == "__main__":
    unittest.main()
