"""Tests for one status per feature: the Builds and Roadmap answers of the real server, set with the real command.

Run from the repo root: python -m unittest discover -s tools/review/tests -t tools
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from .test_review import LocalFixture, git, manifest, progress, setUpModule  # noqa: F401
from review import status as st

COMMAND = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "feature.py")
ROADMAP = {"schema": 1, "epics": [{"id": "epic", "title": "The epic", "page": "docs/epics/epic.md", "features": [
    {"slug": "first", "title": "First", "summary": "Comes first"},
    {"slug": "demo", "title": "The demo", "summary": "Shows it"},
    {"slug": "last", "title": "Last", "summary": "Comes last"}]}]}


def utc(ago=0):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - ago))


class StatusFixture(LocalFixture):
    """A main with a roadmap, and the agent's clone, which stands for a cloud computer."""

    def __init__(self, test, **kwargs):
        super().__init__(test, **kwargs)
        self.write("docs/roadmap.json", json.dumps(ROADMAP), self.agent)
        self.write("tools/review.config.json", json.dumps({"projectName": "Game", "projectKey": "game"}), self.agent)
        self.commit("Add the roadmap", self.agent)
        git(self.agent, "push", "-q", "origin", "main")
        git(self.root, "pull", "-q", "--ff-only", "origin", "main")
        self.refresh()

    def command(self, *args, folder=None):
        done = subprocess.run([sys.executable, COMMAND, "--root", folder or self.root, *args],
                              capture_output=True, text=True, encoding="utf-8")
        assert done.returncode == 0, done.stdout + done.stderr
        return done.stdout

    def cloud(self, slug, files, push=True, main="main"):
        """Work on feature/<slug> in the agent's clone, pushed but not published."""
        git(self.agent, "checkout", "-q", "-B", f"feature/{slug}", main)
        for rel, text in files.items():
            self.write(rel, text, self.agent)
        self.commit(f"Work on {slug}", self.agent)
        if push:
            git(self.agent, "push", "-q", "-f", "origin", f"feature/{slug}")
        self.refresh()

    def roadmap(self):
        status, body = self.get("/api/review/roadmap")
        assert status == 200, body
        return body

    def entry(self, slug):
        body = self.roadmap()
        return next(f for f in [f for e in body["epics"] for f in e["features"]] + body["other"] if f["slug"] == slug)

    def both(self, slug):
        """The stage on both pages, after checking that they agree."""
        shown = self.row(slug)["shown"]
        assert shown == self.entry(slug)["shown"], (shown, self.entry(slug)["shown"])
        return st.stage_text(shown)


class OneStatusTests(unittest.TestCase):
    def test_a_feature_from_planned_to_done(self):
        fx = StatusFixture(self)
        me = ("--session", "Test session")
        self.assertEqual(fx.entry("demo")["shown"]["stage"], "planned")
        self.assertEqual(fx.rows("demo"), [], "Builds lists only work that has started")

        git(fx.root, "checkout", "-q", "-b", "feature/demo")
        fx.command("demo", "designing", *me)
        self.assertEqual(fx.both("demo"), "Designing")
        fx.write("docs/features/demo/design.html", "<h1>Design</h1>")
        fx.commit("Design")
        fx.command("demo", "awaiting-approval", *me)
        self.assertEqual(fx.both("demo"), "Awaiting approval")
        fx.command("demo", "approved", *me)
        self.assertEqual(fx.both("demo"), "Approved")
        fx.command("demo", "building", "--gate", "1", "--next", "Write it", *me)
        fx.write("Scripts/Demo.cs", "code")
        fx.commit("Build")
        fx.command("demo", "building", "--gate", "4")
        self.assertEqual(fx.both("demo"), "Building, gate 5 of 6")
        self.assertEqual((fx.entry("demo")["where"], fx.row("demo")["title"]), ("local", "The demo"))

        def publish(message):
            fx.write("docs/features/demo/acceptance.html", f"<h1>The demo: acceptance</h1>{message}")
            fx.write("docs/features/demo/review.json", json.dumps(manifest("demo", title="The demo")))
            time.sleep(1.1)  # a status set in the same second as the last one isn't newer
            fx.command("demo", "ready-for-review", *me)
            fx.commit(message)
            git(fx.root, "push", "-q", "origin", "feature/demo:review/demo")
            fx.refresh()
        publish("Publish")
        self.assertEqual((fx.both("demo"), fx.rows("demo")), ("Ready for review", [("demo", "ready")]))
        # The user sent notes, and the agent is fixing them. The published version can still be tried.
        time.sleep(1.1)
        fx.command("demo", "building", *me)
        self.assertEqual((fx.both("demo"), fx.rows("demo")), ("Building, gate 2 of 6", [("demo", "in-progress")]))
        self.assertEqual(fx.row("demo")["review"]["status"], "new")
        publish("Publish again")
        self.assertEqual((fx.both("demo"), fx.rows("demo")), ("Ready for review", [("demo", "ready")]))

        fx.merge("demo")
        self.assertEqual((fx.both("demo"), fx.rows("demo")), ("Done", [("demo", "done")]))
        today = time.strftime("%Y-%m-%d")
        self.assertEqual((fx.entry("demo")["merged"], fx.row("demo")["main"]["merged"]), (today, today))
        self.assertEqual([e["stage"] for e in fx.row("demo")["shown"]["history"]],
                         ["designing", "awaiting-approval", "approved", "building", "ready-for-review", "building", "ready-for-review"])
        self.assertEqual({e["session"] for e in fx.row("demo")["shown"]["history"]}, {"Test session"})
        self.assertEqual(fx.roadmap()["epics"][0]["done"], 1)

        # Reopened for a small change.
        git(fx.root, "checkout", "-q", "-B", "feature/demo", "main")
        git(fx.root, "pull", "-q", "--ff-only", "origin", "main")
        time.sleep(1.1)
        fx.command("demo", "building", *me)
        self.assertEqual((fx.both("demo"), fx.row("demo")["local"]["mergedBefore"]), ("Building, gate 2 of 6", True))


class RemoteWorkTests(unittest.TestCase):
    """Work a cloud agent pushed but hasn't published."""

    def test_pushed_branches_show_before_they_are_published(self):
        fx = StatusFixture(self)
        fx.cloud("demo", {"docs/features/demo/progress.json": progress("demo", stage="awaiting-approval", session="Duet: demo", updated=utc()),
                          "docs/features/demo/design.html": "<body><h1>Design</h1>"})
        fx.cloud("bare", {"Scripts/Bare.cs": "code"})
        fx.cloud("Bad_Name", {"notes.md": "x"})
        fx.cloud("old", {}, push=False)
        git(fx.agent, "push", "-q", "origin", "main:refs/heads/feature/old")
        fx.refresh()
        rows = {r["id"]: r for r in fx.builds()["rows"]}
        self.assertEqual(set(rows), {"demo", "bare", "Bad_Name"}, "nothing for a branch that main already has")
        self.assertEqual({r["group"] for r in rows.values()}, {"in-progress"})
        self.assertEqual(fx.both("demo"), "Awaiting approval")
        self.assertEqual(rows["demo"]["remote"]["session"], "Duet: demo")
        self.assertEqual((fx.both("bare"), rows["bare"]["title"]), ("Building (guess)", "Bare"))
        self.assertEqual(fx.entry("bare")["where"], "remote")
        status, detail = fx.get("/api/review/remote/demo")
        self.assertEqual((status, detail["pages"], len(detail["commits"]), detail["ahead"]), (200, ["design.html"], 1, 1))
        self.assertTrue(fx.get("/api/review/remote/Bad_Name")[1]["progressError"])
        status, body, headers = fx.request("GET", "/remote-files/demo/design.html")
        self.assertEqual((status, headers["Content-Security-Policy"].startswith("sandbox")), (200, True))
        for path in ("/remote-files/demo/../../../README.md", "/remote-files/last/design.html", "/api/review/remote/last"):
            self.assertIn(fx.get(path)[0], (403, 404), path)
        # View only.
        for action in ("pull", "run", "play"):
            self.assertIn(fx.post(f"/api/review/branches/demo/{action}", {"suite": "quick", "mode": "demo"})[0], (404, 409), action)

    def test_the_newest_copy_counts(self):
        fx = StatusFixture(self)
        file = "docs/features/demo/progress.json"
        fx.cloud("demo", {file: progress("demo", gatesPassed=1, updated=utc(60))})
        git(fx.root, "fetch", "-q")
        git(fx.root, "checkout", "-q", "-b", "feature/demo", "origin/feature/demo")
        self.assertEqual(fx.row("demo")["remote"]["notHere"], 0)
        # GitHub is ahead.
        fx.write(file, progress("demo", gatesPassed=3, updated=utc(30)), fx.agent)
        fx.commit("More", fx.agent)
        git(fx.agent, "push", "-q", "origin", "feature/demo")
        fx.refresh()
        self.assertEqual((fx.both("demo"), fx.row("demo")["remote"]["notHere"]), ("Building, gate 4 of 6", 1))
        # Both sides have work: this PC's copy, with a mark.
        fx.write(file, progress("demo", gatesPassed=2, updated=utc()))
        self.assertEqual((fx.both("demo"), fx.row("demo")["remote"]["notHere"]), ("Building, gate 3 of 6", 1))
        # The same name for something else is a row of its own.
        git(fx.root, "checkout", "-q", "main", "-f")
        git(fx.root, "branch", "-q", "-D", "feature/demo")
        git(fx.root, "checkout", "-q", "-b", "feature/demo")
        fx.write(file, progress("demo", gatesPassed=0, updated=utc()))
        fx.commit("Other work")
        self.assertEqual(sorted(r["id"] for r in fx.builds()["rows"]), ["demo", "remote:demo"])

    def test_published_from_the_cloud(self):
        fx = StatusFixture(self)
        fx.cloud("demo", {"docs/features/demo/progress.json": progress("demo", stage="ready-for-review", updated=utc(60)),
                          "docs/features/demo/acceptance.html": "x", "docs/features/demo/review.json": json.dumps(manifest("demo"))})
        git(fx.agent, "push", "-q", "origin", "feature/demo:review/demo")
        fx.refresh()
        self.assertEqual(fx.rows("demo"), [("demo", "ready")])
        self.assertEqual(fx.row("demo")["remote"]["newer"], 0)
        fx.write("docs/features/demo/progress.json", progress("demo", updated=utc()), fx.agent)
        fx.commit("Fixing the notes", fx.agent)
        git(fx.agent, "push", "-q", "origin", "feature/demo")
        fx.refresh()
        self.assertEqual((fx.rows("demo"), fx.row("demo")["remote"]["newer"]), ([("demo", "in-progress")], 1))
        self.assertEqual(fx.branch("demo")["status"], "new", "the published version can still be built")
        # An older copy on this PC with an uncommitted file doesn't hide what the cloud agent said last.
        git(fx.root, "fetch", "-q")
        git(fx.root, "checkout", "-q", "-b", "feature/demo", "origin/review/demo")
        fx.write("notes.txt", "x")
        self.assertEqual(fx.both("demo"), "Building, gate 3 of 6")


class StaleStatusTests(unittest.TestCase):
    def test_code_after_approval_and_work_after_the_last_status(self):
        fx = StatusFixture(self)
        rel = "docs/features/demo/progress.json"
        git(fx.root, "checkout", "-q", "-b", "feature/demo")
        path = fx.write(rel, progress("demo", stage="approved", updated=utc()))
        fx.commit("Approved")
        self.assertEqual(fx.both("demo"), "Approved")
        with open(path, "rb") as f:
            before = f.read()
        code = fx.write("Scripts/Demo.cs", "code")
        shown = fx.row("demo")["shown"]
        self.assertEqual((shown["stage"], shown["fromGit"]), ("building", True), "an uncommitted change counts")
        fx.commit("Code")
        self.assertTrue(fx.row("demo")["shown"]["fromGit"], "a committed one too")
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before, "the agent's file is unchanged")
        # The commit is now, and so is the edited file.
        for minutes, late in ((29, False), (31, True)):
            fx.write(rel, progress("demo", updated=utc(minutes * 60)))
            self.assertEqual(fx.row("demo")["shown"]["stale"], late, minutes)
        fx.write(rel, progress("demo", updated=utc()))
        self.assertFalse(fx.row("demo")["shown"]["stale"])
        fx.write("Scripts/Demo.cs", "more")
        os.utime(code, (time.time() + 31 * 60,) * 2)
        self.assertTrue(fx.row("demo")["shown"]["stale"], "an uncommitted edit is work")
        # Main merged into a branch is not the branch's own code.
        fx.commit("Keep")
        fx.write("Scripts/Main.cs", "main", fx.agent)
        fx.commit("Code on main", fx.agent)
        git(fx.agent, "push", "-q", "origin", "main")
        git(fx.root, "checkout", "-q", "-b", "feature/last", "main")
        fx.write("docs/features/last/progress.json", progress("last", stage="approved", updated=utc()))
        fx.commit("Approved")
        git(fx.root, "pull", "-q", "--no-rebase", "--no-edit", "origin", "main")
        fx.refresh()
        self.assertEqual(fx.both("last"), "Approved")
        # Nor is the merge the branch's own work: here the merge is 31 minutes newer than the status, and the commit isn't.
        late = {**os.environ, "GIT_COMMITTER_DATE": f"{int(time.time()) + 31 * 60} +0000"}
        fx.write("docs/features/last/progress.json", progress("last", updated=utc()))
        fx.commit("Building")
        subprocess.run(["git", "merge", "-q", "--no-ff", "-m", "Merge", "feature/demo"], cwd=fx.root, env=late, check=True)
        self.assertFalse(fx.row("last")["shown"]["stale"])

    def test_a_commit_of_main_is_not_shown_as_the_branch_s_own(self):
        fx = StatusFixture(self)
        git(fx.root, "checkout", "-q", "-b", "feature/demo")
        fx.write("docs/features/demo/progress.json", progress("demo", stage="designing"))
        self.assertIsNone(fx.row("demo")["local"]["lastCommit"])


class RoadmapTests(unittest.TestCase):
    def on_main(self, fx, files, message="On main"):
        git(fx.agent, "checkout", "-q", "main")
        git(fx.agent, "pull", "-q", "--ff-only", "origin", "main")
        for rel, text in files.items():
            fx.write(rel, text, fx.agent)
        fx.commit(message, fx.agent)
        git(fx.agent, "push", "-q", "origin", "main")
        fx.refresh()

    def test_order_marks_and_prompts(self):
        fx = StatusFixture(self)
        self.on_main(fx, {"docs/features/first/progress.json": progress("first", title=None, stage="parked", reason="After the demo"),
                          "docs/features/early/progress.json": progress("early", stage="approved")})
        epic = fx.roadmap()["epics"][0]
        self.assertEqual([(f["slug"], f["shown"]["stage"], f["next_up"]) for f in epic["features"]],
                         [("first", "parked", False), ("demo", "planned", True), ("last", "planned", False)])
        self.assertEqual((epic["features"][0]["shown"]["reason"], epic["features"][0]["title"]), ("After the demo", "First"))
        self.assertEqual([(f["slug"], f["shown"]["stage"]) for f in fx.roadmap()["other"]], [("early", "approved")])
        self.assertEqual(fx.rows("early"), [], "only a file on main: on the roadmap alone")
        prompt = epic["features"][1]["prompt"]
        for part in ('"The demo" (slug: demo)', "feature-design", "docs/epics/epic.md", "feature/demo", "feature.py demo designing --session"):
            self.assertIn(part, prompt)
        # Started: no prompt. Blocked: the reason stays beside the stage.
        git(fx.root, "checkout", "-q", "-b", "feature/demo")
        fx.command("demo", "building", "--gate", "2", "--session", "S")
        fx.command("demo", "--blocked", "Needs art")
        entry = fx.entry("demo")
        self.assertEqual((entry["prompt"], entry["shown"]["blocked"], fx.both("demo")), (None, "Needs art", "Building, gate 3 of 6"))
        self.assertTrue(fx.entry("last")["next_up"])
        # Dropped with a branch: in its own list in Builds.
        fx.command("demo", "dropped", "--reason", "Not fun", "--session", "S")
        fx.commit("Drop it")
        self.assertEqual((fx.rows("demo"), fx.both("demo")), ([("demo", "stopped")], "Dropped"))

    def test_small_changes_have_their_own_list(self):
        fx = StatusFixture(self)
        fx.feature("tidy", kind="small-change")
        self.assertEqual(fx.rows("tidy"), [("tidy", "in-progress")])
        fx.publish("tidy")
        fx.merge("tidy")
        self.assertEqual(fx.rows("tidy"), [("tidy", "small-change")])
        self.assertNotIn("tidy", [f["slug"] for f in fx.roadmap()["other"]])

    def extra_roadmap(self):
        """A fixture whose settings name a roadmap in another folder, and a function that writes that file."""
        folder = tempfile.mkdtemp(prefix="roadmap-test-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "roadmap.json")
        settings = {"moreRoadmaps": [{"path": path, "pages": "https://example.invalid/repo/"}]}
        fx = StatusFixture(self, config_overrides={**settings, "pollSeconds": 3600})
        fx.write("tools/review.config.json", json.dumps({"projectName": "Game", "projectKey": "game", **settings}))

        def write(*epics):
            with open(path, "w", encoding="utf-8") as f:
                f.write(json.dumps({"schema": 1, "epics": list(epics)}))
        return fx, path, write

    def test_a_roadmap_in_another_folder(self):
        fx, path, write = self.extra_roadmap()
        infra = {"id": "infra", "title": "Infrastructure", "page": "docs/epics/infra.md",
                 "features": [{"slug": "board", "title": "A board", "summary": "All work"}]}
        write(infra)
        body = fx.roadmap()
        self.assertEqual(([e["id"] for e in body["epics"]], body["error"]), (["epic", "infra"], None))
        self.assertEqual([e["page"] for e in body["epics"]], ["docs/epics/epic.md", "https://example.invalid/repo/docs/epics/infra.md"])
        self.assertIn("Its plan: https://example.invalid/repo/docs/epics/infra.md", body["epics"][1]["features"][0]["prompt"])
        self.assertIn("Planned           board", fx.command())
        self.assertIn("A board: Designing", fx.command("board", "designing", "--session", "S"))

        def stored():
            plan = fx.get("/api/v1/projects/game/roadmap")[1]
            return {e["key"]: [f["slug"] for f in e["features"]] for e in plan["epics"]}
        fx.roadmap()
        self.assertEqual(stored()["infra"], ["board"])

        # A change is picked up with no restart. A name used twice is reported, and the project's own entry wins.
        write({**infra, "features": infra["features"] + [{"slug": "demo", "title": "Again", "summary": "Twice"}]},
              {**infra, "id": "epic", "features": []})
        body = fx.roadmap()
        self.assertEqual([[f["slug"] for f in e["features"]] for e in body["epics"]], [["first", "demo", "last"], ["board"]])
        self.assertIn('the feature "demo" is already on a roadmap', body["error"])
        self.assertIn('the epic "epic" is already on a roadmap', body["error"])

        # While the file can't be read, the rest shows and the database keeps what it had.
        for broken in ("{broken", None):
            if broken is None:
                os.remove(path)
            else:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(broken)
            body = fx.roadmap()
            self.assertEqual([e["id"] for e in body["epics"]], ["epic"])
            self.assertIn(path, body["error"])
            self.assertEqual(stored()["infra"], ["board"])
        self.assertIn("The demo: Designing", fx.command("demo", "designing", "--session", "S"))
        done = subprocess.run([sys.executable, COMMAND, "--root", fx.root, "other", "designing", "--session", "S"],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 1)
        self.assertIn(f"{path} could not be read.", done.stderr)

    def test_a_broken_or_missing_roadmap_is_reported(self):
        fx = StatusFixture(self)
        self.on_main(fx, {"docs/roadmap.json": "{broken"})
        body = fx.roadmap()
        self.assertEqual(body["epics"], [])
        self.assertIn("can't be used", body["error"])
        plain = LocalFixture(self)
        self.assertIn("not on main yet", plain.get("/api/review/roadmap")[1]["error"])

    def test_the_command_lists_what_the_pages_show(self):
        fx = StatusFixture(self)
        fx.push_review("ready")
        fx.push_review("over")
        fx.refresh()
        fx.merge("over")
        fx.cloud("cloudy", {"Scripts/X.cs": "x"})
        git(fx.root, "checkout", "-q", "-b", "feature/demo")
        fx.command("demo", "building", "--gate", "2", "--next", "Run it", "--session", "S")
        git(fx.root, "fetch", "-q")
        out = fx.command()
        listed = [line + " " for line in out.splitlines() if line.startswith("  ")]
        body = fx.roadmap()
        for f in [f for e in body["epics"] for f in e["features"]] + body["other"]:
            line = next(x for x in listed if f" {f['slug']} " in x)
            self.assertTrue(line.strip().startswith(f["shown"]["label"]), line)
        self.assertEqual(len(listed), 6)
        self.assertIn("The demo, gate 3 of 6. Next: Run it", out)
        # In a clone that has only the pushed branches, such as a cloud computer.
        cloud = os.path.join(fx.dir, "cloud")
        git(fx.dir, "clone", "-q", fx.remote, cloud)
        out = fx.command(folder=cloud)
        self.assertRegex(out, r"Building +cloudy .*On GitHub")
        self.assertRegex(out, r"Ready for review +ready ")
        self.assertRegex(out, r"Planned +demo +The demo")

    def test_new_routes_change_nothing_in_the_main_folder(self):
        fx = StatusFixture(self, config_overrides={"pollSeconds": 3600})
        fx.cloud("demo", {"docs/features/demo/design.html": "x"})
        fx.feature("last")
        fx.write("README.md", "changed")

        def snapshot():
            with open(os.path.join(fx.root, ".git", "index"), "rb") as f:
                index = f.read()
            return index, git(fx.root, "for-each-ref"), git(fx.root, "rev-parse", "HEAD"), sorted(os.listdir(os.path.join(fx.root, ".git")))
        before = snapshot()
        for path in ("/api/review/roadmap", "/api/review/remote/demo", "/remote-files/demo/design.html", "/api/review/local/last"):
            self.assertEqual(fx.get(path)[0], 200, path)
            self.assertEqual(fx.get(path, {"Host": "evil.example"})[0], 403, path)
        fx.command()
        self.assertEqual(snapshot(), before)


if __name__ == "__main__":
    unittest.main()
