"""Tests for the status rules (status.py) and the status command (tools/feature.py), without a server.

Run from the repo root: python -m unittest discover -s tools/review/tests -t tools
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)

from review import status as st  # noqa: E402

T0 = "2026-12-27T10:00:00Z"
LATER = "2026-12-27T11:00:00Z"
AT0 = st.seconds(T0)


def said(stage, updated=T0, **fields):
    text = json.dumps({"schema": 1, "slug": "demo", "stage": stage, "updated": updated, **fields})
    progress, error, ignored = st.parse_progress(text, "demo")
    assert not error and not ignored, (error, ignored)
    return progress


def copy(progress, **facts):
    return {"progress": progress, "code": False, "acceptance": False, "worked": None, "only_progress": False, **facts}


def main(progress=None, acceptance=False, published=False):
    return {"progress": progress, "acceptance": acceptance, "published": published}


DONE = main(said("ready-for-review", gatesPassed=5), True, True)


class ShownTests(unittest.TestCase):
    """Which stage is shown when copies differ."""

    def stage(self, work=None, published=None, on_main=None, planned=False):
        shown = st.shown(work, published, on_main, planned, 30)
        return shown and st.stage_text(shown)

    def test_unpublished_work_shows_its_own_stage(self):
        self.assertEqual(self.stage(copy(said("designing"))), "Designing")
        self.assertEqual(self.stage(copy(said("building", gatesPassed=2)), planned=True), "Building, gate 3 of 6")
        self.assertEqual(self.stage(copy(said("parked", reason="later")), on_main=main(said("designing"))), "Parked")

    def test_a_published_feature_waits_until_the_agent_says_otherwise(self):
        ready = {"progress": said("ready-for-review"), "at": AT0}
        self.assertEqual(self.stage(published=ready), "Ready for review")
        self.assertEqual(self.stage(published={"progress": None, "at": AT0}), "Ready for review")
        # Newer commits without a new status, and a file left at an older stage, change nothing.
        self.assertEqual(self.stage(copy(said("ready-for-review", LATER)), ready), "Ready for review")
        self.assertEqual(self.stage(copy(said("building")), {"progress": said("building"), "at": AT0}), "Ready for review")
        self.assertEqual(self.stage(copy(None), ready), "Ready for review")
        # Fixing after notes, then a block, then parked.
        self.assertEqual(self.stage(copy(said("building", LATER, gatesPassed=1)), ready), "Building, gate 2 of 6")
        self.assertEqual(self.stage(copy(said("building", LATER)), {"progress": None, "at": AT0}), "Building")
        self.assertEqual(self.stage(copy(said("dropped", LATER, reason="no")), ready), "Dropped")

    def test_done_comes_from_main(self):
        self.assertEqual(self.stage(on_main=DONE, planned=True), "Done")
        self.assertEqual(self.stage(on_main=main(None, True)), "Done", "older, without a progress file")
        self.assertEqual(self.stage(on_main=main(said("building"), True, True)), "Done", "merged without its last status")
        self.assertEqual(self.stage(on_main=main(said("building", gatesPassed=1), True)), "Building, gate 2 of 6", "merged early")
        self.assertEqual(self.stage(on_main=main(said("approved"))), "Approved")
        done = st.shown(None, None, main(said("building", blocked="x", next="y"), True, True), False, 30)
        self.assertEqual((done["blocked"], done["next"], done["gatesPassed"]), (None, None, 6))

    def test_reopening_a_finished_feature(self):
        leftover = copy(DONE["progress"], code=True, acceptance=True)
        self.assertEqual(self.stage(leftover, on_main=DONE), "Building (guess)", "changed before its status is set")
        self.assertEqual(self.stage(copy(said("building", LATER, gatesPassed=1), only_progress=True), on_main=DONE), "Building, gate 2 of 6")
        self.assertEqual(self.stage(copy(said("ready-for-review", LATER), only_progress=True), on_main=DONE), "Done")
        self.assertEqual(self.stage(copy(said("designing", LATER), code=True), on_main=DONE), "Designing")

    def test_planned_and_restarted(self):
        self.assertEqual(self.stage(planned=True), "Planned")
        self.assertIsNone(self.stage())
        parked = main(said("parked", reason="later"))
        self.assertEqual(self.stage(on_main=parked, planned=True), "Parked")
        self.assertEqual(self.stage(copy(said("designing", LATER)), on_main=parked, planned=True), "Designing")

    def test_what_git_proves_and_what_may_be_out_of_date(self):
        shown = st.shown(copy(said("approved"), code=True), None, None, False, 30)
        self.assertEqual((shown["stage"], shown["fromGit"]), ("building", True))
        self.assertEqual(self.stage(copy(said("approved"))), "Approved")
        self.assertEqual(self.stage(copy(said("designing"), code=True)), "Designing", "a prototype during design")
        self.assertEqual(self.stage(copy(None, code=True)), "Building (guess)")
        self.assertEqual(self.stage(copy(None)), "Designing (guess)")

        def stale(progress, minutes):
            return st.shown(copy(progress, worked=AT0 + minutes * 60), None, None, False, 30)["stale"]
        self.assertTrue(stale(said("building"), 31))
        self.assertFalse(stale(said("building"), 29))
        self.assertTrue(stale(said("designing"), 31))
        for quiet in (said("awaiting-approval"), said("parked", reason="x"), said("building", blocked="x")):
            self.assertFalse(stale(quiet, 500), quiet["stage"])

    def test_the_list_a_feature_is_in(self):
        self.assertEqual(st.group("ready-for-review", None, True, True), "ready")
        self.assertEqual(st.group("ready-for-review", None, False, True), "in-progress")
        self.assertEqual(st.group("ready-for-review", None, False, True, here=True), "ready")
        self.assertEqual(st.group("building", None, False, True, here=True), "in-progress")
        self.assertEqual(st.group("building", None, True, True), "in-progress")
        self.assertEqual(st.group("done", None, False, False), "done")
        self.assertEqual(st.group("done", "small-change", False, False), "small-change")
        self.assertEqual(st.group("building", "small-change", False, True), "in-progress")
        self.assertEqual(st.group("parked", None, False, True), "stopped")


class FileTests(unittest.TestCase):
    def test_older_files_still_load(self):
        old = said("ready-for-review", gatesPassed=5, title="Demo", next="Merged.", session="Some session")
        self.assertEqual((old["stage"], old["gatesPassed"], old["history"], old["blocked"]), ("ready-for-review", 5, [], None))
        blocked = said("blocked", gatesPassed=2, next="Needs art")
        self.assertEqual((blocked["stage"], blocked["blocked"]), ("building", "Needs art"))
        self.assertEqual(said("blocked")["stage"], "designing")

    def test_new_fields_are_checked(self):
        for field, value in {"blocked": "x" * 201, "reason": 5, "kind": "huge",
                             "history": [{"stage": "building", "at": "yesterday", "session": "S"}]}.items():
            text = json.dumps({"schema": 1, "slug": "demo", "stage": "building", field: value})
            progress, error, ignored = st.parse_progress(text, "demo")
            self.assertEqual((error, ignored), (None, [field]))

    def test_roadmap_rules(self):
        good = {"schema": 1, "epics": [{"id": "e", "title": "Epic", "page": "docs/epics/e.md",
                                        "features": [{"slug": "a", "title": "A", "summary": "Does a"}]}]}
        self.assertEqual(st.parse_roadmap(json.dumps(good))[1], None)

        def broken(change):
            data = json.loads(json.dumps(good))
            change(data)
            epics, error = st.parse_roadmap(json.dumps(data))
            return epics == [] and bool(error)
        self.assertTrue(broken(lambda d: d.update(schema=2)))
        self.assertTrue(broken(lambda d: d["epics"][0].update(page="docs/../secret.md")))
        self.assertTrue(broken(lambda d: d["epics"][0].update(page="https://example.com/x.html")))
        self.assertTrue(broken(lambda d: d["epics"][0]["features"].append(d["epics"][0]["features"][0])))
        self.assertTrue(broken(lambda d: d["epics"][0]["features"][0].pop("summary")))
        for text in ("{broken", "[]", "null", '{"schema": 1}', '{"schema": 1, "epics": [5]}'):
            self.assertTrue(st.parse_roadmap(text)[1], text)


class CommandTests(unittest.TestCase):
    """tools/feature.py, run the way an agent runs it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="feature-test-")
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        os.environ["AGENT_WORK_HOME"] = os.path.join(self.root, "none")  # like a cloud computer
        self.write("docs/roadmap.json", json.dumps({"schema": 1, "epics": [{"id": "e", "title": "Epic", "features": [
            {"slug": "demo", "title": "The demo", "summary": "A demo"}]}]}))

    def write(self, rel, text):
        full = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def run_it(self, *args):
        done = subprocess.run([sys.executable, os.path.join(TOOLS, "feature.py"), "--root", self.root, *args],
                              capture_output=True, text=True, encoding="utf-8")
        return done.returncode, done.stdout + done.stderr

    def raw(self, slug="demo"):
        try:
            with open(os.path.join(self.root, "docs", "features", slug, "progress.json"), "rb") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def ok(self, *args):
        code, out = self.run_it(*args)
        self.assertEqual(code, 0, out)
        progress, error, ignored = st.parse_progress(self.raw(args[0]).decode(), args[0])
        self.assertEqual((error, ignored), (None, []))
        return progress, out

    def test_each_option(self):
        p, out = self.ok("demo", "designing", "--session", "One")
        self.assertIn("The demo: Designing", out)
        self.assertEqual((p["stage"], p["gatesPassed"], p["session"], len(p["history"])), ("designing", 0, "One", 1))
        p, out = self.ok("demo", "building", "--gate", "1", "--next", "Build it", "--session", "Two")
        self.assertIn("Building, gate 2 of 6 (was: Designing)", out)
        p, _ = self.ok("demo", "--gate", "2")
        self.assertEqual((p["gatesPassed"], p["next"], len(p["history"])), (2, "Build it", 2), "the rest stays, with no new line")
        p, out = self.ok("demo", "--blocked", "Needs art")
        self.assertIn("Blocked: Needs art", out)
        self.assertEqual((p["stage"], p["blocked"], p["history"][-1]["blocked"]), ("building", "Needs art", "Needs art"))
        self.assertEqual(self.ok("demo", "--next", "Wait")[0]["blocked"], "Needs art")
        p, _ = self.ok("demo", "building")
        self.assertEqual((p["blocked"], p["gatesPassed"], len(p["history"])), (None, 2, 4), "setting a stage clears the block")
        p, _ = self.ok("demo", "parked", "--reason", "After the epic", "--session", "Two")
        self.assertEqual((p["reason"], p["next"]), ("After the epic", None))
        p, _ = self.ok("demo", "approved", "--session", "Two")
        self.assertIsNone(p["reason"])
        self.write("docs/features/demo/acceptance.html", "x")
        self.write("docs/features/demo/review.json", json.dumps({"schema": 1, "slug": "demo", "title": "The demo"}))
        self.assertEqual(self.ok("demo", "ready-for-review", "--session", "Two")[0]["gatesPassed"], 5)
        self.assertEqual(self.ok("demo", "building", "--session", "Two")[0]["gatesPassed"], 1, "fixing after notes")
        self.assertEqual([e["session"] for e in p["history"]][:2], ["One", "Two"])
        p, _ = self.ok("tidy", "building", "--title", "Tidy up", "--small-change", "--session", "Two")
        self.assertEqual((p["title"], p["kind"]), ("Tidy up", "small-change"))

    def test_a_mistake_changes_nothing(self):
        self.ok("demo", "building", "--session", "One")
        before = self.raw()
        for args, says in {
            ("dmeo", "building", "--session", "S"): 'Did you mean "demo"?',
            ("Demo!", "building", "--session", "S"): "lower-case",
            ("demo", "testing", "--session", "S"): "is not a stage",
            ("demo", "done", "--session", "S"): "never set",
            ("demo", "designing"): "--session",
            ("demo", "building", "--gate", "6"): "0 to 5",
            ("demo", "building", "--gate", "two"): "invalid int",
            ("demo", "approved", "--gate", "1", "--session", "S"): "only goes with building",
            ("demo", "parked", "--session", "S"): "needs --reason",
            ("demo", "building", "--reason", "x"): "only goes with parked",
            ("demo", "ready-for-review", "--session", "S"): "acceptance.html is missing",
            ("demo", "--next", "x" * 201): "up to 200",
            ("demo", "--next", " "): "up to 200",
            ("demo", "designing", "--session", "<b>"): "session must be",
            ("demo", "building", "--wrong"): "unrecognized",
        }.items():
            code, out = self.run_it(*args)
            self.assertEqual(code, 1, (args, out))
            self.assertIn("Not saved:", out)
            self.assertIn(says, out, args)
            self.assertNotIn("Traceback", out)
            self.assertEqual(self.raw(), before, args)
        self.assertEqual(os.listdir(os.path.join(self.root, "docs", "features")), ["demo"])

    def test_a_broken_review_json_is_refused(self):
        self.ok("demo", "building", "--session", "One")
        before = self.raw()
        self.write("docs/features/demo/acceptance.html", "x")
        self.write("docs/features/demo/review.json", "{")
        code, out = self.run_it("demo", "ready-for-review", "--session", "One")
        self.assertEqual((code, self.raw()), (1, before), out)
        self.assertIn("Not saved: The folder's review.json can't be used: review.json is not valid JSON", out)

    def test_the_file_survives(self):
        self.write("docs/features/demo/progress.json", '{"schema": 1, "slug": "demo", "stage": "designing", "extra": [1]}')
        self.ok("demo", "building", "--session", "One")
        self.assertEqual(json.loads(self.raw())["extra"], [1], "fields it doesn't know are kept")
        self.write("docs/features/demo/progress.json", '{"schema": 1, "slug": "demo", "stage": "designing"}')
        self.assertIn("names none yet", self.run_it("demo", "--blocked", "x")[1])
        event = {"stage": "building", "at": T0, "session": "One"}
        for old, most in (([event] * 70, st.MAX_HISTORY), ([{**event, "blocked": "é" * 115}] * 48, 47)):
            text = json.dumps({"schema": 1, "slug": "demo", "stage": "building", "history": old}, ensure_ascii=False)
            self.write("docs/features/demo/progress.json", text)
            history = self.ok("demo", "--blocked", "Needs art", "--session", "One")[0]["history"]
            self.assertLessEqual(len(history), most)
            self.assertEqual(history[-1]["blocked"], "Needs art", "the newest is kept")
        self.write("docs/features/demo/progress.json", json.dumps({"schema": 1, "slug": "demo", "stage": "building", "session": "One",
                                                                   "history": [event, {**event, "session": "Bad (name)"}, event]}))
        self.assertEqual(len(self.ok("demo", "approved", "--session", "One")[0]["history"]), 3, "one bad line loses only itself")
        self.write("docs/features/demo/progress.json", "{broken")
        code, out = self.run_it("demo", "building", "--session", "One")
        self.assertEqual((code, self.raw()), (1, b"{broken"))
        self.assertIn("Fix or delete it first", out)


if __name__ == "__main__":
    unittest.main()
