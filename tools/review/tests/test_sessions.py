"""Tests for the Sessions page's server side: reading Claude's list, the state rules, and both through the real server.

The stub (stub.py) stands in for claude.exe. Run from the repo root:
python -m unittest discover -s tools/review/tests -t tools -p test_sessions.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from .test_review import PY, STUB, TOOLS, LocalFixture, free_port, setUpModule  # noqa: F401
from work import agents, client
from work.sessions import Sessions


def temp(test):
    folder = tempfile.mkdtemp(prefix="sessions-test-")
    test.addCleanup(shutil.rmtree, folder, True)
    return folder


def stub(test, text="[]"):
    """Points the stub at a list of its own. Returns what writes that list."""
    path = os.path.join(temp(test), "agents.json")

    def write(value):
        client.write_file(path, (value if isinstance(value, str) else json.dumps(value)).encode("utf-8"))

    write(text)
    # An earlier test leaves the stub's record pointing into a folder it has removed.
    patch = mock.patch.dict(os.environ, {"STUB_AGENTS": path, "STUB_RECORD": ""})
    patch.start()
    test.addCleanup(patch.stop)
    return write


def entry(sid="a", status="busy", name="Infra", **more):
    return {"sessionId": sid, "name": name, "status": status, **more}


class SourceTests(unittest.TestCase):
    def test_program_search(self):
        local, roaming = temp(self), temp(self)

        def add(base, *parts, verified=False):
            folder = os.path.join(base, *parts)
            os.makedirs(folder)
            open(os.path.join(folder, "claude.exe"), "w").close()
            if verified:
                open(os.path.join(folder, ".verified"), "w").close()
            return os.path.join(folder, "claude.exe")

        with mock.patch.dict(os.environ, {"LOCALAPPDATA": local, "APPDATA": roaming}):
            self.assertIsNone(agents.find_claude())
            old = add(local, "Claude-Data", "claude_x", "claude-code", "2.1.9", "id1")
            self.assertEqual(agents.find_claude(), old)
            new = add(roaming, "Claude", "claude-code", "2.1.10", "id2")
            self.assertEqual(agents.find_claude(), new, "versions compare by number, across both folders")
            checked = add(local, "Claude-Data", "claude_x", "claude-code", "2.1.8", "id3", verified=True)
            self.assertEqual(agents.find_claude(), checked, "a verified copy comes first")
            with self.assertRaisesRegex(agents.ReadFailed, "not found"):
                with mock.patch.dict(os.environ, {"LOCALAPPDATA": temp(self), "APPDATA": temp(self)}):
                    agents.ClaudeSource().read()

    def test_mapping(self):
        cases = [
            ({"status": "waiting"}, "needs"), ({"state": "blocked"}, "needs"), ({"status": "busy", "waitingFor": "input needed"}, "needs"),
            ({"status": "busy"}, "working"), ({"state": "working"}, "working"),
            ({"status": "idle"}, "idle"), ({"state": "done"}, "idle"),
            ({"status": "napping"}, "other"), ({}, "other"),
        ]
        for fields, state in cases:
            self.assertEqual(agents.session({"sessionId": "s", **fields})["state"], state, fields)
        self.assertEqual(agents.session({"sessionId": "s", "status": "napping"})["note"], "New state: napping")
        self.assertEqual(agents.session({"sessionId": "s", "id": "i", "pid": 3})["id"], "s")
        self.assertEqual(agents.session({"id": "i", "pid": 3})["id"], "i")
        self.assertEqual(agents.session({"pid": 3})["id"], "pid:3")
        self.assertEqual(agents.session({"pid": 3})["name"], "Unnamed session")
        self.assertIsNone(agents.session({"name": "nothing to tell it by"}))
        self.assertIsNone(agents.session("text"))

    def test_reads_and_failed_reads(self):
        write = stub(self, [entry()])
        source = agents.ClaudeSource([PY, STUB])
        self.assertEqual([(s["id"], s["state"]) for s in source.read()], [("a", "working")])
        for text, why in (("fail", "exit code 1"), ("not json", "not print a list"), ('{"a": 1}', "not print a list")):
            write(text)
            with self.assertRaisesRegex(agents.ReadFailed, why):
                source.read()
        with self.assertRaisesRegex(agents.ReadFailed, "can't be started"):
            agents.ClaudeSource([os.path.join(temp(self), "claude.exe")]).read()
        with self.assertRaisesRegex(agents.ReadFailed, "turned off"):
            agents.ClaudeSource([]).read()
        write("sleep")
        source.timeout_seconds = 1
        started = time.monotonic()
        with self.assertRaisesRegex(agents.ReadFailed, "more than 1 seconds"):
            source.read()
        self.assertLess(time.monotonic() - started, 10)

    def test_a_child_left_holding_the_output_does_not_hang_the_reader(self):
        write = stub(self, "orphan")
        source = agents.ClaudeSource([PY, STUB])
        source.timeout_seconds = 1
        started = time.monotonic()
        with self.assertRaisesRegex(agents.ReadFailed, "more than 1 seconds"):
            source.read()
        self.assertLess(time.monotonic() - started, 5)  # the child sleeps 8 s
        write([entry()])
        source.timeout_seconds = 10
        self.assertEqual([s["id"] for s in source.read()], ["a"])
        write("orphan")
        source.timeout_seconds = 1
        sessions = Sessions(source, None, None)
        sessions.start()
        time.sleep(0.5)  # the read is waiting on the output
        started = time.monotonic()
        sessions.stop()
        self.assertLess(time.monotonic() - started, 3)
        self.assertFalse(sessions._thread.is_alive())

    def test_stop_ends_a_slow_read_and_requests_do_not_wait_for_it(self):
        stub(self, "sleep")
        sessions = Sessions(agents.ClaudeSource([PY, STUB]), None, None)
        sessions.start()
        time.sleep(1)
        started = time.monotonic()
        self.assertEqual(sessions.answer()["error"], "Not read yet")
        self.assertLess(time.monotonic() - started, 0.5)
        sessions.stop()
        self.assertLess(time.monotonic() - started, 5)
        self.assertFalse(sessions._thread.is_alive())


class Listed:
    """A source that answers what the test sets, or fails with its text."""

    def __init__(self):
        self.entries = []

    def read(self):
        if isinstance(self.entries, str):
            raise agents.ReadFailed(self.entries)
        return [agents.session(e) for e in self.entries]

    def close(self):
        pass


class StateTests(unittest.TestCase):
    def setUp(self):
        self.now = 1_800_000_000
        self.home = temp(self)
        self.source = Listed()
        self.sessions = self.open()

    def open(self, work=None):
        return Sessions(self.source, self.home, work, now=lambda: self.now)

    def read(self, *entries, after=10):
        self.now += after
        self.source.entries = list(entries)
        self.sessions.read_once()
        return {s["id"]: s for s in self.sessions.answer()["sessions"]}

    def shown(self, row):
        return row["group"], row["since"] - 1_800_000_000, row["atLeast"]

    def test_times_and_finished(self):
        self.assertEqual(self.shown(self.read(entry(status="idle"), entry("b"))["a"]), ("idle", 10, True), "first seen idle")
        self.assertEqual(self.shown(self.read(entry(), entry("b"))["a"]), ("working", 20, False))
        rows = self.read(entry(status="waiting", waitingFor="input needed"), entry("b"))
        self.assertEqual(self.shown(rows["a"]), ("needs-you", 30, False))
        self.assertEqual(rows["a"]["waitingFor"], "input needed")
        self.assertEqual(self.shown(rows["b"]), ("working", 10, True), "the same state keeps its time")
        self.assertEqual(self.shown(self.read(entry(status="idle"), entry("b"))["a"]), ("finished", 40, False))
        self.assertEqual(self.shown(self.read(entry(status="idle"), entry("b"))["a"]), ("finished", 40, False))
        self.assertEqual(self.shown(self.read(entry(), entry("b"))["a"]), ("working", 60, False), "works again")

    def test_mark_seen(self):
        self.read(entry())
        since = self.read(entry(status="idle"))["a"]["since"]
        self.assertFalse(self.sessions.seen("a", since - 1))
        self.assertFalse(self.sessions.seen("nobody", since))
        self.assertTrue(self.sessions.seen("a", since))
        self.assertEqual(self.sessions.answer()["sessions"][0]["group"], "idle")
        self.assertFalse(self.sessions.seen("a", since))

    def test_other_leaves_the_record_alone(self):
        self.read(entry())
        finished = self.read(entry(status="idle"))["a"]
        row = self.read(entry(status="napping"))["a"]
        self.assertEqual((row["group"], row["since"], row["atLeast"], row["note"]), ("idle", None, False, "New state: napping"))
        self.assertFalse(self.sessions.seen("a", finished["since"]))
        self.assertEqual(self.shown(self.read(entry(status="idle"))["a"]), ("finished", 20, False))
        self.assertEqual(self.read(entry("new", "napping"))["new"]["group"], "idle")

    def test_gap_without_a_good_read(self):
        self.read(entry(), entry("b"))
        self.source.entries = "claude.exe took more than 10 seconds"
        self.now += 10
        self.sessions.read_once()
        answer = self.sessions.answer()
        self.assertEqual((answer["ok"], answer["sessions"], answer["age"]), (False, [], 10))
        self.assertEqual(answer["error"], "claude.exe took more than 10 seconds")
        rows = self.read(entry(), entry("b", "idle"), after=30)
        self.assertEqual(self.shown(rows["a"]), ("working", 10, True), "same state after a gap")
        self.assertEqual(self.shown(rows["b"]), ("finished", 50, True), "a change found after a gap")

    def test_old_reads_are_not_shown(self):
        self.assertEqual(self.sessions.answer(), {"ok": False, "age": None, "error": "Not read yet", "sessions": []})
        self.read(entry())
        self.now += 30
        self.assertTrue(self.sessions.answer()["ok"])
        self.now += 1
        answer = self.sessions.answer()
        self.assertEqual((answer["ok"], answer["sessions"]), (False, []))

    def test_leaving_and_returning(self):
        self.read(entry(), entry("done"), entry("busy"))
        self.read(entry(), entry("done", "idle"), entry("busy"))
        rows = self.read(entry())
        self.assertEqual((rows["done"]["group"], rows["done"]["running"], rows["done"]["name"]), ("finished", False, "Infra"))
        self.assertNotIn("busy", rows)
        back = self.read(entry(), entry("busy", "idle"))["busy"]
        self.assertEqual(self.shown(back), ("finished", 40, True), "working before it left, idle now")
        self.assertTrue(self.sessions.seen("done", rows["done"]["since"]))
        self.assertNotIn("done", {s["id"] for s in self.sessions.answer()["sessions"]})
        self.assertEqual(self.read(entry(), entry("done", "idle"))["done"]["group"], "idle")

    def test_forgotten_after_seven_days(self):
        self.read(entry())
        self.read(entry(status="idle"))
        self.assertIn("a", self.read())
        self.assertIn("a", self.read(after=7 * 86400 - 10))
        self.assertNotIn("a", self.read(after=20))
        self.assertEqual(self.shown(self.read(entry(status="idle"))["a"])[0], "idle")

    def test_restart(self):
        self.read(entry(), entry("b"))
        self.read(entry(), entry("b", "idle"))
        for _ in range(6):
            self.read(entry(), entry("b", "idle"))  # nothing changes, but the time of the read is kept
        self.sessions = self.open()
        self.assertEqual(self.sessions.answer()["error"], "Not read yet")
        rows = self.read(entry(), entry("b", "idle"))
        self.assertEqual(self.shown(rows["a"]), ("working", 10, True), "first seen, so still 'at least'")
        self.assertEqual(self.shown(rows["b"]), ("finished", 20, False), "a quick restart keeps it exact")
        self.sessions = self.open()
        rows = self.read(entry(), entry("b", "idle"), after=60)
        self.assertEqual(self.shown(rows["b"]), ("finished", 20, True))

    def test_damaged_file_starts_empty(self):
        for text in ("not json", "[1]", '{"a": 1}', '{"a": {"state": "idle"}}'):
            with open(os.path.join(self.home, "sessions.json"), "w") as f:
                f.write(text)
            self.sessions = self.open()
            self.assertEqual(self.read(entry(status="idle"))["a"]["group"], "idle", text)

    def test_without_a_work_folder(self):
        sessions = Sessions(self.source, None, None, now=lambda: self.now)
        self.source.entries = [entry()]
        sessions.read_once()
        self.assertIsNone(sessions.answer()["sessions"][0]["feature"])
        self.assertEqual(os.listdir(self.home), [])

    def test_groups_are_ordered(self):
        self.read(*[entry(s, name=s) for s in ("old-wait", "new-wait", "old-done", "new-done", "z-work", "a-work")])
        busy = [entry(s, name=s) for s in ("new-wait", "new-done", "z-work", "a-work")]
        self.read(entry("old-wait", "waiting", "old-wait"), entry("old-done", "idle", "old-done"), *busy)
        self.read(entry("old-wait", "waiting", "old-wait"), entry("old-done", "idle", "old-done"),
                  entry("new-wait", "waiting", "new-wait"), entry("new-done", "idle", "new-done"),
                  entry("z-work", name="z-work"), entry("a-work", name="a-work"), entry("y", "idle", "y"), entry("B", "idle", "B"))
        self.assertEqual([s["name"] for s in self.sessions.answer()["sessions"]],
                         ["old-wait", "new-wait", "new-done", "old-done", "a-work", "z-work", "B", "y"])


class SessionsEndToEndTests(unittest.TestCase):
    def test_from_claudes_list_to_the_page(self):
        write = stub(self)
        fx = LocalFixture(self, config_overrides={"claudeCommand": [PY, STUB]}, setup=False)
        fx.write("tools/review.config.json", '{"projectKey": "game"}')
        sid = "6c56b801-0000-4000-8000-000000000001"

        def read(*entries):
            write(list(entries))
            fx.service.sessions.read_once()
            status, body = fx.get("/api/v1/sessions")
            self.assertEqual(status, 200)
            return body

        def rows(*entries):
            body = read(*entries)
            self.assertTrue(body["ok"], body)
            return {s["name"]: s for s in body["sessions"]}

        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": sid}):
            subprocess.run([sys.executable, os.path.join(TOOLS, "feature.py"), "--root", fx.root, "lantern", "building",
                            "--next", "Run the demo", "--session", "Infra", "--title", "Lantern"], check=True, stdout=subprocess.DEVNULL)

        # 1. Working, with its feature and next step.
        row = rows(entry(sid))["Infra"]
        self.assertEqual((row["group"], row["feature"]), ("working", {"slug": "lantern", "title": "Lantern", "next": "Run the demo"}))
        # 2. Waiting.
        row = rows(entry(sid, "waiting", waitingFor="input needed"))["Infra"]
        self.assertEqual((row["group"], row["waitingFor"]), ("needs-you", "input needed"))
        # 3. Finished, and Mark seen, which is guarded like every change.
        row = rows(entry(sid, "idle"))["Infra"]
        self.assertEqual(row["group"], "finished")
        seen = {"id": sid, "since": row["since"]}
        for headers in ({"X-Review-Token": ""}, {"X-Review-Token": "wrong"}, {"Origin": "http://evil.example"},
                        {"Host": f"evil.example:{fx.port}"}):
            self.assertEqual(fx.post("/api/v1/sessions/seen", seen, headers)[0], 403, headers)
        self.assertEqual(fx.get("/api/v1/sessions", {"Host": f"evil.example:{fx.port}"})[0], 403)
        self.assertEqual(fx.post("/api/v1/sessions/seen", {**seen, "since": row["since"] - 1})[0], 409)
        self.assertEqual(fx.post("/api/v1/sessions/seen", seen), (200, {"seen": True}))
        self.assertEqual(rows(entry(sid, "idle"))["Infra"]["group"], "idle")
        # 4. A restart keeps it, and the database is as it was.
        fx.stop()
        fx.start()
        again = rows(entry(sid, "idle"))["Infra"]
        self.assertEqual((again["group"], again["since"], again["feature"]["slug"]), ("idle", row["since"], "lantern"))
        with fx.service.work.store._lock:
            self.assertEqual(fx.service.work.store.db.execute("PRAGMA user_version").fetchone()[0], 1)
        # 5. One finishes and leaves. Another leaves while busy, and comes back.
        rows(entry("b", name="Docs"), entry("c", name="Tools"))
        rows(entry("b", "idle", name="Docs"), entry("c", name="Tools"))
        found = rows()
        self.assertEqual((found["Docs"]["group"], found["Docs"]["running"], found["Docs"]["feature"]), ("finished", False, None))
        self.assertNotIn("Tools", found)
        back = rows(entry("c", "idle", name="Tools"))["Tools"]
        self.assertEqual((back["group"], back["atLeast"]), ("finished", True))
        self.assertEqual(fx.post("/api/v1/sessions/seen", {"id": "b", "since": found["Docs"]["since"]})[0], 200)
        self.assertNotIn("Docs", rows(entry("c", "idle", name="Tools")))
        # 6. A failed read and a slow one show nothing, and reads never overlap.
        with mock.patch.dict(os.environ, {"STUB_ONLY_PORT": str(free_port())}):
            write("fail")
            fx.service.sessions.read_once()
            body = fx.get("/api/v1/sessions")[1]
            self.assertEqual((body["ok"], body["sessions"]), (False, []))
            write("sleep")
            fx.service.sessions.source.timeout_seconds = 2
            both = [threading.Thread(target=fx.service.sessions.read_once) for _ in range(2)]
            for t in both:
                t.start()
            time.sleep(0.5)
            started = time.monotonic()
            fx.get("/api/v1/sessions")
            self.assertLess(time.monotonic() - started, 1, "a request does not wait for a read")
            for t in both:
                t.join(30)
            body = fx.get("/api/v1/sessions")[1]
            self.assertEqual((body["ok"], body["sessions"], body["error"]), (False, [], "claude.exe took more than 2 seconds"))
        self.assertNotIn("overlap", [c["args"][0] for c in fx.calls() if c["args"]])

    def test_without_a_database(self):
        write = stub(self, [entry()])
        fx = LocalFixture(self, config_overrides={"claudeCommand": [PY, STUB], "projectKey": None}, setup=False)
        write([entry()])
        fx.service.sessions.read_once()
        body = fx.get("/api/v1/sessions")[1]
        self.assertEqual([(s["name"], s["feature"]) for s in body["sessions"]], [("Infra", None)])
