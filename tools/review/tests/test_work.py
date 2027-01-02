"""Tests for the work database: the store's rules, the two commands, reading in, and a feature from planned to done.

The commands run as an agent runs them, against the real server and throwaway folders.
Run from the repo root: python -m unittest discover -s tools/review/tests -t tools
"""
import itertools
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import docs_server
from feature import HereGit
from review import status as st
from review.config import Config
from review.features import Features
from review.local import LocalFeatures, repo_key, repo_name
from work import client
from work.read_in import Work, entries
from work.store import CantOpen, Refused, Store, utc

from .test_feature_status import ROADMAP, StatusFixture
from .test_review import TOOLS, LocalFixture, free_port, git, manifest, progress, setUpModule  # noqa: F401

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40
SESSION_ID = "6c56b801-0000-4000-8000-000000000001"


def t(minute, second=0):
    return f"2026-12-27T21:{minute:02}:{second:02}Z"


def note(**fields):
    return {"key": str(uuid.uuid4()), "feature": "demo", "kind": "note", "message": "Did it", "created_at": t(5), **fields}


def stage(name, at, **fields):
    return {"key": str(uuid.uuid4()), "feature": "demo", "kind": "stage", "stage": name, "created_at": at, **fields}


def run(script, root, *args, **env):
    done = subprocess.run([sys.executable, os.path.join(TOOLS, script), "--root", root, *args], capture_output=True, text=True,
                          encoding="utf-8", env={**os.environ, "CLAUDE_CODE_SESSION_ID": SESSION_ID, **env})
    return done.returncode, done.stdout + done.stderr


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="work-test-")
        self.addCleanup(shutil.rmtree, self.folder, True)

    def store(self, name="home"):
        store = Store(os.path.join(self.folder, name))
        self.addCleanup(store.close)
        store.add_project("game", "Game")
        return store

    def now(self, store):
        f = store.feature("game", "demo")
        return tuple(f[k] for k in ("stage", "gates_passed", "next_step", "reason", "blocked_reason", "changed_at"))

    def test_the_file_and_the_command_are_one_update(self):
        """AC-02: both orders give the same rows, with everything the command knew."""
        told = stage("building", t(1), gates=2, next="Test it", blocked="Needs art", host="PC", folder=self.folder, branch="feature/demo",
                     commit="a" * 40, session={"id": SESSION_ID, "name": "One"})
        read = [{"stage": "building", "at": t(1), "session": "One", "blocked": ""}]
        found = []
        for file_first in (True, False):
            store = self.store(f"home-{file_first}")
            if file_first:
                self.assertEqual(store.from_file("game", "demo", None, None, read), 1)
            self.assertEqual(store.report("game", told)["stored"], "filled" if file_first else "new")
            self.assertEqual(store.from_file("game", "demo", None, None, read), 0)
            self.assertEqual(store.report("game", told)["stored"], "already", "sent twice")
            f = store.feature("game", "demo")
            for u in f["updates"]:
                u.pop("received_at")
            found.append((f["updates"], f["sessions"], self.now(store)))
        self.assertEqual(found[0][0], found[1][0])
        self.assertEqual(found[0][2], found[1][2])
        self.assertEqual(found[0][2], ("building", 2, "Test it", None, "Needs art", t(1)))
        for updates, sessions, _ in found:
            self.assertEqual((len(updates), updates[0]["claude_session_id"], updates[0]["commit_id"]), (1, SESSION_ID, "a" * 40))
            self.assertEqual([(s["claude_session_id"], s["name"]) for s in sessions], [(SESSION_ID, "One")], "the name-only session is gone")

    def test_a_late_report_changes_nothing_newer(self):
        """AC-03: every order of arrival ends the same."""
        reports = [stage("building", t(1), gates=0, blocked=""), stage("building", t(2), gates=0, blocked="Needs art"),
                   stage("building", t(3), gates=1, next="Test it")]
        for i, (extra, expected) in enumerate((([], ("building", 1, "Test it", None, "Needs art", t(3))),
                                               ([stage("ready-for-review", t(4), gates=5, blocked="")], ("ready-for-review", 5, None, None, None, t(4))))):
            for j, order in enumerate(itertools.permutations(reports + extra)):
                store = self.store(f"home-{i}-{j}")
                for r in order:
                    store.report("game", r)
                self.assertEqual(self.now(store), expected)

    def test_two_in_one_second(self):
        store = self.store()
        for gates in (1, 2):
            store.report("game", stage("building", t(1), gates=gates))
        self.assertEqual(self.now(store)[1], 2, "the one that arrived last")

    def test_wrong_reports_store_nothing(self):
        store = self.store()
        store.report("game", stage("building", t(1)))

        def rows():
            return [store.db.execute(f"SELECT COUNT(*) FROM {n}").fetchone()[0] for n in
                    ("projects", "features", "sessions", "folders", "updates", "attachments")]
        before = rows()
        wrong = {
            "no feature": note(feature="other", session={"name": "New"}), "a feature's name": note(feature="../x"), "1000": note(message="x" * 1001),
            "needs a message": note(message=" "), "unknown field": note(extra=1), "UTC": note(created_at="yesterday"),
            "future": note(created_at="2999-01-01T00:00:00Z"), "key must": note(key="file:1:demo:building:x"), "stage must": stage("done", t(2)),
            "gates": stage("building", t(2), gates=6), "blocked must": stage("building", t(2), blocked="x" * 201),
            "can't change the stage": note(blocked=""), "session's name": note(session={"name": "<b>"}), "commit must": note(commit="main"),
            "up to 4 pictures": note(pictures=[{"file": "x"}] * 5), "pictures folder": note(pictures=[{"file": "../work.db"}]),
            "kind must": note(kind="review"),
        }
        for says, data in wrong.items():
            with self.subTest(says), self.assertRaises(Refused) as caught:
                store.report("game", data)
            self.assertIn(says, str(caught.exception))
        for data in (None, [], "x"):
            with self.assertRaises(Refused):
                store.report("game", data)
        with self.assertRaises(Refused):
            store.report("other", note())
        self.assertEqual(rows(), before)

    def test_backups(self):
        """AC-10: one a day, 14 kept, and one can be put back."""
        store = self.store()
        store.report("game", stage("building", t(1), next="Before"))
        first = date(2026, 12, 1)
        for day in range(15):
            store.back_up((first + timedelta(days=day)).isoformat())
        store.back_up("2026-12-15")  # a second time that day
        store.report("game", stage("building", t(2), next="After"))
        kept = sorted(os.listdir(store.backups))
        self.assertEqual((len(kept), kept[0], kept[-1]), (14, "work-2026-12-02.db", "work-2026-12-15.db"))
        store.close()
        shutil.copy(os.path.join(store.backups, kept[-1]), store.path)
        again = Store(store.home)
        self.addCleanup(again.close)
        self.assertEqual(self.now(again), ("building", None, "Before", None, None, t(1)))

    def test_a_newer_or_damaged_file_is_not_opened(self):
        store = self.store()
        store.db.execute("PRAGMA user_version = 99")
        store.close()
        with self.assertRaises(CantOpen) as caught:
            Store(store.home)
        self.assertIn("newer dashboard", str(caught.exception))

    def test_the_plan(self):
        store = self.store()
        epics = [{"id": "e", "title": "Epic", "page": None, "features": [{"slug": s, "title": s.title(), "summary": "x"} for s in ("demo", "last")]}]
        store.set_roadmap("game", epics)
        store.report("game", stage("building", t(1), title="Another name"))
        self.assertEqual([(f["slug"], f["title"], f["stage"]) for f in store.roadmap("game")["epics"][0]["features"]],
                         [("demo", "Demo", "building"), ("last", "Last", "planned")])
        store.set_roadmap("game", [{"id": "new", "title": "New", "page": None, "features": epics[0]["features"][1:]}])
        plan = store.roadmap("game")
        self.assertEqual(([e["key"] for e in plan["epics"]], [f["slug"] for f in plan["other"]]), (["new"], ["demo"]))

    def test_done(self):
        store = self.store()
        store.report("game", stage("ready-for-review", t(10), blocked="Waiting"))
        merged = st.seconds(t(20))
        finish = lambda *times, on_main=(): store.finish("game", "demo", set(on_main), lambda: times)  # noqa: E731
        self.assertTrue(finish(st.seconds(t(5)), merged))
        self.assertFalse(finish(merged))
        self.assertEqual(self.now(store), ("done", 6, None, None, None, t(20)))
        store.report("game", stage("building", t(30)))
        store.report("game", stage("building", t(31), blocked="Which art?"))
        self.assertFalse(finish(merged), "git doesn't show the new round yet")
        self.assertEqual((self.now(store)[0], self.now(store)[4]), ("building", "Which art?"))
        self.assertTrue(finish(merged, st.seconds(t(40))))
        self.assertEqual(self.now(store), ("done", 6, None, None, None, t(40)))
        # The computer that merged it had a clock that was ahead.
        store.report("game", stage("ready-for-review", t(50)))
        self.assertTrue(finish(merged, st.seconds(t(45)), on_main=[("ready-for-review", t(50))]))
        self.assertFalse(finish(merged, on_main=[("ready-for-review", t(50))]))
        self.assertEqual((self.now(store)[0], self.now(store)[5]), ("done", t(50)))

    def test_a_command_after_the_merge(self):
        """It starts no new round, so the feature is still done."""
        store = self.store()
        store.report("game", stage("ready-for-review", t(1)))
        finish = lambda: store.finish("game", "demo", {("ready-for-review", t(1))}, lambda: [st.seconds(t(5))])  # noqa: E731
        finish()
        store.report("game", stage("ready-for-review", t(9), next="Tidy up", blocked="Why?"))
        self.assertTrue(finish())
        self.assertFalse(finish())
        self.assertEqual(self.now(store), ("done", 6, None, None, None, t(9)))
        # A new round that is already published again, and that git doesn't show.
        store.report("game", stage("building", t(20)))
        store.report("game", stage("ready-for-review", t(30)))
        self.assertFalse(finish())

    def test_a_locked_database_does_not_hold_up_the_page(self):
        store = self.store()
        work = Work(store.home, "game", "Game")
        self.addCleanup(work.close)
        store.db.execute("BEGIN EXCLUSIVE")
        begun = time.monotonic()
        copies = [(f"demo-{i}", st.parse_progress(progress(f"demo-{i}"), f"demo-{i}")[0]) for i in range(8)]
        work.files(copies)
        work.done({slug: None for slug, _ in copies}, lambda slug: [])
        self.assertLess(time.monotonic() - begun, 5)
        self.assertIn("locked", work.error)
        store.db.execute("ROLLBACK")
        work.files(copies)
        self.assertEqual((work.error, len(store.stages("game"))), (None, 8))

    def test_a_note_does_not_rename(self):
        store = self.store()
        store.report("game", stage("building", t(1), title="Real name"))
        store.report("game", note(title="Demo"))
        self.assertEqual(store.feature("game", "demo")["title"], "Real name")

    def test_half_a_character(self):
        store = self.store()
        with self.assertRaises(Refused):
            store.report("game", note(message="\ud800"))
        work = Work(store.home, "game", "Game")
        self.addCleanup(work.close)
        odd = st.parse_progress(progress("odd", title="\ud800"), "odd")[0]
        good = st.parse_progress(progress("good"), "good")[0]
        work.files([("odd", odd), ("good", good)])
        self.assertEqual((work.error, store.feature("game", "good")["stage"]), (None, "building"))


class ReportCommandTests(unittest.TestCase):
    def updates(self, fx, slug="demo"):
        status, body = fx.get(f"/api/v1/projects/game/features/{slug}")
        return body["updates"] if status == 200 else []

    def test_mistakes_with_the_dashboard_on_and_off(self):
        """AC-04"""
        fx = StatusFixture(self)
        fx.write("shot.png", "not a picture")
        for i in range(5):
            with open(os.path.join(fx.root, f"{i}.png"), "wb") as f:
                f.write(PNG + bytes([i]))
        five = [a for i in range(5) for a in ("--picture", os.path.join(fx.root, f"{i}.png"))]

        def rows():
            db = sqlite3.connect(os.path.join(fx.work_home, "work.db"))
            try:
                return [db.execute(f"SELECT COUNT(*) FROM {n}").fetchone()[0] for n in ("features", "updates", "attachments")]
            finally:
                db.close()
        fx.builds()
        for state in ("on", "off"):
            before = rows()
            for args, says in {("dmeo", "--note", "x"): 'no feature "dmeo" in Game. Did you mean "demo"?', ("demo", "--note", "x" * 1001): "1000",
                               ("demo", "--note", "x", "--picture", os.path.join(fx.root, "shot.png")): "not a PNG",
                               ("demo", "--note", "x", *five): "up to 4", ("demo",): "--note",
                               ("demo", "--note", "x", "--caption", "y"): "more captions"}.items():
                code, out = run("report.py", fx.root, *args)
                self.assertEqual(code, 1, out)
                self.assertIn("Not saved:", out)
                self.assertIn(says, out)
            self.assertEqual((rows(), [n for n in os.listdir(os.path.join(fx.work_home, "outbox")) if n.endswith(".json")]), (before, []), state)
            if state == "on":
                fx.stop()

    def test_the_dashboard_is_off(self):
        """AC-05: both commands succeed, and each report is stored once."""
        fx = StatusFixture(self)
        fx.stop()
        code, out = run("feature.py", fx.root, "fresh", "building", "--title", "Fresh", "--session", "One")
        self.assertEqual(code, 0, out)
        self.assertIn("Saved for later", out)
        for args in (("report.py", "fresh", "--note", "First"), ("feature.py", "fresh", "--gate", "1"), ("feature.py", "fresh", "--gate", "2")):
            code, out = run(args[0], fx.root, *args[1:])
            self.assertEqual((code, "Saved for later" in out), (0, True), out)
        outbox = os.path.join(fx.work_home, "outbox")
        waiting = sorted(n for n in os.listdir(outbox) if n.endswith(".json"))
        self.assertEqual(len(waiting), 4)
        # The two gate changes in one second, and a wrong report between them.
        same = None
        for name in waiting[2:]:
            with open(os.path.join(outbox, name), encoding="utf-8") as f:
                data = json.load(f)
            same = same or data["report"]["created_at"]
            data["report"]["created_at"] = same
            with open(os.path.join(outbox, name), "w", encoding="utf-8") as f:
                json.dump(data, f)
        with open(os.path.join(outbox, waiting[2][:-5] + "x.json"), "w") as f:
            f.write('{"project": "game", "report": {"kind": "bad"}}')
        fx.start()
        found = self.updates(fx, "fresh")
        self.assertEqual([u["message"] for u in found if u["kind"] == "note"], ["First"])
        self.assertEqual([u["gates_passed"] for u in reversed(found) if u["kind"] == "stage"], [0, 1, 2])
        feature = fx.get("/api/v1/projects/game/features/fresh")[1]
        self.assertEqual((feature["title"], feature["gates_passed"]), ("Fresh", 2))
        self.assertEqual([n for n in os.listdir(outbox) if n.endswith(".json")], [])
        refused = os.listdir(os.path.join(outbox, "refused"))
        self.assertEqual((len(refused), fx.builds()["work"]["refused"]), (1, 1))
        with open(os.path.join(outbox, "refused", refused[0]), encoding="utf-8") as f:
            self.assertIn("key must", json.load(f)["error"])

    def test_stored_but_never_answered(self):
        """AC-05: the report is also saved for later, and still stored once."""
        fx = StatusFixture(self)

        class Silent(BaseHTTPRequestHandler):
            def do_GET(self):
                body = json.dumps(fx.get(self.path)[1]).encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                fx.post(self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                time.sleep(client.SECONDS + 1)

            def log_message(self, *_):
                pass
        silent = HTTPServer(("127.0.0.1", 0), Silent)
        threading.Thread(target=silent.serve_forever, daemon=True).start()
        self.addCleanup(silent.server_close)
        self.addCleanup(silent.shutdown)
        client.write_file(os.path.join(fx.work_home, "server.json"), json.dumps({"port": silent.server_port}).encode())
        code, out = run("report.py", fx.root, "demo", "--note", "Once")
        self.assertEqual((code, "Saved for later" in out), (0, True), out)
        self.assertEqual(len(self.updates(fx)), 1)
        fx.refresh()
        self.assertEqual([u["message"] for u in self.updates(fx)], ["Once"])
        self.assertEqual([n for n in os.listdir(os.path.join(fx.work_home, "outbox")) if n.endswith(".json")], [])

    def test_another_program_on_the_port(self):
        """AC-05: only an answer about the report counts as a refusal."""
        fx = StatusFixture(self)
        outbox = os.path.join(fx.work_home, "outbox")
        # Its first background refresh could still be going, and would take in the reports this test counts.
        fx.stop()
        fx.start(poll=False)

        class Other(BaseHTTPRequestHandler):
            token, code = b"{}", 404

            def do_GET(self):
                self.answer(200 if self.token != b"{}" else 400, self.token)

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.answer(self.code, b'{"error": "no such route"}')

            def answer(self, code, body):
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass
        other = HTTPServer(("127.0.0.1", 0), Other)
        threading.Thread(target=other.serve_forever, daemon=True).start()
        self.addCleanup(other.server_close)
        self.addCleanup(other.shutdown)
        client.write_file(os.path.join(fx.work_home, "server.json"), json.dumps({"port": other.server_port}).encode())
        for i, token in enumerate((b"{}", b"not json", b'{"token": "x"}'), 1):
            Other.token = token
            code, out = run("report.py", fx.root, "demo", "--note", f"Note {i}")
            self.assertEqual((code, "Saved for later" in out), (0, True), out)
            self.assertEqual(len([n for n in os.listdir(outbox) if n.endswith(".json")]), i)
        # One for a project this dashboard doesn't have stays, and holds up nothing.
        client.write_file(os.path.join(outbox, "0-other.json"), json.dumps({"project": "other", "report": note()}).encode())
        fx.refresh()
        self.assertEqual({u["message"] for u in self.updates(fx)}, {"Note 1", "Note 2", "Note 3"})
        self.assertEqual([n for n in os.listdir(outbox) if n.endswith(".json")], ["0-other.json"])

    def test_a_project_without_git(self):
        """AC-09"""
        folder = tempfile.mkdtemp(prefix="work-test-")
        self.addCleanup(shutil.rmtree, folder, True)
        root = os.path.join(folder, "plain")
        for rel, text in {"docs/roadmap.json": json.dumps(ROADMAP),
                          "tools/review.config.json": json.dumps({"projectName": "Plain", "projectKey": "plain", "reviewHome": "../review", "pollSeconds": 1}),
                          "docs/features/last/progress.json": progress("last", stage="approved")}.items():
            os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
            with open(os.path.join(root, rel), "w") as f:
                f.write(text)
        with open(os.path.join(root, "shot.png"), "wb") as f:
            f.write(PNG)
        os.environ["AGENT_WORK_HOME"] = os.path.join(folder, "agent-work")
        port = free_port()
        httpd, service = docs_server.make_server(root, port, "tools/review.config.json", poll=False)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        self.addCleanup(service.stop)
        service.refresh()
        for script, *args in (("feature.py", "demo", "building", "--session", "One"), ("feature.py", "demo", "--blocked", "Which art?"),
                              ("report.py", "demo", "--note", "Here", "--picture", os.path.join(root, "shot.png"))):
            code, out = run(script, root, *args)
            self.assertEqual((code, "Reported" in out), (0, True), out)
        plan = client.ask("/api/v1/projects/plain/roadmap")
        self.assertEqual([(f["slug"], f["stage"], f["blocked_reason"]) for f in plan["epics"][0]["features"]],
                         [("first", "planned", None), ("demo", "building", "Which art?"), ("last", "approved", None)])
        updates = client.ask("/api/v1/projects/plain/features/demo")["updates"]
        self.assertEqual([(u["kind"], u["branch"], u["commit_id"], len(u["pictures"])) for u in updates],
                         [("note", None, None, 1), ("stage", None, None, 0), ("stage", None, None, 0)])


class ShowTests(unittest.TestCase):
    """feature.py with only a name."""

    def test_showing_changes_nothing(self):
        fx = StatusFixture(self)
        nowhere = os.path.join(fx.work_home, "none")  # like a cloud computer
        outbox = os.path.join(fx.work_home, "outbox")
        with open(os.path.join(fx.root, "shot.png"), "wb") as f:
            f.write(PNG)
        fx.builds()
        for args, env in ((("building", "--gate", "1", "--next", "Test it", "--session", "One"), {}),
                          (("--blocked", "Which art?"), {"AGENT_WORK_HOME": nowhere})):
            code, out = run("feature.py", fx.root, "demo", *args, **env)
            self.assertEqual(code, 0, out)
        self.assertEqual(run("feature.py", fx.root, "demo", "--blocked", "Which sound?")[0], 0)
        for i in range(4):
            self.assertEqual(run("report.py", fx.root, "demo", "--note", f"Note {i}")[0], 0)
        code, out = run("report.py", fx.root, "demo", "--note", "Look here", "--picture", os.path.join(fx.root, "shot.png"),
                        "--caption", "The door")
        self.assertEqual(code, 0, out)

        def everything():
            files = {}
            for folder, _, names in [*os.walk(fx.root), *os.walk(outbox)]:
                for name in names:
                    with open(os.path.join(folder, name), "rb") as f:
                        files[os.path.join(folder, name)] = f.read()
            db = sqlite3.connect(os.path.join(fx.work_home, "work.db"))
            try:
                return files, list(db.iterdump())
            finally:
                db.close()

        def show(slug, **env):
            before = everything()
            code, out = run("feature.py", fx.root, slug, **env)
            self.assertEqual(everything(), before, out)
            return code, out

        code, out = show("demo")
        self.assertEqual(code, 0, out)
        for says in ("Building", "gate 2 of 6", "Blocked: Which sound?", "Next: Test it", "Look here", "One  note", "Note 0"):
            self.assertIn(says, out)
        picture = os.listdir(os.path.join(fx.work_home, "pictures"))[0]
        self.assertIn(f"Picture: {os.path.join(fx.work_home, 'pictures', picture)}  The door", out)
        self.assertLess(out.index("Look here"), out.index("Note 3"), "newest first")
        self.assertNotIn("dashboard", out)
        self.assertEqual(sum(line.startswith("  2") for line in out.splitlines()), 5, out)

        code, out = show("first")
        self.assertEqual((code, out.startswith("Planned")), (0, True), out)
        code, out = show("dmeo")
        self.assertEqual(code, 1, out)
        self.assertIn('no feature "dmeo" in Game. Did you mean "demo"?', out)

        fx.stop()
        for env, told in (({}, True), ({"AGENT_WORK_HOME": nowhere}, False)):
            code, out = show("demo", **env)
            self.assertEqual(code, 0, out)
            for says in ("gate 2 of 6", "Next: Test it", "One  Building", "    Blocked: Which art?"):
                self.assertIn(says, out)
            self.assertNotIn("Look here", out)
            self.assertEqual("notes and blocks on this PC are not shown" in out, told, out)
            self.assertEqual("dashboard" in out, told, out)
        self.assertFalse(os.path.exists(nowhere))


class ReadInTests(unittest.TestCase):
    def test_blocks_here_and_in_the_cloud(self):
        """AC-06"""
        fx = StatusFixture(self)
        git(fx.root, "checkout", "-q", "-b", "feature/demo")
        run("feature.py", fx.root, "demo", "building", "--session", "One")
        fx.write("code.txt", "x")
        fx.commit("Build")
        code, out = run("feature.py", fx.root, "demo", "--blocked", "Needs art")
        self.assertEqual(code, 0, out)
        self.assertIn("Blocks are kept there, not in progress.json", out)
        with open(os.path.join(fx.root, "docs", "features", "demo", "progress.json"), encoding="utf-8") as f:
            self.assertNotIn("Needs art", f.read())
        # Much newer work than its status, which would be marked as out of date if it weren't blocked.
        late = time.time() + 7200
        fx.write("more.txt", "x")
        os.utime(os.path.join(fx.root, "more.txt"), (late, late))
        shown = fx.row("demo")["shown"]
        self.assertEqual((shown["blocked"], shown["stale"], fx.entry("demo")["shown"]["blocked"]), ("Needs art", False, "Needs art"))
        self.assertIn("Blocked: Needs art", run("feature.py", fx.root)[1])
        run("feature.py", fx.root, "demo", "building")
        self.assertIsNone(fx.row("demo")["shown"]["blocked"])

        # The cloud has no work folder, so the block goes in the file and through git.
        cloud = {"AGENT_WORK_HOME": os.path.join(fx.dir, "nowhere")}
        git(fx.agent, "checkout", "-q", "-b", "feature/last")
        for args, expected in ((("building", "--session", "Cloud"), None), (("--blocked", "Which sound?"), "Which sound?"), (("building",), None)):
            code, out = run("feature.py", fx.agent, "last", *args, **cloud)
            self.assertEqual((code, "Reported" in out), (0, False), out)
            fx.commit("Status", fx.agent)
            git(fx.agent, "push", "-q", "origin", "feature/last")
            fx.refresh()
            self.assertEqual(fx.row("last")["shown"]["blocked"], expected)
            self.assertEqual(fx.get("/api/v1/projects/game/features/last")[1]["blocked_reason"], expected)
            time.sleep(1.1)  # the times are in whole seconds
        self.assertIn("no dashboard", run("report.py", fx.agent, "last", "--note", "x", **cloud)[1])
        fx.stop()
        self.assertIn("The dashboard is off, so blocks", run("feature.py", fx.root)[1])

    def test_the_real_files_are_read_once(self):
        """AC-07: this repository's own roadmap and status files."""
        folder = tempfile.mkdtemp(prefix="work-test-")
        self.addCleanup(shutil.rmtree, folder, True)
        root = os.path.dirname(TOOLS)
        counts = []
        for _ in range(2):
            work = Work(folder, "game", "Game")  # a new one each time, which has read nothing yet
            self.addCleanup(work.close)
            work.folder(root)
            self.assertIsNone(work.error)
            counts.append(work.store.db.execute("SELECT (SELECT COUNT(*) FROM updates), (SELECT COUNT(*) FROM features), "
                                                "(SELECT COUNT(*) FROM sessions)").fetchone()[:])
        self.assertEqual(*counts)
        with open(os.path.join(root, "docs", "roadmap.json"), encoding="utf-8") as f:
            epics = st.parse_roadmap(f.read())[0]
        plan = work.store.roadmap("game")
        self.assertEqual([(e["key"], [f["slug"] for f in e["features"]]) for e in plan["epics"]],
                         [(e["id"], [f["slug"] for f in e["features"]]) for e in epics])
        base, read = os.path.join(root, "docs", "features"), 0
        for slug in os.listdir(base):
            path = os.path.join(base, slug, "progress.json")
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as f:
                    p = st.parse_progress(f.read(), slug)[0]
                f = work.store.feature("game", slug)
                self.assertEqual((f["stage"], f["gates_passed"], f["next_step"], f["reason"]), (p["stage"], p["gatesPassed"], p["next"], p["reason"]), slug)
                read += 1
        self.assertGreater(read, 5)

    def test_git_and_two_folders(self):
        """AC-07: the stage Builds shows, a merge's time, and two folders with different status files."""
        fx = StatusFixture(self)
        old = [{"stage": "designing", "at": t(1), "session": "One"}, {"stage": "building", "at": t(2), "session": "One", "blocked": "Why?"}]
        fx.feature("demo", stage="building", updated=t(3), history=old, gatesPassed=2, next="Test it")
        tree = os.path.join(fx.dir, "tree")
        git(fx.root, "worktree", "add", "-q", "--detach", tree, "feature/demo")
        fx.write("docs/features/demo/progress.json", progress("demo", stage="building", updated=t(6), history=old, gatesPassed=3), tree)
        fx.write("docs/features/idea/progress.json", progress("idea", stage="parked", reason="Later", updated=t(4), gatesPassed=0, next=None), tree)
        fx.builds()
        demo = fx.get("/api/v1/projects/game/features/demo")[1]
        self.assertEqual([(u["stage"], u["created_at"]) for u in reversed(demo["updates"])],
                         [("designing", t(1)), ("building", t(2)), ("building", t(3)), ("building", t(6))])
        self.assertEqual((demo["blocked_reason"], demo["gates_passed"]), ("Why?", 3), "neither file says the block is over")
        idea = fx.get("/api/v1/projects/game/features/idea")[1]
        self.assertEqual((idea["stage"], idea["reason"], fx.row("idea")["shown"]["stage"]), ("parked", "Later", "parked"))
        fx.write("docs/features/demo/progress.json", progress("demo", stage="ready-for-review", updated=t(9), gatesPassed=5))
        git(fx.root, "worktree", "remove", "--force", tree)  # its work was never finished, so the feature would not be done
        fx.publish("demo")
        fx.merge("demo")
        fx.builds()
        merged = int(git(fx.agent, "log", "-1", "--format=%ct"))
        demo = fx.get("/api/v1/projects/game/features/demo")[1]
        self.assertEqual((demo["stage"], demo["blocked_reason"], st.seconds(demo["changed_at"])), ("done", None, merged))
        count = len(demo["updates"])
        fx.refresh()
        self.assertEqual(len(fx.get("/api/v1/projects/game/features/demo")[1]["updates"]), count)

    def test_a_new_round_git_does_not_show(self):
        """The new round is in a folder the dashboard doesn't look in, so git still says the feature is done."""
        fx = StatusFixture(self)
        fx.feature("demo", stage="ready-for-review", updated=t(9), gatesPassed=5)
        fx.publish("demo")
        fx.merge("demo")
        self.assertEqual(fx.row("demo")["shown"]["stage"], "done")
        time.sleep(1.1)
        for args in (("demo", "building", "--session", "Two"), ("demo", "--blocked", "Which art?")):
            code, out = run("feature.py", fx.agent, *args)
            self.assertEqual((code, "Reported to the dashboard" in out), (0, True), out)
        for _ in range(2):
            fx.refresh()
            demo = fx.get("/api/v1/projects/game/features/demo")[1]
            self.assertEqual((demo["stage"], demo["blocked_reason"]), ("building", "Which art?"))

    def test_the_real_statuses(self):
        """AC-07: the database says what Builds shows for this repository, and when each feature was merged."""
        root = os.path.dirname(TOOLS)
        if not os.path.exists(os.path.join(root, ".git")):
            self.skipTest("needs git")
        folder = tempfile.mkdtemp(prefix="work-test-")
        self.addCleanup(shutil.rmtree, folder, True)
        config = Config.load(root, os.path.join(root, "tools", "review.config.json"))
        config.clone_dir = root
        # The records as this branch holds them, so they count before it is merged.
        config.remote, config.main_branch = "none", git(root, "rev-parse", "--abbrev-ref", "HEAD")
        git_here = HereGit(config)
        features = Features(config, git_here, LocalFeatures(config))
        work = Work(folder, "game", "Game")
        self.addCleanup(work.close)
        features.files = work.files
        rows, _ = features.rows([])
        on_main, sha = features.on_main(), git_here.main_sha()
        done = {r["slug"]: on_main[r["slug"]]["progress"] for r in rows if r["shown"] and r["shown"]["stage"] == "done"}
        work.done(done, lambda slug: git_here.merge_times(sha, f"docs/features/{slug}"))
        self.assertIsNone(work.error)
        compared = 0
        for row in rows:
            shown = row["shown"]
            if row["id"] != row["slug"] or not shown or shown["guess"] or shown["fromGit"]:
                continue
            f = work.store.feature("game", row["slug"])
            self.assertEqual(f["stage"], shown["stage"], row["slug"])
            compared += 1
            if shown["stage"] == "done":
                times = {utc(x) for x in git_here.merge_times(sha, f"docs/features/{row['slug']}")}
                self.assertIn(f["changed_at"], times, row["slug"])
                self.assertIsNone(f["blocked_reason"], row["slug"])
        self.assertGreater(compared, 5)

    def test_what_a_file_says_about_a_block(self):
        read = lambda **f: entries(st.parse_progress(progress("demo", updated=t(3), **f), "demo")[0])  # noqa: E731
        history = [{"stage": "building", "at": t(1), "session": "S"}]
        self.assertEqual([e["blocked"] for e in read(history=history)], ["", None], "cleared then, and not mentioned now")
        self.assertEqual([e["blocked"] for e in read(blocked="Why")], ["Why"])


class ReportedFolderTests(unittest.TestCase):
    """Builds also looks in the folders that agents on this computer report from."""

    def clone(self, fx, name, slug, at=None):
        """A separate clone with a feature that is only there: a commit on its own branch, not pushed."""
        folder = at or os.path.join(fx.dir, name)
        git(fx.dir, "clone", "-q", fx.remote, folder)
        git(folder, "checkout", "-q", "-b", f"feature/{slug}")
        fx.write(f"docs/features/{slug}/progress.json", progress(slug), folder)
        fx.commit(f"Start {slug}", folder)
        return folder

    def tell(self, fx, folder, host=None, project="game"):
        fx.service.work.store.report(project, stage("building", t(1), feature="told", folder=folder,
                                                    host=host or platform.node()))

    def rows(self, fx):
        body = fx.builds()
        self.assertEqual(body["localErrors"], [])
        return sorted((r["id"], r["group"]) for r in body["rows"])

    def test_a_feature_in_another_clone_shows_after_its_report(self):
        fx = LocalFixture(self)
        folder = self.clone(fx, "Other-Clone", "solo")
        self.assertEqual(self.rows(fx), [])
        # The real command, while the server is running.
        fx.write("tools/review.config.json", json.dumps({"projectKey": "game"}), folder)
        code, out = run("feature.py", folder, "solo", "building", "--gate", "1", "--session", "Other")
        self.assertIn("Reported to the dashboard", out)
        self.assertEqual(self.rows(fx), [("solo", "in-progress")])
        local = fx.row("solo")["local"]
        # The database keeps the path in lower case. The page shows it as it really is.
        self.assertEqual((local["folder"], local["branch"]), (os.path.realpath(folder), "feature/solo"))
        self.assertEqual(fx.get("/api/review/local/solo")[1]["folder"], os.path.realpath(folder))

    def test_reports_that_add_nothing(self):
        fx = LocalFixture(self)
        # Each of the first three would add a row if its folder were looked in.
        self.tell(fx, self.clone(fx, "elsewhere", "elsewhere"), host="another-computer")
        fx.service.work.store.add_project("other", "Other")
        self.tell(fx, self.clone(fx, "theirs", "theirs"), project="other")
        self.tell(fx, self.clone(fx, None, "dashboards", at=os.path.join(fx.home, "session")))
        self.tell(fx, os.path.join(fx.dir, "gone"))
        plain = os.path.join(fx.dir, "plain")
        fx.write("docs/features/plain/brief.md", "# Plain", plain)
        self.tell(fx, plain)
        clone = self.clone(fx, "deep", "deep")
        self.tell(fx, os.path.join(clone, "docs", "features"))  # a folder inside a repo is not a repo's folder
        broken = os.path.join(fx.dir, "empty-git")
        os.makedirs(os.path.join(broken, ".git"))
        self.tell(fx, broken)
        # A network share isn't looked in: one that can't be reached would hold up every refresh. This path to a real
        # clone starts as a share's does.
        if os.name == "nt":
            self.tell(fx, "\\\\?\\" + os.path.realpath(self.clone(fx, "shared", "shared")))
        self.assertEqual(self.rows(fx), [])

    def test_a_repo_reported_again_is_scanned_once(self):
        fx = LocalFixture(self)
        fx.feature("demo")
        tree = os.path.join(fx.dir, "Tree")
        git(fx.root, "worktree", "add", "-q", "-b", "feature/other", tree, "main")
        fx.write("docs/features/other/progress.json", progress("other"), tree)
        clone = self.clone(fx, "clone", "solo")
        second = os.path.join(fx.dir, "clone-tree")
        git(clone, "worktree", "add", "-q", "-b", "feature/more", second, "main")
        fx.write("docs/features/more/progress.json", progress("more"), second)
        folders = [fx.root, tree, os.path.join(fx.root, "docs"), second, clone]
        if os.name == "nt":
            link = os.path.join(fx.dir, "link")
            subprocess.run(["cmd", "/c", "mklink", "/J", link, fx.root], check=True, capture_output=True)
            self.addCleanup(os.rmdir, link)
            folders.append(link)
        for folder in folders:
            self.tell(fx, folder)
        # One scan lists each repo's worktrees once: the main folder's and the clone's. The poller's scans don't count.
        real, listed, me = fx.service.local._worktrees, [], threading.get_ident()

        def listing(folder):
            if threading.get_ident() == me:
                listed.append(folder)
            return real(folder)
        with mock.patch.object(fx.service.local, "_worktrees", listing):
            fx.service.features.on_this_pc()
        self.assertEqual(len(listed), 2, listed)
        self.assertEqual(self.rows(fx), [(slug, "in-progress") for slug in ("demo", "more", "other", "solo")])
        for slug in ("demo", "more", "other", "solo"):
            self.assertEqual(fx.get(f"/api/review/local/{slug}")[1]["alsoIn"], [], slug)

    def test_without_the_database_the_listed_folders_still_show(self):
        fx = LocalFixture(self)
        fx.feature("demo")
        self.tell(fx, self.clone(fx, "clone", "solo"))
        with mock.patch.object(Store, "folders", side_effect=sqlite3.OperationalError("database is locked")):
            self.assertEqual(self.rows(fx), [("demo", "in-progress")])
        self.assertEqual(self.rows(fx), [("demo", "in-progress"), ("solo", "in-progress")])

    def test_a_reported_repo_that_cannot_be_read_is_an_error(self):
        fx = LocalFixture(self)
        clone = self.clone(fx, "clone", "solo")
        self.tell(fx, clone)
        with open(os.path.join(clone, ".git", "config"), "a") as f:
            f.write("[broken\n")
        body = fx.builds()
        self.assertEqual([os.path.normcase(e["folder"]) for e in body["localErrors"]], [os.path.normcase(clone)])

    def test_a_reported_path_that_cannot_be_resolved_is_left_out(self):
        fx = LocalFixture(self)
        bad = self.clone(fx, "bad", "bad")
        self.tell(fx, bad)
        self.tell(fx, self.clone(fx, "clone", "solo"))
        real = os.path.realpath

        def failing(path, **kwargs):
            if os.path.normcase(path) == os.path.normcase(bad):
                raise OSError(1326, "The user name or password is incorrect")
            return real(path, **kwargs)
        with mock.patch("os.path.realpath", failing):
            self.assertEqual(self.rows(fx), [("solo", "in-progress")])

    def test_a_diverged_clone_does_not_hide_the_folder_with_the_published_commit(self):
        fx = LocalFixture(self)
        clone = self.clone(fx, "clone", "solo")
        fx.write(".gitignore", "TestResults/\n", clone)
        fx.write("docs/features/solo/review.json", json.dumps(manifest("solo")), clone)
        fx.write("docs/features/solo/acceptance.html", "<!doctype html><title>Acceptance</title>", clone)
        fx.commit("Publish solo", clone)
        git(clone, "push", "-q", "origin", "feature/solo:review/solo")
        # Another clone's branch of the same name: other work, committed later, with its own tests and an edit.
        with mock.patch.dict(os.environ, {"GIT_COMMITTER_DATE": "2030-01-01T00:00:00Z"}):
            other = self.clone(fx, "other", "solo")
            fx.write("docs/features/solo/review.json", json.dumps(manifest("solo", acceptanceTests=["other_route"])), other)
            fx.commit("Other work", other)
        fx.write("extra.txt", "x", other)
        fx.refresh()
        self.tell(fx, clone)
        self.tell(fx, other)
        self.assertEqual(fx.get("/api/review/local/solo")[1]["folder"], os.path.realpath(other), "the row shows the newest")
        here = fx.branch("solo")["here"]
        self.assertEqual((here["folder"], here["newer"], here["uncommitted"], here["acceptanceTests"]),
                         (os.path.realpath(clone), 0, 0, ["demo_route"]))
        self.assertEqual(fx.post("/api/review/branches/solo/run-here", {"suite": "acceptance"})[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        self.assertEqual([c["args"][0] for c in fx.calls() if os.path.samefile(c["cwd"], clone)], ["import", "build", "named"])
        result = fx.branch("solo")["hereResults"]["acceptance"]
        self.assertEqual((result["folder"], result["newer"], result["uncommitted"]), (os.path.realpath(clone), 0, 0))

    def test_run_here_does_not_move_on_from_the_folder_the_page_named(self):
        fx = LocalFixture(self)
        clone = self.clone(fx, "clone", "solo")
        fx.write("docs/features/solo/review.json", json.dumps(manifest("solo")), clone)
        fx.commit("Publish solo", clone)
        git(clone, "push", "-q", "origin", "feature/solo:review/solo")
        # A second folder that qualifies just as well.
        second = os.path.join(fx.dir, "second")
        git(fx.dir, "clone", "-q", clone, second)
        fx.refresh()
        self.tell(fx, clone)
        self.tell(fx, second)
        fx.service.local.cache_seconds, fx.service.local._scanned = 60, None
        shown = fx.branch("solo")["here"]["folder"]
        git(shown, "checkout", "-q", "-b", "elsewhere")
        self.assertEqual(fx.post("/api/review/branches/solo/run-here", {"suite": "acceptance"})[0], 409)
        self.assertEqual(fx.calls(), [c for c in fx.calls() if c["args"][0] not in ("import", "build", "named")])

    def test_a_published_feature_plays_from_the_clone_that_reported_it(self):
        os.environ["STUB_GAME_SECONDS"] = "30"
        self.addCleanup(os.environ.pop, "STUB_GAME_SECONDS", None)
        fx = LocalFixture(self)
        clone = self.clone(fx, "clone", "solo")
        fx.write(".gitignore", "TestResults/\n", clone)
        fx.write("docs/features/solo/review.json", json.dumps(manifest("solo")), clone)
        fx.write("docs/features/solo/acceptance.html", "<!doctype html><title>Acceptance</title>", clone)
        fx.commit("Publish solo", clone)
        git(clone, "push", "-q", "origin", "feature/solo:review/solo")
        fx.refresh()
        self.assertIsNone(fx.branch("solo")["here"])
        self.tell(fx, clone)
        here = fx.branch("solo")["here"]
        self.assertEqual((here["folder"], here["newer"], here["uncommitted"]), (os.path.realpath(clone), 0, 0))
        self.assertEqual(fx.post("/api/review/branches/solo/run-here", {"suite": "acceptance"})[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        calls = [c["args"][0] for c in fx.calls() if os.path.samefile(c["cwd"], clone)]
        self.assertEqual(calls, ["import", "build", "named"])
        self.assertEqual(fx.branch("solo")["hereResults"]["acceptance"]["folder"], os.path.realpath(clone))
        self.assertEqual(fx.post("/api/review/branches/solo/play-here", {"mode": "demo"})[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        self.assertTrue(fx.branch("solo")["gameRunning"])
        proc = fx.service.games.procs["solo"]
        proc.kill()
        proc.wait()


class WorkEndToEndTests(unittest.TestCase):
    def test_a_feature_from_planned_to_done(self):
        """AC-01, with the real commands against the real server."""
        fx = StatusFixture(self)

        def command(script, *args):
            code, out = run(script, fx.root, *args)
            self.assertEqual(code, 0, out)
            return out

        def feature():
            return fx.get("/api/v1/projects/game/features/demo")[1]
        fx.builds()
        plan = fx.get("/api/v1/projects/game/roadmap")[1]
        self.assertEqual([(e["key"], [(f["slug"], f["stage"]) for f in e["features"]]) for e in plan["epics"]],
                         [("epic", [("first", "planned"), ("demo", "planned"), ("last", "planned")])])

        git(fx.root, "checkout", "-q", "-b", "feature/demo")
        self.assertIn("Reported to the dashboard", command("feature.py", "demo", "designing", "--session", "Demo session"))
        fx.builds()  # reads the file in, which must add nothing
        time.sleep(1.1)
        command("feature.py", "demo", "building", "--gate", "1", "--session", "Demo session")
        fx.builds()
        found = feature()
        self.assertEqual([u["stage"] for u in found["updates"]], ["building", "designing"])
        head = git(fx.root, "rev-parse", "HEAD")
        for u in found["updates"]:
            self.assertEqual((u["session"], u["claude_session_id"], u["branch"], u["commit_id"]), ("Demo session", SESSION_ID, "feature/demo", head))
            self.assertEqual(os.path.normcase(u["folder"]), os.path.normcase(os.path.abspath(fx.root)))

        with open(os.path.join(fx.dir, "shot.png"), "wb") as f:
            f.write(PNG)
        self.assertIn("Reported on The demo: note, 1 picture", command("report.py", "demo", "--note", "It turns – look", "--picture",
                                                                       os.path.join(fx.dir, "shot.png"), "--caption", "Turning"))
        update = feature()["updates"][0]
        self.assertEqual((update["message"], update["pictures"][0]["caption"], update["session"]), ("It turns – look", "Turning", "Demo session"))
        status, body, headers = fx.request("GET", "/api/v1/pictures/" + update["pictures"][0]["file"])
        self.assertEqual((status, body, headers["Content-Type"]), (200, PNG, "image/png"))

        command("feature.py", "demo", "--blocked", "Which sound?")
        self.assertEqual((fx.row("demo")["shown"]["blocked"], fx.entry("demo")["shown"]["blocked"]), ("Which sound?", "Which sound?"))
        with open(os.path.join(fx.root, "docs", "features", "demo", "progress.json"), encoding="utf-8") as f:
            self.assertNotIn("blocked", f.read())

        fx.stop()
        self.assertIn("Saved for later", command("report.py", "demo", "--note", "While it was off"))
        sent = time.time()
        fx.start()
        fx.service.local.cache_seconds = 0
        late = [u for u in feature()["updates"] if u["message"] == "While it was off"]
        self.assertEqual(len(late), 1)
        self.assertLessEqual(st.seconds(late[0]["created_at"]), sent)

        time.sleep(1.1)
        fx.write("docs/features/demo/review.json", json.dumps(manifest("demo")))
        fx.write("docs/features/demo/acceptance.html", "<!doctype html><title>Acceptance</title><h1>Demo</h1>")
        command("feature.py", "demo", "ready-for-review", "--session", "Demo session")
        fx.publish("demo")
        fx.merge("demo")
        self.assertEqual(fx.row("demo")["shown"]["stage"], "done")
        found = feature()
        self.assertEqual((found["stage"], found["blocked_reason"]), ("done", None))
        self.assertEqual([u["stage"] or u["kind"] for u in reversed(found["updates"])],
                         ["designing", "building", "note", "building", "note", "ready-for-review", "done"])

    def test_the_addresses_are_protected(self):
        """AC-08"""
        fx = StatusFixture(self)
        fx.builds()
        path = "/api/v1/projects/game/reports"
        for headers in ({"X-Review-Token": "wrong"}, {"X-Review-Token": ""}, {"Origin": "http://evil.example"}, {"Origin": ""},
                        {"Content-Type": "text/plain"}):
            self.assertIn(fx.post(path, note(), headers)[0], (403, 415), headers)
        self.assertEqual(fx.get("/api/v1/projects/game/features/demo")[1]["updates"], [])
        for reading in ("projects/game/roadmap", "projects/game/features/demo", "pictures/x.png"):
            self.assertEqual(fx.get("/api/v1/" + reading, {"Host": f"evil.example:{fx.port}"})[0], 403)
        with open(os.path.join(fx.work_home, "pictures", "secret.png"), "wb") as f:
            f.write(PNG)
        for name in ("secret.png", "..%2Fwork.db", "..%5Cwork.db", "../work.db", "%2E%2E/server.json", "a" * 64 + ".png", "a" * 64 + ".db", ""):
            self.assertEqual(fx.request("GET", "/api/v1/pictures/" + name)[0], 404, name)
        self.assertEqual(fx.post(path, note(message="x" * 1001))[1], {"error": "message must be up to 1000 characters"})
        self.assertEqual(fx.post(path, note(message="x" * 70000))[0], 413)
        self.assertEqual([fx.get("/api/v1/projects/other/roadmap")[0], fx.get("/api/v1/projects/game/features/nope")[0]], [404, 404])
        self.assertEqual(fx.post(path, note())[0], 201)

    def test_a_damaged_database(self):
        """AC-11"""
        fx = StatusFixture(self)
        fx.feature("demo")
        rows = [(r["id"], r["shown"]["stage"]) for r in fx.builds()["rows"]]
        fx.stop()
        damaged = b"This is not a database. " * 200
        with open(os.path.join(fx.work_home, "work.db"), "wb") as f:
            f.write(damaged)
        fx.start()
        builds = fx.builds()
        self.assertEqual([(r["id"], r["shown"]["stage"]) for r in builds["rows"]], rows)
        self.assertIn("can't be opened", builds["work"]["error"])
        self.assertEqual(fx.get("/api/v1/projects/game/roadmap")[0], 503)
        code, out = run("report.py", fx.root, "demo", "--note", "Waits")
        self.assertEqual((code, "Saved for later" in out), (0, True), out)
        with open(os.path.join(fx.work_home, "work.db"), "rb") as f:
            self.assertEqual(f.read(), damaged)

    def test_a_trial_never_uses_the_real_database(self):
        """AC-12"""
        fx = StatusFixture(self)
        fx.feature("demo")
        fx.stop()
        before = sorted(os.listdir(fx.work_home))
        home = os.environ.pop("AGENT_WORK_HOME")
        normal = client.normal_home
        client.normal_home = lambda: home  # stands for the real one
        self.addCleanup(setattr, client, "normal_home", normal)
        self.addCleanup(os.environ.__setitem__, "AGENT_WORK_HOME", home)
        times = {n: os.path.getmtime(os.path.join(home, n)) for n in before}
        fx.start()
        builds = fx.builds()
        self.assertEqual((builds["work"], [r["id"] for r in builds["rows"]]), (None, ["demo"]))
        self.assertEqual(fx.get("/api/v1/projects/game/roadmap")[0], 503)
        self.assertEqual({n: os.path.getmtime(os.path.join(home, n)) for n in os.listdir(home)}, times)
        self.assertEqual((docs_server.work_home(8000), docs_server.work_home(8010)), (home, None))


class SeveralProjectsTests(unittest.TestCase):
    """Folders of other projects show on the same Builds page, each compared with its own main."""

    def other(self, fx, name="configs", branch="main", at=None):
        """A repo with no commit in common with the dashboard's project."""
        folder = at or os.path.join(fx.dir, name)
        git(fx.dir, "init", "-q", "-b", branch, folder)
        fx.write("README.md", f"{name} {uuid.uuid4()}\n", folder)
        fx.commit("base", folder)
        return folder

    def start(self, fx, folder, slug, merged_into=None, **fields):
        """A feature branch with a commit, left checked out, or merged into a branch that is then checked out."""
        git(folder, "checkout", "-q", "-b", f"feature/{slug}")
        fx.write(f"docs/features/{slug}/brief.md", "# Brief", folder)
        if fields:
            fx.write(f"docs/features/{slug}/progress.json", progress(slug, **fields), folder)
        fx.commit(f"Start {slug}", folder)
        if merged_into:
            git(folder, "checkout", "-q", merged_into)
            git(folder, "merge", "-q", "--no-ff", f"feature/{slug}", "-m", f"Merge {slug}")

    tell = ReportedFolderTests.tell

    def rows(self, fx, errors=()):
        body = fx.builds()
        self.assertEqual([e.get("message", e) for e in body["localErrors"]], list(errors))
        return sorted((r["id"], r["group"], r["project"]) for r in body["rows"])

    def test_a_branch_merged_into_another_projects_main_is_not_listed(self):
        fx = LocalFixture(self)
        configs = self.other(fx)
        self.start(fx, configs, "opus-manages", merged_into="main")
        self.tell(fx, configs)
        self.assertEqual(self.rows(fx), [])

    def test_unfinished_work_of_another_project_is_listed_with_its_name(self):
        fx = LocalFixture(self)
        fx.feature("demo")
        configs = self.other(fx)
        self.start(fx, configs, "done-one", merged_into="main")
        self.start(fx, configs, "solo")
        fx.write("docs/features/idea/brief.md", "# Idea", configs)
        self.tell(fx, configs)
        self.assertEqual(self.rows(fx), [("demo", "in-progress", "this project"), ("idea", "in-progress", "configs"),
                                         ("solo", "in-progress", "configs")])
        self.assertEqual(fx.row("solo")["local"]["ahead"], 1)
        self.assertEqual(fx.get("/api/review/local/solo")[1]["ahead"], 1)
        self.assertEqual(fx.get("/local-files/solo/brief.md")[1], b"# Brief")

    def test_either_main_counts(self):
        """The local main may be behind origin's, or ahead of it."""
        fx = LocalFixture(self)
        source = self.other(fx, "source")
        clone = os.path.join(fx.dir, "clone")
        git(fx.dir, "clone", "-q", source, clone)
        self.start(fx, source, "upstream", merged_into="main")
        git(clone, "fetch", "-q")
        git(clone, "branch", "feature/upstream", "origin/feature/upstream")
        self.start(fx, clone, "here", merged_into="main")
        self.tell(fx, clone)
        self.assertEqual(self.rows(fx), [])

    def test_origins_default_branch_stands_in_for_main(self):
        fx = LocalFixture(self)
        source = self.other(fx, "source", branch="trunk")
        self.start(fx, source, "old", merged_into="trunk")
        clone = os.path.join(fx.dir, "clone")
        git(fx.dir, "clone", "-q", source, clone)
        git(clone, "branch", "feature/old", "origin/feature/old")
        self.start(fx, clone, "new")
        self.tell(fx, clone)
        self.assertEqual(self.rows(fx), [("new", "in-progress", "source")])

    def test_without_a_main_only_uncommitted_work_is_listed(self):
        fx = LocalFixture(self)
        folder = self.other(fx, "mainless", branch="trunk")
        self.start(fx, folder, "committed", merged_into="trunk")
        fx.write("docs/features/idea/brief.md", "# Idea", folder)
        self.tell(fx, folder)
        said = (f"mainless in {os.path.realpath(folder)} has no main branch, so only its uncommitted work is listed.")
        self.assertEqual(self.rows(fx, [said]), [("idea", "in-progress", "mainless")])

    def test_an_old_copy_of_the_project_is_compared_with_the_dashboards_main(self):
        fx = LocalFixture(self)
        old = os.path.join(fx.dir, "old")
        git(fx.dir, "clone", "-q", fx.remote, old)
        fx.push_review("demo")
        fx.merge("demo")
        git(old, "fetch", "-q", fx.agent, "feature/demo:feature/demo")  # its own main stays behind
        self.tell(fx, old)
        self.assertEqual(self.rows(fx), [("demo", "done", "this project")])

    def test_the_projects_name(self):
        fx = LocalFixture(self)
        named = self.other(fx, "named")
        fx.write("tools/review.config.json", json.dumps({"projectName": "My Tools"}), named)
        self.start(fx, named, "one")
        hosted = self.other(fx, "hosted-folder")
        git(hosted, "remote", "add", "origin", "https://user:secret-token@example.invalid/team/Configs.git")
        self.start(fx, hosted, "two")
        bare = self.other(fx, "bare-host")
        git(bare, "remote", "add", "origin", "https://user:secret-token@example.invalid")
        fx.write("tools/review.config.json", "[broken", bare)
        self.start(fx, bare, "three")
        for folder in (named, hosted, bare):
            self.tell(fx, folder)
        self.assertEqual([(r[0], r[2]) for r in self.rows(fx)], [("one", "My Tools"), ("three", "bare-host"), ("two", "Configs")])
        self.assertNotIn("secret-token", json.dumps(fx.builds()))

    def test_origin_addresses_give_only_the_repository_name(self):
        for url, name in (("https://token@github.com/NZguy/Configs.git", "Configs"), ("git@github.com:NZguy/Configs.git", "Configs"),
                          ("C:\\repos\\Configs.git\\", "Configs"), ("ssh://git@host:22/a/b?token=x", "b"),
                          ("https://user:token@host", None), ("user:token@host", None), ("https://host/", None)):
            self.assertEqual(repo_name(url), name, url)

    def test_the_dashboards_project_wins_a_shared_name(self):
        """Its work here, on main, published for review, or on a feature branch on GitHub."""
        fx = LocalFixture(self)
        fx.push_review("merged-one")
        fx.merge("merged-one")
        fx.push_review("published")
        git(fx.agent, "push", "-q", "origin", "main:refs/heads/scratch")
        git(fx.agent, "checkout", "-q", "-b", "feature/on-github", "main")
        fx.write("docs/features/on-github/progress.json", progress("on-github"), fx.agent)
        fx.commit("Start on-github", fx.agent)
        git(fx.agent, "push", "-q", "origin", "feature/on-github")
        git(fx.agent, "checkout", "-q", "main")
        fx.refresh()
        fx.feature("local-one")
        configs = self.other(fx)
        names = ("local-one", "merged-one", "on-github", "published")
        for slug in names:
            self.start(fx, configs, slug, blocked="Theirs")
            git(configs, "checkout", "-q", "main")
        self.tell(fx, configs)
        said = [f'"{slug}" is used by both this project and configs. The one in {os.path.realpath(configs)} is left out. '
                "Rename it there." for slug in names]
        rows = self.rows(fx, said)
        self.assertEqual([(r[0], r[2]) for r in rows], [(slug, "this project") for slug in names])
        published = fx.row("published")
        self.assertEqual((published["local"], published["group"]), (None, "ready"))
        self.assertIsNone(fx.branch("published")["here"])
        self.assertEqual(fx.get("/api/review/local/published")[0], 404)
        self.assertEqual(fx.get("/local-files/merged-one/brief.md")[0], 404)
        self.assertIn(b"Design", fx.get("/local-files/local-one/design.html")[1])
        for slug in names:
            found = fx.get(f"/api/v1/projects/game/features/{slug}")[1]
            self.assertNotEqual(found.get("blocked_reason"), "Theirs", slug)

    def test_two_other_projects_with_one_name_do_not_blend(self):
        fx = LocalFixture(self)
        first, second = self.other(fx, "alpha"), self.other(fx, "beta")
        again = os.path.join(fx.dir, "alpha-copy")
        for folder in (first, second):
            self.start(fx, folder, "shared")
        git(fx.dir, "clone", "-q", first, again)
        git(again, "remote", "remove", "origin")
        git(again, "checkout", "-q", "-B", "main", "HEAD~1")
        git(again, "checkout", "-q", "feature/shared")
        for folder in (second, again, first):
            self.tell(fx, folder)
        said = f'"shared" is used by both alpha and beta. The one in {os.path.realpath(second)} is left out. Rename it there.'
        self.assertEqual(self.rows(fx, [said]), [("shared", "in-progress", "alpha")])
        also = fx.get("/api/review/local/shared")[1]["alsoIn"]
        self.assertEqual(len(also), 1, "two copies of one project are one row")

    def test_a_bare_repo_and_a_repo_that_fails_hide_no_other(self):
        fx = LocalFixture(self, config_overrides={"localFolders": [".", "../bare.git"]})
        fx.feature("demo")
        source = self.other(fx, "source")
        self.start(fx, source, "theirs")
        git(source, "checkout", "-q", "main")
        git(fx.dir, "clone", "-q", "--bare", source, os.path.join(fx.dir, "bare.git"))
        self.assertEqual(self.rows(fx), [("demo", "in-progress", "this project"), ("theirs", "in-progress", "bare.git")])
        broken = self.other(fx, "broken")
        self.tell(fx, broken)
        real = fx.service.local._repo

        def failing(folder, *args):
            if os.path.basename(folder) == "broken":
                raise ValueError("unexpected")
            return real(folder, *args)
        with mock.patch.object(fx.service.local, "_repo", failing):
            body = fx.builds()
        self.assertEqual(sorted(r["id"] for r in body["rows"]), ["demo", "theirs"])
        self.assertEqual([(os.path.basename(e["folder"]), e["error"]) for e in body["localErrors"]],
                         [("broken", "ValueError: unexpected")])

    def test_a_shallow_clone_of_the_project_is_known_by_its_address(self):
        """It holds only the tip of a branch ahead of main, so no commit of the dashboard's main is there to see."""
        fx = LocalFixture(self)
        git(fx.agent, "checkout", "-q", "-b", "feature/ahead", "main")
        fx.write("docs/features/ahead/progress.json", progress("ahead"), fx.agent)
        fx.commit("Start ahead", fx.agent)
        git(fx.agent, "push", "-q", "origin", "feature/ahead")
        shallow = os.path.join(fx.dir, "shallow")
        git(fx.dir, "clone", "-q", "--depth", "1", "--branch", "feature/ahead", "file:///" + fx.remote.replace(os.sep, "/"), shallow)
        git(fx.remote, "branch", "-q", "-D", "feature/ahead")
        fx.refresh()
        fx.write("docs/features/idea/progress.json", progress("idea"), shallow)
        self.tell(fx, shallow)
        self.assertEqual(self.rows(fx), [("ahead", "in-progress", "this project"), ("idea", "in-progress", "this project")])

    def test_addresses_that_name_one_repository(self):
        same = ("https://github.com/NZguy/Configs.git", "https://user:token@GitHub.com/nzguy/configs", "git@github.com:NZguy/Configs.git",
                "ssh://git@github.com:22/NZguy/Configs/")
        self.assertEqual({repo_key(url) for url in same}, {("github.com", "nzguy/configs")})
        self.assertEqual(repo_key("C:\\Repos\\Game.git"), repo_key("file:///c:/repos/game/"))
        self.assertEqual(repo_key("C:\\\\Repos\\\\Game"), repo_key("C:/Repos/Game"))
        self.assertNotEqual(repo_key("https://github.com/other/Configs"), repo_key(same[0]))
        for url in (None, "", "https://github.com", "http://[broken"):
            self.assertIsNone(repo_key(url), url)

    def test_an_unreadable_head_in_another_project_hides_nothing_else(self):
        fx = LocalFixture(self)
        configs = self.other(fx)
        self.start(fx, configs, "solo")
        git(configs, "worktree", "add", "-q", "--detach", os.path.join(fx.dir, "tree"))
        fx.write(".git/worktrees/tree/HEAD", "1234567890" * 4 + "\n", configs)
        self.tell(fx, configs)
        body = fx.builds()
        self.assertEqual([(r["id"], r["project"]) for r in body["rows"]], [("solo", "configs")])
        self.assertEqual([os.path.basename(e["folder"]) for e in body["localErrors"]], ["tree"])

    def test_another_project_does_not_take_the_dashboards_name(self):
        fx = LocalFixture(self)
        copied = json.dumps({"projectName": "This Project"})
        for name, slug in (("plain", "one"), ("hosted", "two")):
            folder = self.other(fx, name)
            fx.write("tools/review.config.json", copied, folder)
            if name == "hosted":
                git(folder, "remote", "add", "origin", "https://example.invalid/team/Configs.git")
            self.start(fx, folder, slug)
            self.tell(fx, folder)
        self.assertEqual([(r[0], r[2]) for r in self.rows(fx)], [("one", "plain"), ("two", "Configs")])


if __name__ == "__main__":
    unittest.main()
