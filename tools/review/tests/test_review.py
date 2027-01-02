"""Tests for the Builds dashboard.

They drive the real HTTP server against throwaway git repos, with a stub (stub.py) in place of dotnet and Godot.
Run from the repo root: python -m unittest discover -s tools/review/tests -t tools
"""
import json
import os
import re
import shutil
import stat
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)

import docs_server  # noqa: E402
from review import manifest as mf  # noqa: E402
from review import status as st  # noqa: E402
from review.config import Config  # noqa: E402
from review.features import is_dashboard_roadmap, join_roadmaps  # noqa: E402
from review.gitops import GitError  # noqa: E402

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STUB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stub.py")
PY = sys.executable


def setUpModule():
    for key, value in {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
                       "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid",
                       "GIT_CONFIG_NOSYSTEM": "1"}.items():
        os.environ[key] = value


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def manifest(slug, **overrides):
    data = {
        "schema": 1, "slug": slug, "title": f"Feature {slug}",
        "acceptancePage": f"docs/features/{slug}/acceptance.html",
        "acceptanceTests": ["demo_route"],
        "demoSlice": {"room": "res://Scenes/Rooms/BreachCompound.tscn", "entry": "from_hub"},
        "host": {"commit": "abc1234", "ranAt": "2026-12-26T00:00:00Z",
                 "results": f"docs/features/{slug}/review/host-results.json"},
        "publisher": {"kind": "remote", "session": "Duet: demo"},
    }
    data.update(overrides)
    return data


def remove_read_only(remove, path, _):
    """Git marks its object files read-only, which stops Windows from deleting them."""
    try:
        os.chmod(path, stat.S_IWRITE)
        remove(path)
    except OSError:
        pass


class Fixture:
    """A bare remote, Duncan's main checkout (the server's root) and an agent's clone that pushes review branches."""

    def __init__(self, test, config_overrides=None, setup=True):
        self.dir = tempfile.mkdtemp(prefix="review-test-")
        test.addCleanup(self.close)
        self.remote = os.path.join(self.dir, "remote.git")
        self.root = os.path.join(self.dir, "repo")
        self.agent = os.path.join(self.dir, "agent")
        self.record = os.path.join(self.dir, "record.jsonl")
        self.fail_flag = os.path.join(self.dir, "fail.flag")
        os.environ["STUB_RECORD"] = self.record
        os.environ["STUB_FAIL_FLAG"] = self.fail_flag
        os.environ.pop("GODOT_BIN", None)
        # Never the real work database.
        self.work_home = os.path.join(self.dir, "agent-work")
        os.environ["AGENT_WORK_HOME"] = self.work_home

        git(self.dir, "init", "-q", "--bare", "-b", "main", self.remote)
        git(self.dir, "init", "-q", "-b", "main", self.agent)
        with open(os.path.join(self.agent, ".gitignore"), "w") as f:
            f.write("TestResults/\n")
        with open(os.path.join(self.agent, "README.md"), "w") as f:
            f.write("game\n")
        git(self.agent, "add", "-A")
        git(self.agent, "commit", "-q", "-m", "base")
        git(self.agent, "remote", "add", "origin", self.remote)
        git(self.agent, "push", "-q", "origin", "main")
        git(self.dir, "clone", "-q", self.remote, self.root)

        self.config = {
            "reviewHome": "../review-home",
            "projectKey": "game",
            "pollSeconds": 1,
            "networkTimeoutSeconds": 20,
            "godotBin": STUB,
            "claudeCommand": [],  # no test runs the real program
            "prepare": [[PY, "{godot}", "import", "{worktree}"]],
            "build": [PY, STUB, "build"],
            "listTests": [PY, STUB, "list"],
            "tests": {"quick": [PY, STUB, "quick"], "full": [PY, STUB, "full"],
                      "named": [PY, STUB, "named", "--tests", "{tests}"]},
            "play": [PY, "{godot}", "game", "start"],
            "playDemo": [PY, "{godot}", "game", "--start-room={room}", "--start-entry={entry}"],
        }
        self.config.update(config_overrides or {})
        self.config_path = os.path.join(self.dir, "review.config.json")
        with open(self.config_path, "w") as f:
            json.dump(self.config, f)

        self.start()
        self.home = os.path.join(self.dir, "review-home")
        self.clone = os.path.join(self.home, "repo")
        if setup:
            status, body = self.post("/api/review/setup")
            assert status == 202, body
            assert self.wait_job()["state"] == "passed"

    def start(self, poll=True):
        """poll: whether the dashboard also refreshes by itself, which takes waiting reports in at any moment."""
        self.port = free_port()
        self.httpd, self.service = docs_server.make_server(self.root, self.port, self.config_path, poll=poll)
        self.httpd.projects.fresh = True  # every answer reads again, so a test sees what it just did
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.token = self.get("/api/review/token")[1]["token"]

    def stop(self):
        self.service.stop()
        self.httpd.shutdown()
        self.httpd.server_close()

    def close(self):
        if self.service:
            self.service.stop()
            job = self.service.runner.busy_with()
            if job:
                job.cancel()
            for proc in self.service.games.procs.values():
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        self.httpd.shutdown()
        self.httpd.server_close()
        shutil.rmtree(self.dir, onerror=remove_read_only)

    # The agent's side

    def push_review(self, slug, data=None, files=None, base="main"):
        git(self.agent, "checkout", "-q", "-B", f"feature/{slug}", base)
        folder = os.path.join(self.agent, "docs", "features", slug)
        os.makedirs(os.path.join(folder, "review"), exist_ok=True)
        with open(os.path.join(folder, "review.json"), "w") as f:
            json.dump(data if data is not None else manifest(slug), f)
        with open(os.path.join(folder, "review", "host-results.json"), "w") as f:
            json.dump({"tests": [{"scenario": "demo_route", "passed": True, "ticks": 10, "failures": []}]}, f)
        with open(os.path.join(folder, "acceptance.html"), "w") as f:
            f.write("<!DOCTYPE html><title>Acceptance</title><p>ok</p>")
        for rel, text in (files or {}).items():
            full = os.path.join(self.agent, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w") as f:
                f.write(text)
        git(self.agent, "add", "-A")
        git(self.agent, "commit", "-q", "-m", f"Work on {slug}")
        git(self.agent, "push", "-q", "-f", "origin", f"feature/{slug}:review/{slug}")
        git(self.agent, "checkout", "-q", "main")

    # HTTP

    def request(self, method, path, body=None, headers=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                ctype = resp.headers.get("Content-Type", "")
                return resp.status, json.loads(raw) if ctype.startswith("application/json") else raw, resp.headers
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw), e.headers
            except ValueError:
                return e.code, raw, e.headers

    def get(self, path, headers=None):
        status, body, _ = self.request("GET", path, headers=headers)
        return status, body

    def post(self, path, body=None, headers=None):
        h = {"Origin": f"http://127.0.0.1:{self.port}", "X-Review-Token": self.token,
             "Content-Type": "application/json"}
        h.update(headers or {})
        status, data, _ = self.request("POST", path, body if body is not None else {}, h)
        return status, data

    def refresh(self):
        return self.post("/api/review/refresh")

    def branch(self, slug):
        return self.get(f"/api/review/branches/{slug}")[1]

    def listed(self):
        return {b["slug"]: b for b in self.get("/api/review/branches")[1]["branches"]}

    def wait_job(self, timeout=60):
        end = time.time() + timeout
        while time.time() < end:
            job = self.get("/api/review/job")[1]["job"]
            if job and job["state"] != "running":
                time.sleep(0.2)
                return job
            time.sleep(0.1)
        raise AssertionError("job did not finish")

    def calls(self):
        if not os.path.exists(self.record):
            return []
        with open(self.record) as f:
            return [json.loads(line) for line in f if line.strip()]


class EndToEndTests(unittest.TestCase):
    def test_end_to_end(self):
        fx = Fixture(self)
        fx.push_review("demo")

        # AC-01: the poller lists the new branch within one poll, without any button.
        deadline = time.time() + 5
        while "demo" not in fx.listed() and time.time() < deadline:
            time.sleep(0.2)
        row = fx.listed()["demo"]
        self.assertEqual(row["status"], "new")
        self.assertEqual(row["title"], "Feature demo")
        self.assertTrue(row["host"])
        self.assertEqual(row["publisher"], {"kind": "remote", "session": "Duet: demo"})
        self.assertEqual(row["sync"], {"ahead": 1, "behind": 0})
        self.assertEqual(fx.calls(), [], "nothing from the branch runs before a button is pressed")

        detail = fx.branch("demo")
        self.assertEqual(detail["commits"][0]["subject"], "Work on demo")
        self.assertEqual(detail["hostResults"]["tests"][0]["scenario"], "demo_route")

        # Pull and build: worktree, prepare (import), build and test list.
        status, _ = fx.post("/api/review/branches/demo/pull")
        self.assertEqual(status, 202)
        job = fx.wait_job()
        self.assertEqual(job["state"], "passed", job)
        worktree = os.path.join(fx.home, "branches", "demo")
        self.assertTrue(os.path.isfile(os.path.join(worktree, "docs", "features", "demo", "review.json")))
        calls = fx.calls()
        self.assertEqual([c["args"][0] for c in calls], ["import", "build", "list"])
        self.assertTrue(all(os.path.samefile(c["cwd"], worktree) for c in calls))
        self.assertEqual(calls[0]["args"][1], worktree)
        self.assertEqual(calls[1]["godot"], STUB)
        detail = fx.branch("demo")
        self.assertEqual(detail["status"], "built")
        self.assertEqual([t["name"] for t in detail["tests"]], ["demo_route", "other_test", "range_manual"])
        self.assertEqual(detail["tests"][0], {"name": "demo_route", "kind": "scenario", "suites": ["quick", "full"],
                                              "description": "Walks the demo route"})
        self.assertEqual(detail["tests"][2]["suites"], ["manual-only"])

        # AC-04: acceptance runs the named command with the manifest's tests.
        fx.post("/api/review/branches/demo/run", {"suite": "acceptance"})
        self.assertEqual(fx.wait_job()["state"], "passed")
        self.assertEqual(fx.calls()[-1]["args"], ["named", "--tests", "demo_route"])
        detail = fx.branch("demo")
        self.assertEqual(detail["status"], "tests-passed")
        self.assertEqual(detail["results"]["acceptance"]["tests"][0]["ticks"], 42)

        for suite, expected in (("quick", ["quick"]), ("full", ["full"])):
            fx.post("/api/review/branches/demo/run", {"suite": suite})
            fx.wait_job()
            self.assertEqual(fx.calls()[-1]["args"], expected)
        fx.post("/api/review/branches/demo/run", {"suite": "named", "tests": ["other_test"]})
        fx.wait_job()
        self.assertEqual(fx.calls()[-1]["args"], ["named", "--tests", "other_test"])
        self.assertEqual(fx.post("/api/review/branches/demo/run", {"suite": "named", "tests": ["nope"]})[0], 400)

        # Play: demo slice passes the manifest's room and entry; the normal start passes none.
        os.environ["STUB_GAME_SECONDS"] = "0"
        status, result = fx.post("/api/review/branches/demo/play", {"mode": "demo"})
        self.assertEqual(status, 200, result)
        time.sleep(1)
        self.assertEqual(fx.calls()[-1]["args"], ["game", "--start-room=res://Scenes/Rooms/BreachCompound.tscn",
                                                  "--start-entry=from_hub"])
        fx.post("/api/review/branches/demo/play", {"mode": "start"})
        time.sleep(1)
        self.assertEqual(fx.calls()[-1]["args"], ["game", "start"])

        # Marks and notes. Notes land on the remote review branch.
        fx.post("/api/review/branches/demo/mark", {"playtested": True})
        self.assertEqual(fx.branch("demo")["status"], "playtested")
        status, result = fx.post("/api/review/branches/demo/notes", {"text": "The silencer is hard to spot."})
        self.assertEqual((status, result), (200, {"sent": True}))
        notes = git(fx.dir, "--git-dir", fx.remote, "show", "review/demo:docs/features/demo/playtest-notes.md")
        self.assertIn("The silencer is hard to spot.", notes)
        self.assertEqual(git(fx.dir, "--git-dir", fx.remote, "log", "-1", "--format=%s", "review/demo"),
                         "Playtest notes: demo")
        detail = fx.branch("demo")
        self.assertEqual(detail["status"], "playtested", "a notes commit doesn't make the branch look updated")

        # AC-17: a commit on main shows as behind 1.
        with open(os.path.join(fx.agent, "MAIN.md"), "w") as f:
            f.write("main moved\n")
        git(fx.agent, "add", "-A")
        git(fx.agent, "commit", "-q", "-m", "main moves on")
        git(fx.agent, "push", "-q", "origin", "main")
        fx.refresh()
        self.assertEqual(fx.listed()["demo"]["sync"]["behind"], 1)

        # AC-06: the agent force-pushes a new version; the branch shows Updated with stale results,
        # and Pull keeps a local commit made since the last pull.
        with open(os.path.join(worktree, "docs", "features", "demo", "local.md"), "w") as f:
            f.write("mine\n")
        status, body = fx.post("/api/review/branches/demo/pull")
        self.assertEqual((status, body.get("error")), (409, "uncommitted changes"))
        fx.post("/api/review/branches/demo/commit", {"message": "My local edit"})
        fx.push_review("demo", files={"src.txt": "version 2"})
        fx.refresh()
        self.assertEqual(fx.listed()["demo"]["status"], "updated")
        status, _ = fx.post("/api/review/branches/demo/pull")
        self.assertEqual(status, 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        self.assertTrue(os.path.isfile(os.path.join(worktree, "src.txt")))
        self.assertTrue(os.path.isfile(os.path.join(worktree, "docs", "features", "demo", "local.md")))
        self.assertEqual([c["subject"] for c in fx.branch("demo")["localCommits"]], ["My local edit"])

        # AC-07: Discard asks about unsent commits, leaves the remote alone, and delete-remote needs the name.
        self.assertEqual(fx.post("/api/review/branches/demo/discard")[1]["error"], "unsent commits")
        self.assertEqual(fx.post("/api/review/branches/demo/discard", {"force": True})[0], 200)
        self.assertFalse(os.path.exists(worktree))
        self.assertIn("review/demo", git(fx.dir, "--git-dir", fx.remote, "branch", "--list", "review/demo"))
        self.assertEqual(fx.post("/api/review/branches/demo/delete-remote", {"confirm": "wrong"})[0], 400)
        self.assertEqual(fx.post("/api/review/branches/demo/delete-remote", {"confirm": "demo"})[0], 200)
        self.assertEqual(git(fx.dir, "--git-dir", fx.remote, "branch", "--list", "review/demo"), "")


class SecurityTests(unittest.TestCase):
    def test_security(self):
        fx = Fixture(self)
        fx.push_review("demo")
        fx.refresh()
        posts = ["refresh", "job/cancel"] + [f"branches/demo/{a}" for a in
                                             ("pull", "run", "play", "mark", "notes", "commit", "throw-away",
                                              "discard", "delete-remote")]
        bad = [
            {"X-Review-Token": "wrong"},
            {"X-Review-Token": ""},
            {"Origin": "http://evil.example"},
            {"Origin": ""},
            {"Content-Type": "text/plain"},
        ]
        for route in posts:
            for headers in bad:
                status, body = fx.post("/api/review/" + route, {"suite": "quick"}, headers)
                self.assertIn(status, (403, 415), (route, headers, body))
        self.assertEqual(fx.calls(), [], "no refused request ran anything")
        self.assertEqual(fx.get("/api/review/job")[1]["job"]["kind"], "setup", "no job started after setup")

        # DNS rebinding: any other Host is refused, for the API and for static files.
        for path in ("/api/review/token", "/api/review/branches", "/README.md"):
            self.assertEqual(fx.get(path, {"Host": f"evil.example:{fx.port}"})[0], 403)
        self.assertEqual(fx.get("/README.md")[0], 200)
        self.assertEqual(fx.get(f"/README.md", {"Host": f"localhost:{fx.port}"})[0], 200)

        # AC-09: branch files come from git with a sandbox CSP.
        status, body, headers = fx.request("GET", "/review-files/demo/acceptance.html")
        self.assertEqual(status, 200)
        self.assertIn(b"Acceptance", body)
        self.assertTrue(headers["Content-Security-Policy"].startswith("sandbox"))

        # AC-15: traversal and private paths are refused.
        for path in ("/review-files/demo/../review.json", "/review-files/demo/%2e%2e/x",
                     "/review-files/demo/a%5Cb", "/review-files/demo/C:/x", "/review-files/demo//etc/passwd",
                     "/review-files/demo/%2F..%2Fx", "/review-files/..%2Fdemo/x", "/TestResults/review/state.json",
                     "/testresults/Review/state.json"):
            status = fx.request("GET", path)[0]
            self.assertIn(status, (400, 403, 404), path)
        os.makedirs(os.path.join(fx.root, "TestResults", "review"), exist_ok=True)
        self.assertEqual(fx.request("GET", "/TestResults/review/state.json")[0], 404)
        with open(os.path.join(fx.home, "state", "state.json")) as f:
            self.assertNotIn(fx.token, f.read(), "the token is never written to state")


class ManifestTests(unittest.TestCase):
    def test_manifest_rules(self):
        good = json.dumps(manifest("demo"))
        self.assertEqual(mf.parse(good, "demo")["acceptanceTests"], ["demo_route"])
        cases = {
            "slug mismatch": manifest("other"),
            "bad test": manifest("demo", acceptanceTests=["demo;rm"]),
            "room outside Scenes": manifest("demo", demoSlice={"room": "res://Data/x.tscn"}),
            "room traversal": manifest("demo", demoSlice={"room": "res://Scenes/../x.tscn"}),
            "bad entry": manifest("demo", demoSlice={"room": "res://Scenes/a.tscn", "entry": "a b"}),
            "page outside feature": manifest("demo", acceptancePage="docs/features/other/a.html"),
            "page traversal": manifest("demo", acceptancePage="docs/features/demo/../../x.html"),
            "host results outside": manifest("demo", host={"results": "../secret.json"}),
            "schema": manifest("demo", schema=2),
            "publisher kind": manifest("demo", publisher={"kind": "cloud", "session": "a"}),
            "publisher session missing": manifest("demo", publisher={"kind": "local"}),
            "publisher session markup": manifest("demo", publisher={"kind": "remote", "session": "<b>x</b>"}),
            "publisher session too long": manifest("demo", publisher={"kind": "remote", "session": "a" * 81}),
            "publisher not object": manifest("demo", publisher="local"),
        }
        for name, data in cases.items():
            with self.assertRaises(mf.ManifestError, msg=name):
                mf.parse(json.dumps(data), "demo")
        for slug in ("con", "nul", "com1", "lpt9", "Bad", "-x", "a" * 64, "a/b"):
            self.assertFalse(mf.valid_slug(slug), slug)
        self.assertTrue(mf.valid_slug("weapon-bench"))
        older = manifest("demo"); del older["publisher"]
        self.assertIsNone(mf.parse(json.dumps(older), "demo")["publisher"], "older manifests without a publisher still load")
        named = mf.parse(json.dumps(manifest("demo", publisher={"kind": "remote", "session": "Duet: weapon bench"})), "demo")
        self.assertEqual(named["publisher"], {"kind": "remote", "session": "Duet: weapon bench"})

    def test_invalid_branch_runs_nothing(self):
        fx = Fixture(self)
        fx.push_review("demo", data=manifest("demo", acceptanceTests=["bad name"]))
        fx.refresh()
        self.assertEqual(fx.listed()["demo"]["status"], "invalid")
        status, body = fx.post("/api/review/branches/demo/pull")
        self.assertEqual(status, 409, body)
        fx.push_review("Bad")
        fx.refresh()
        self.assertEqual(fx.listed()["Bad"]["status"], "invalid")
        self.assertEqual(fx.post("/api/review/branches/Bad/pull")[0], 400)
        self.assertEqual(fx.calls(), [])


class JobTests(unittest.TestCase):
    def test_one_job_at_a_time_and_cancel_ends_the_tree(self):
        fx = Fixture(self, {"tests": {"quick": [PY, STUB, "quick"], "full": [PY, STUB, "slow"],
                                      "named": [PY, STUB, "named", "--tests", "{tests}"]}})
        pid_file = os.path.join(fx.dir, "child.pid")
        os.environ["STUB_CHILD_PID"] = pid_file
        fx.push_review("demo")
        fx.refresh()
        fx.post("/api/review/branches/demo/pull")
        fx.wait_job()
        self.assertEqual(fx.post("/api/review/branches/demo/run", {"suite": "full"})[0], 202)
        status, body = fx.post("/api/review/branches/demo/run", {"suite": "quick"})
        self.assertEqual((status, body["error"]), (409, "busy"))
        deadline = time.time() + 10
        while not os.path.exists(pid_file) and time.time() < deadline:
            time.sleep(0.1)
        child = int(open(pid_file).read())
        self.assertEqual(fx.post("/api/review/job/cancel")[0], 200)
        job = fx.wait_job()
        self.assertEqual(job["state"], "cancelled")
        deadline = time.time() + 10  # a busy PC can take a while to end a process that would otherwise sleep for 60 s
        while pid_alive(child) and time.time() < deadline:
            time.sleep(0.2)
        self.assertFalse(pid_alive(child), "cancel ends the child process too")


class EdgeCaseTests(unittest.TestCase):
    def test_edge_cases(self):
        fx = Fixture(self)
        fx.push_review("demo")
        fx.push_review("gone")

        # Refresh lists new branches at once.
        status, body = fx.refresh()
        self.assertEqual({b["slug"] for b in body["branches"]}, {"demo", "gone"})

        # A failed build shows Build failed and keeps the log.
        open(fx.fail_flag, "w").close()
        fx.post("/api/review/branches/demo/pull")
        self.assertEqual(fx.wait_job()["state"], "failed")
        detail = fx.branch("demo")
        self.assertEqual(detail["status"], "build-failed")
        self.assertIn("stub failure", "\n".join(detail["lastLog"]))
        os.remove(fx.fail_flag)
        fx.post("/api/review/branches/demo/pull")
        self.assertEqual(fx.wait_job()["state"], "passed")

        # A running game blocks Pull and Discard.
        os.environ["STUB_GAME_SECONDS"] = "30"
        self.assertEqual(fx.post("/api/review/branches/demo/play", {"mode": "start"})[0], 200)
        self.assertEqual(fx.post("/api/review/branches/demo/pull")[1]["error"], "game running: close the game first")
        self.assertEqual(fx.post("/api/review/branches/demo/discard")[0], 409)
        fx.service.games.procs["demo"].kill()
        fx.service.games.procs["demo"].wait()

        # A branch deleted on the remote, but pulled here, shows Gone.
        fx.post("/api/review/branches/gone/pull")
        fx.wait_job()
        git(fx.agent, "push", "-q", "origin", "--delete", "review/gone")
        fx.refresh()
        self.assertEqual(fx.listed()["gone"]["status"], "gone")

        # A rejected notes push leaves the note committed locally and unsent, with the error.
        hook = os.path.join(fx.remote, "hooks", "pre-receive")
        with open(hook, "w") as f:
            f.write("#!/bin/sh\necho refused >&2\nexit 1\n")
        os.chmod(hook, 0o755)
        status, body = fx.post("/api/review/branches/demo/notes", {"text": "note"})
        if os.name != "nt":
            self.assertEqual(body["sent"], False)
            self.assertEqual(len(fx.branch("demo")["localCommits"]), 1)
            os.remove(hook)
            self.assertEqual(fx.post("/api/review/branches/demo/notes", {"retry": True})[1], {"sent": True})

        # A missing remote keeps the list, with the error and the last check time.
        shutil.move(fx.remote, fx.remote + ".moved")
        fx.refresh()
        body = fx.get("/api/review/branches")[1]
        self.assertIn("demo", {b["slug"] for b in body["branches"]})
        self.assertTrue(body["fetchError"])
        self.assertIsNotNone(body["lastChecked"])
        shutil.move(fx.remote + ".moved", fx.remote)

        # A job saved as running is shown as interrupted after a restart.
        fx.service.state.update("demo", lastJob={"kind": "tests", "state": "running"})
        from review.state import State
        reloaded = State(fx.service.config.state_dir)
        self.assertEqual(reloaded.branch("demo")["lastJob"]["state"], "interrupted")


class BranchSafetyTests(unittest.TestCase):
    def test_branch_safety(self):
        fx = Fixture(self)
        # Duncan's main checkout is on another branch with uncommitted work.
        git(fx.root, "checkout", "-q", "-b", "my-work")
        with open(os.path.join(fx.root, "README.md"), "a") as f:
            f.write("uncommitted edit\n")
        def main_state():
            return (git(fx.root, "rev-parse", "--abbrev-ref", "HEAD"), git(fx.root, "rev-parse", "HEAD"),
                    git(fx.root, "status", "--porcelain"), git(fx.root, "for-each-ref"),
                    git(fx.root, "worktree", "list", "--porcelain"))
        before = main_state()

        fx.push_review("demo")
        fx.refresh()
        fx.post("/api/review/branches/demo/pull")
        fx.wait_job()
        fx.post("/api/review/branches/demo/run", {"suite": "acceptance"})
        fx.wait_job()
        fx.post("/api/review/branches/demo/notes", {"text": "n"})
        worktree = os.path.join(fx.home, "branches", "demo")

        # Uncommitted work in the review folder blocks Pull, Discard and notes until committed or thrown away.
        with open(os.path.join(worktree, "README.md"), "a") as f:
            f.write("review edit\n")
        for action in ("pull", "discard", "notes"):
            status, body = fx.post(f"/api/review/branches/demo/{action}", {"text": "x"})
            self.assertEqual((status, body.get("error")), (409, "uncommitted changes"), action)
            self.assertEqual(body["files"], ["README.md"])
        self.assertEqual(fx.post("/api/review/branches/demo/throw-away", {})[0], 400)
        self.assertEqual(fx.post("/api/review/branches/demo/throw-away", {"confirm": True})[0], 200)
        self.assertEqual(fx.branch("demo")["uncommitted"], [])

        # The main checkout is exactly as it was.
        self.assertEqual(before, main_state(), "the main clone's branch, files, refs and worktrees are untouched")

        # A review branch checked out in another folder is refused.
        fx.push_review("other")
        fx.refresh()
        elsewhere = os.path.join(fx.dir, "elsewhere")
        git(fx.clone, "worktree", "add", "-q", "-b", "review/other", elsewhere, "origin/review/other")
        status, body = fx.post("/api/review/branches/other/pull")
        self.assertEqual(status, 409)
        self.assertIn("checked out in another folder", body["error"])

        # Pushes never force: when the remote diverged and the rebase can't apply, the note stays unsent.
        git(fx.agent, "checkout", "-q", "-B", "conflict", "main")
        notes = os.path.join(fx.agent, "docs", "features", "demo", "playtest-notes.md")
        os.makedirs(os.path.dirname(notes), exist_ok=True)
        with open(notes, "w") as f:
            f.write("rewritten by the agent\n")
        git(fx.agent, "add", "-A")
        git(fx.agent, "commit", "-q", "-m", "rewrite")
        git(fx.agent, "push", "-q", "-f", "origin", "conflict:review/demo")
        git(fx.agent, "checkout", "-q", "main")
        status, body = fx.post("/api/review/branches/demo/notes", {"text": "second note"})
        self.assertEqual(body["sent"], False)
        self.assertEqual(git(fx.dir, "--git-dir", fx.remote, "log", "-1", "--format=%s", "review/demo"), "rewrite")


def pid_alive(pid):
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:
        # A killed child whose parent is gone may linger as a zombie until reaped.
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split()[2] != "Z"
    except OSError:
        return False



class RecordTests(unittest.TestCase):
    """A project's own records agree with each other, so the pages, the command and the docs say the same.

    This repo's by default. RECORDS_ROOT names another project's folder.
    """
    REPO = os.path.abspath(os.environ.get("RECORDS_ROOT") or os.path.dirname(TOOLS))

    def read(self, *parts):
        with open(os.path.join(self.REPO, *parts), encoding="utf-8") as f:
            return f.read()

    def roadmap(self):
        epics, error = st.parse_roadmap(self.read("docs", "roadmap.json"))
        self.assertIsNone(error)
        return epics

    def test_finished_features_are_complete_and_on_the_roadmap(self):
        # Only a project with integ scenarios has test names and demo rooms to check.
        game = os.path.isfile(os.path.join(self.REPO, "tools", "Integ", "Registry.cs"))
        registry = self.read("tools", "Integ", "Registry.cs") if game else None
        config = Config.load(self.REPO, os.path.join("tools", "review.config.json"))
        own = os.path.join(os.path.dirname(TOOLS), "docs", "roadmap.json")
        more = [m for m in config.more_roadmaps if not is_dashboard_roadmap(m[0])]
        if os.path.normcase(self.REPO) != os.path.normcase(os.path.dirname(TOOLS)):
            more.insert(0, (own, "https://example.invalid/"))
        epics, _, complete = join_roadmaps(self.roadmap(), None, more)
        planned = {f["slug"] for e in epics for f in e["features"]}
        folder = os.path.join(self.REPO, "docs", "features")
        for slug in sorted(os.listdir(folder)):
            files = os.listdir(os.path.join(folder, slug))
            with self.subTest(slug):
                progress = None
                if "progress.json" in files:
                    progress, error, ignored = st.parse_progress(self.read("docs", "features", slug, "progress.json"), slug)
                    self.assertEqual((error, ignored), (None, []))
                if "acceptance.html" not in files or (progress and "review.json" not in files):
                    continue  # not finished
                # A cloud computer has no other folders, so a feature that isn't found may be on one of their roadmaps.
                self.assertTrue(slug in planned or not complete or (progress and progress["kind"] == st.SMALL_CHANGE), "not on a roadmap")
                data = mf.parse(self.read("docs", "features", slug, "review.json"), slug)
                for name in data["acceptanceTests"] if game else ():
                    self.assertIn(f'"{name}"', registry)
                if game and data["demoSlice"]:
                    self.assertTrue(os.path.isfile(os.path.join(self.REPO, *data["demoSlice"]["room"][len("res://"):].split("/"))))
                for state in ("Ready for review", "Awaiting approval", "In progress"):
                    self.assertNotIn(f'<span class="tag status">{state}', self.read("docs", "features", slug, "acceptance.html"))

    def test_epic_pages_match_the_roadmap(self):
        for epic in self.roadmap():
            if epic["page"]:
                with self.subTest(epic["id"]):
                    table = re.findall(r"^\| (\d+) \| ([^|]+?) \|", self.read(*epic["page"].split("/")), re.M)
                    self.assertEqual(table, [(str(i), f["title"]) for i, f in enumerate(epic["features"], 1)])


class MergedBranchTests(unittest.TestCase):
    """A branch merged into main shows as Merged and can be cleaned up in one step."""

    def test_merged_branch_is_marked_and_cleaned_up(self):
        fx = Fixture(self)
        fx.push_review("demo")
        fx.push_review("other")
        fx.refresh()
        fx.post("/api/review/branches/demo/pull")
        fx.wait_job()
        self.assertEqual(fx.listed()["demo"]["status"], "built")
        # Not merged yet: Clean up refuses.
        status, body = fx.post("/api/review/branches/demo/clean-up", {"confirm": "demo"})
        self.assertEqual(status, 409, body)
        # Merge review/demo into main on the remote, the way the user does.
        git(fx.agent, "fetch", "-q", "origin")
        git(fx.agent, "merge", "-q", "--no-ff", "origin/review/demo", "-m", "Merge review/demo")
        git(fx.agent, "push", "-q", "origin", "main")
        fx.refresh()
        rows = fx.listed()
        self.assertEqual(rows["demo"]["status"], "merged")
        self.assertNotEqual(rows["other"]["status"], "merged")
        # It needs the typed name, and keeps uncommitted work safe.
        self.assertEqual(fx.post("/api/review/branches/demo/clean-up", {"confirm": "dem"})[0], 400)
        folder = os.path.join(fx.home, "branches", "demo")
        with open(os.path.join(folder, "scratch.txt"), "w") as f:
            f.write("not committed")
        status, body = fx.post("/api/review/branches/demo/clean-up", {"confirm": "demo"})
        self.assertEqual(status, 409, body)
        self.assertTrue(os.path.isdir(folder))
        self.assertIn("demo", git(fx.remote, "branch", "--list", "review/*"))
        os.remove(os.path.join(folder, "scratch.txt"))
        status, body = fx.post("/api/review/branches/demo/clean-up", {"confirm": "demo"})
        self.assertEqual(status, 200, body)
        self.assertFalse(os.path.isdir(folder))
        self.assertNotIn("review/demo", git(fx.remote, "branch", "--list", "review/*"))
        fx.refresh()
        self.assertNotIn("demo", fx.listed())
        self.assertIn("other", fx.listed())

    def test_a_merged_branch_with_new_commits_is_not_merged(self):
        fx = Fixture(self)
        fx.push_review("demo")
        git(fx.agent, "fetch", "-q", "origin")
        git(fx.agent, "merge", "-q", "--no-ff", "origin/review/demo", "-m", "Merge review/demo")
        git(fx.agent, "push", "-q", "origin", "main")
        fx.refresh()
        self.assertEqual(fx.listed()["demo"]["status"], "merged")
        fx.push_review("demo", base="origin/review/demo", files={"docs/features/demo/more.txt": "another change"})
        fx.refresh()
        self.assertEqual(fx.listed()["demo"]["status"], "new")

    def test_clean_up_sees_a_push_made_since_the_last_check(self):
        fx = Fixture(self)
        fx.push_review("demo")
        git(fx.agent, "fetch", "-q", "origin")
        git(fx.agent, "merge", "-q", "--no-ff", "origin/review/demo", "-m", "Merge review/demo")
        git(fx.agent, "push", "-q", "origin", "main")
        fx.refresh()
        row = fx.listed()["demo"]
        self.assertEqual(row["status"], "merged")
        # An agent pushes a new round before the next poll; the page still shows the old commit.
        fx.push_review("demo", base="origin/review/demo", files={"docs/features/demo/round2.txt": "more work"})
        status, body = fx.post("/api/review/branches/demo/clean-up", {"confirm": "demo", "sha": row["sha"]})
        self.assertEqual(status, 409, body)
        self.assertIn("review/demo", git(fx.remote, "branch", "--list", "review/*"))
        # Without the page's commit, the fresh fetch still finds the new work.
        status, body = fx.post("/api/review/branches/demo/clean-up", {"confirm": "demo"})
        self.assertEqual(status, 409, body)
        self.assertIn("review/demo", git(fx.remote, "branch", "--list", "review/*"))

    def test_a_merged_branch_without_a_manifest_can_be_cleaned_up(self):
        fx = Fixture(self)
        # A branch merged into main with no review.json, like a small follow-up pushed straight for merging.
        git(fx.agent, "checkout", "-q", "-B", "feature/plain", "main")
        with open(os.path.join(fx.agent, "plain.txt"), "w") as f:
            f.write("follow-up")
        git(fx.agent, "add", "-A")
        git(fx.agent, "commit", "-q", "-m", "A follow-up")
        git(fx.agent, "push", "-q", "origin", "feature/plain:review/plain")
        git(fx.agent, "checkout", "-q", "main")
        fx.refresh()
        self.assertEqual(fx.listed()["plain"]["status"], "invalid", "unmerged and without a manifest")
        self.assertEqual(fx.post("/api/review/branches/plain/clean-up", {"confirm": "plain"})[0], 409)
        git(fx.agent, "merge", "-q", "--no-ff", "feature/plain", "-m", "Merge review/plain")
        git(fx.agent, "push", "-q", "origin", "main")
        fx.refresh()
        self.assertEqual(fx.listed()["plain"]["status"], "merged")
        status, body = fx.post("/api/review/branches/plain/clean-up", {"confirm": "plain"})
        self.assertEqual(status, 200, body)
        self.assertNotIn("review/plain", git(fx.remote, "branch", "--list", "review/*"))
        # A branch with no commits of its own has nothing to lose either, so it shows Merged too.
        git(fx.agent, "push", "-q", "origin", "main:review/empty")
        fx.refresh()
        self.assertEqual(fx.listed()["empty"]["status"], "merged")


if __name__ == "__main__":
    unittest.main()


class ReviewFixTests(unittest.TestCase):
    """Cases found in code review: each one lost work or misreported state before it was fixed."""

    def test_real_test_list_format(self):
        from review.service import parse_test_list, saved_tests
        sample = ("Commands:\n  quick  quick integ suite\n  full   every integ test, automated\n\nInteg tests:\n"
                  f"  {'core_weapons_and_player':<22} {'scenario':<9} {'quick full':<18} Core weapons\n"
                  f"  {'demo_slice_play':<22} {'scenario':<9} {'full':<18} Plays the compound\n"
                  f"  {'weapon_range_manual':<22} {'scenario':<9} {'manual-only':<18} never self-terminates\n"
                  f"  {'legacy_bullets_and_effects':<22} {'engine':<9} {'legacy':<18} Old engine cases\n")
        rows = parse_test_list(sample)
        self.assertEqual([r["name"] for r in rows],
                         ["core_weapons_and_player", "demo_slice_play", "weapon_range_manual", "legacy_bullets_and_effects"])
        self.assertEqual(rows[0], {"name": "core_weapons_and_player", "kind": "scenario", "suites": ["quick", "full"],
                                   "description": "Core weapons"})
        self.assertEqual(rows[2]["suites"], ["manual-only"])
        self.assertEqual(rows[2]["description"], "never self-terminates")
        self.assertEqual((rows[3]["kind"], rows[3]["suites"]), ("engine", ["legacy"]))
        # A test list saved before this format holds plain names; it still reads, and junk is dropped.
        self.assertEqual(saved_tests(["demo_route", "bad name", 3, {"name": "x;y"}]),
                         [{"name": "demo_route", "kind": "", "suites": [], "description": ""}])

    def test_old_saved_test_names_still_run(self):
        fx = Fixture(self)
        fx.push_review("demo")
        fx.refresh()
        fx.post("/api/review/branches/demo/pull")
        fx.wait_job()
        fx.service.state.update("demo", tests=["demo_route", "other_test"])
        detail = fx.get("/api/review/branches/demo")[1]
        self.assertEqual([t["name"] for t in detail["tests"]], ["demo_route", "other_test"])
        status, body = fx.post("/api/review/branches/demo/run", {"suite": "named", "tests": ["other_test"]})
        self.assertEqual(status, 202, body)
        fx.wait_job()
        self.assertEqual(fx.calls()[-1]["args"], ["named", "--tests", "other_test"])

    def test_discard_keeps_unpushed_commits_when_the_remote_is_gone(self):
        fx = Fixture(self)
        fx.push_review("demo")
        fx.refresh()
        fx.post("/api/review/branches/demo/pull")
        fx.wait_job()
        worktree = os.path.join(fx.home, "branches", "demo")
        with open(os.path.join(worktree, "mine.txt"), "w") as f:
            f.write("mine\n")
        fx.post("/api/review/branches/demo/commit", {"message": "Mine"})
        git(fx.agent, "push", "-q", "origin", "--delete", "review/demo")
        fx.refresh()
        status, body = fx.post("/api/review/branches/demo/discard")
        self.assertEqual((status, body["error"]), (409, "unsent commits"))
        self.assertTrue(os.path.isdir(worktree))

    def test_pull_refuses_an_existing_local_branch_with_unpushed_commits(self):
        fx = Fixture(self)
        fx.push_review("demo")
        fx.refresh()
        git(fx.clone, "branch", "review/demo", "origin/review/demo")
        side = os.path.join(fx.dir, "side")
        git(fx.clone, "worktree", "add", "-q", side, "review/demo")
        with open(os.path.join(side, "x.txt"), "w") as f:
            f.write("x\n")
        git(side, "add", "-A")
        git(side, "commit", "-q", "-m", "unpushed")
        git(fx.clone, "worktree", "remove", "--force", side)
        fx.post("/api/review/branches/demo/pull")
        job = fx.wait_job()
        self.assertEqual(job["state"], "failed")
        self.assertIn("unpushed", "\n".join(job["lines"]))
        self.assertEqual(git(fx.clone, "log", "-1", "--format=%s", "review/demo"), "unpushed")

    def test_pull_without_a_record_keeps_local_commits(self):
        fx = Fixture(self)
        fx.push_review("demo")
        fx.refresh()
        fx.post("/api/review/branches/demo/pull")
        fx.wait_job()
        worktree = os.path.join(fx.home, "branches", "demo")
        with open(os.path.join(worktree, "mine.txt"), "w") as f:
            f.write("mine\n")
        fx.post("/api/review/branches/demo/commit", {"message": "Mine"})
        fx.service.state.update("demo", pulledSha=None)
        fx.push_review("demo", files={"v2.txt": "2"})
        fx.refresh()
        fx.post("/api/review/branches/demo/pull")
        job = fx.wait_job()
        self.assertEqual(job["state"], "failed")
        self.assertIn("lost track of what it pulled", "\n".join(job["lines"]))
        self.assertTrue(os.path.isfile(os.path.join(worktree, "mine.txt")), "the local commit is still there")
        self.assertEqual(git(worktree, "log", "-1", "--format=%s"), "Mine")

    def test_notes_rebase_onto_new_code_is_not_marked_built(self):
        fx = Fixture(self)
        fx.push_review("demo")
        fx.refresh()
        fx.post("/api/review/branches/demo/pull")
        fx.wait_job()
        fx.post("/api/review/branches/demo/run", {"suite": "acceptance"})
        fx.wait_job()
        self.assertEqual(fx.branch("demo")["status"], "tests-passed")
        # The agent pushes new code on top; the notes push rebases onto it.
        git(fx.agent, "checkout", "-q", "feature/demo")
        with open(os.path.join(fx.agent, "code.cs"), "w") as f:
            f.write("new code\n")
        git(fx.agent, "add", "-A")
        git(fx.agent, "commit", "-q", "-m", "more code")
        git(fx.agent, "push", "-q", "origin", "feature/demo:review/demo")
        git(fx.agent, "checkout", "-q", "main")
        self.assertEqual(fx.post("/api/review/branches/demo/notes", {"text": "n"})[1], {"sent": True})
        detail = fx.branch("demo")
        self.assertEqual(detail["status"], "not-built")
        self.assertNotEqual(detail["results"]["acceptance"]["sha"], detail["pulledSha"])

    def test_private_folder_variants_are_refused(self):
        fx = Fixture(self)
        os.makedirs(os.path.join(fx.root, "TestResults", "review"), exist_ok=True)
        for path in ("/TestResults/./review/state.json", "//TestResults//review/state.json",
                     "/TestResults/review./state.json", "/TestResults/review%20/state.json",
                     "/testresults/REVIEW/state.json"):
            self.assertEqual(fx.request("GET", path)[0], 404, path)


class ReviewRoundTwoTests(unittest.TestCase):
    def test_discard_keeps_a_local_branch_without_a_folder(self):
        fx = Fixture(self)
        fx.push_review("demo")
        fx.refresh()
        side = os.path.join(fx.dir, "side")
        git(fx.clone, "worktree", "add", "-q", "-b", "review/demo", side, "origin/review/demo")
        with open(os.path.join(side, "x.txt"), "w") as f:
            f.write("x\n")
        git(side, "add", "-A")
        git(side, "commit", "-q", "-m", "unpushed")
        git(fx.clone, "worktree", "remove", "--force", side)
        status, body = fx.post("/api/review/branches/demo/discard")
        self.assertEqual((status, body["error"]), (409, "unsent commits"))
        self.assertEqual(git(fx.clone, "log", "-1", "--format=%s", "review/demo"), "unpushed")


class ReviewCloneTests(unittest.TestCase):
    def test_setup_makes_the_review_clone_beside_the_main_one(self):
        fx = Fixture(self, setup=False)
        body = fx.get("/api/review/branches")[1]
        self.assertFalse(body["cloneReady"])
        self.assertEqual(body["branches"], [])
        self.assertEqual(os.path.normpath(body["cloneDir"]), os.path.join(fx.dir, "review-home", "repo"))
        fx.push_review("demo")
        self.assertEqual(fx.post("/api/review/branches/demo/pull")[1]["error"], "set up the review clone first")
        refs_before = git(fx.root, "for-each-ref")
        status, _ = fx.post("/api/review/setup")
        self.assertEqual(status, 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        self.assertTrue(os.path.isdir(os.path.join(fx.clone, ".git")))
        self.assertEqual(fx.post("/api/review/setup")[0], 409)
        self.assertIn("demo", fx.listed())
        self.assertEqual(git(fx.root, "for-each-ref"), refs_before, "setup and fetch never touch the main clone")


class ReviewCloneSafetyTests(unittest.TestCase):
    def test_remote_url_from_the_main_clone(self):
        from review.config import Config
        d = tempfile.mkdtemp(prefix="review-cfg-")
        self.addCleanup(shutil.rmtree, d, True)
        main = os.path.join(d, "main")
        os.makedirs(os.path.join(main, ".git"))
        with open(os.path.join(main, ".git", "config"), "w") as f:
            f.write('[core]\n\tbare = false\n[remote "upstream"]\n\turl = https://example.invalid/other.git\n'
                    '[remote "origin"]\n\turl = "C:/Users/Some One/repo"\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n')
        self.assertEqual(Config(main, {}).remote_url(), "C:/Users/Some One/repo")
        self.assertEqual(Config(main, {"remoteUrl": "https://x.invalid/r.git"}).remote_url(), "https://x.invalid/r.git")
        # A main folder that is itself a worktree has a .git file pointing at the shared git folder.
        wt = os.path.join(d, "wt")
        gitdir = os.path.join(main, ".git", "worktrees", "wt")
        os.makedirs(gitdir)
        os.makedirs(wt)
        with open(os.path.join(wt, ".git"), "w") as f:
            f.write(f"gitdir: {gitdir}\n")
        with open(os.path.join(gitdir, "commondir"), "w") as f:
            f.write("../..\n")
        self.assertEqual(Config(wt, {}).remote_url(), "C:/Users/Some One/repo")
        with open(os.path.join(main, ".git", "config"), "wb") as f:
            f.write(b'[remote "origin"]\n\turl = https://example.invalid/\xff.git\n')
        self.assertTrue(Config(main, {}).remote_url().startswith("https://example.invalid/"))
        with self.assertRaises(ValueError):
            Config(main, {"reviewHome": "review"})
        with self.assertRaises(ValueError):
            Config(main, {"reviewHome": "."})
        self.assertEqual(Config(main, {}).more_roadmaps, [])
        more = Config(main, {"moreRoadmaps": [{"path": "../other/roadmap.json", "pages": "https://x.invalid/"}]}).more_roadmaps
        self.assertEqual(more, [(os.path.join(d, "other", "roadmap.json"), "https://x.invalid/")])
        for wrong in ("roadmap.json", ["roadmap.json"], [{"path": "a"}], [{"path": "", "pages": "https://x.invalid/"}],
                      [{"path": "a", "pages": "javascript:alert(1)"}]):
            with self.assertRaisesRegex(ValueError, "moreRoadmaps", msg=wrong):
                Config(main, {"moreRoadmaps": wrong})

    def test_a_failed_clone_can_be_set_up_again(self):
        fx = Fixture(self, {"remoteUrl": "/nonexistent/remote.git"}, setup=False)
        fx.post("/api/review/setup")
        self.assertEqual(fx.wait_job()["state"], "failed")
        self.assertFalse(fx.get("/api/review/branches")[1]["cloneReady"])
        self.assertFalse(os.path.exists(fx.clone + ".partial"))
        fx.service.config.data["remoteUrl"] = fx.remote
        self.assertEqual(fx.post("/api/review/setup")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        self.assertTrue(fx.get("/api/review/branches")[1]["cloneReady"])

    def test_inherited_git_dir_does_not_reach_the_main_clone(self):
        fx = Fixture(self)
        fx.push_review("demo")
        os.environ["GIT_DIR"] = "/nonexistent/should-be-ignored"
        try:
            fx.refresh()
            self.assertIn("demo", fx.listed())
        finally:
            os.environ.pop("GIT_DIR", None)


def progress(slug, /, **overrides):
    data = {"schema": 1, "slug": slug, "stage": "building", "gatesPassed": 2, "title": f"Feature {slug}",
            "next": "Fix the demo run.", "session": "Test session", "updated": "2026-12-27T18:20:00Z"}
    data.update(overrides)
    return json.dumps(data)


class LocalFixture(Fixture):
    """Adds work in the main folder (root), the way a session on this PC does it."""

    def __init__(self, test, **kwargs):
        super().__init__(test, **kwargs)
        self.service.local.cache_seconds = 0
        self.service.rows_seconds = 0

    def write(self, rel, text, folder=None):
        full = os.path.join(folder or self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        return full

    def commit(self, message="work", folder=None):
        git(folder or self.root, "add", "-A")
        git(folder or self.root, "commit", "-q", "--allow-empty", "-m", message)

    def feature(self, slug, **overrides):
        """A feature branch with one commit, checked out in the main folder."""
        git(self.root, "checkout", "-q", "-b", f"feature/{slug}")
        self.write(f"docs/features/{slug}/progress.json", progress(slug, **overrides))
        self.write(f"docs/features/{slug}/design.html", "<!doctype html><title>Design</title><p>design</p>")
        self.commit(f"Start {slug}")

    def publish(self, slug):
        self.write(f"docs/features/{slug}/review.json",
                   json.dumps(manifest(slug, publisher={"kind": "local", "session": "Test session"})))
        self.write(f"docs/features/{slug}/acceptance.html", "<!doctype html><title>Acceptance</title>")
        self.commit(f"Publish {slug}")
        git(self.root, "push", "-q", "origin", f"feature/{slug}:review/{slug}")
        self.refresh()

    def merge(self, slug):
        """Merges review/<slug> on the remote from the agent's clone, so the main folder's own main stays behind."""
        git(self.agent, "fetch", "-q", "origin")
        git(self.agent, "merge", "-q", "--no-ff", f"origin/review/{slug}", "-m", f"Merge review/{slug}")
        git(self.agent, "push", "-q", "origin", "main")
        self.refresh()

    def builds(self):
        status, body = self.get("/api/review/builds")
        assert status == 200, body
        return body

    def rows(self, slug):
        """Every row about the slug, as (id, group)."""
        return [(r["id"], r["group"]) for r in self.builds()["rows"]
                if slug in [(r[part] or {}).get("slug") for part in ("review", "local", "main")]]

    def row(self, row_id):
        return next(r for r in self.builds()["rows"] if r["id"] == row_id)


class LocalBuildsTests(unittest.TestCase):
    """Features in the main folder show beside review branches, one row each."""

    def test_local_feature_from_design_to_merge(self):
        fx = LocalFixture(self)
        self.assertEqual(fx.builds()["rows"], [])
        # Design: a new folder, nothing committed, still on main.
        fx.write("docs/features/demo/brief.md", "# Brief")
        fx.write("docs/features/demo/progress.json", progress("demo", stage="designing", gatesPassed=0))
        self.assertEqual(fx.rows("demo"), [("demo", "in-progress")])
        self.assertEqual(fx.row("demo")["shown"]["stage"], "designing")
        # Building: a branch with commits.
        git(fx.root, "checkout", "-q", "-b", "feature/demo")
        fx.write("docs/features/demo/progress.json", progress("demo"))
        fx.commit("Build demo")
        self.assertEqual(fx.rows("demo"), [("demo", "in-progress")])
        local, status = fx.row("demo")["local"], fx.row("demo")["shown"]
        self.assertEqual((status["stage"], status["gatesPassed"], local["ahead"], local["branch"]),
                         ("building", 2, 1, "feature/demo"))
        # Published.
        fx.write("docs/features/demo/progress.json", progress("demo", stage="ready-for-review", gatesPassed=5))
        fx.publish("demo")
        self.assertEqual(fx.rows("demo"), [("demo", "ready")])
        row = fx.row("demo")
        self.assertEqual((row["review"]["status"], row["local"]["newer"]), ("new", 0))
        self.assertEqual(fx.branch("demo")["progress"]["gatesPassed"], 5, "a published branch shows its own progress")
        # Merged.
        fx.merge("demo")
        self.assertEqual(fx.rows("demo"), [("demo", "done")])

    def test_a_published_feature_already_here_needs_no_pull(self):
        os.environ["STUB_GAME_SECONDS"] = "30"
        self.addCleanup(os.environ.pop, "STUB_GAME_SECONDS", None)
        fx = LocalFixture(self)
        fx.write(".gitignore", "TestResults/\n")
        fx.feature("demo", stage="ready-for-review", gatesPassed=5)
        fx.publish("demo")
        act = lambda action, **body: fx.post(f"/api/review/branches/demo/{action}", body)
        head, sha = git(fx.root, "rev-parse", "HEAD"), fx.branch("demo")["sha"]
        self.assertEqual(head, sha)
        here = fx.branch("demo")["here"]
        self.assertEqual((os.path.normcase(here["folder"]), here["uncommitted"]), (os.path.normcase(fx.root), 0))

        # Tests run in the feature's own folder, after an import and a build.
        self.assertEqual(act("run-here", suite="acceptance")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        calls = [c for c in fx.calls() if os.path.normcase(os.path.realpath(c["cwd"])) == os.path.normcase(os.path.realpath(fx.root))]
        self.assertEqual([c["args"][0] for c in calls], ["import", "build", "named"])
        d = fx.branch("demo")
        result = d["hereResults"]["acceptance"]
        self.assertEqual((result["passed"], result["sha"], result["tests"][0]["scenario"]), (True, sha, "demo_route"))
        self.assertEqual((os.path.normcase(result["folder"]), result["changed"]), (os.path.normcase(fx.root), None))
        self.assertEqual((d["pulled"], d["status"], d["results"]), (False, "new", {}), "nothing was pulled")
        self.assertFalse(os.path.exists(os.path.join(fx.home, "branches", "demo")))

        # A failed build runs no test and keeps the last result.
        open(fx.fail_flag, "w").close()
        self.assertEqual(act("run-here", suite="quick")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "failed")
        self.assertEqual(list(fx.branch("demo")["hereResults"]), ["acceptance"])
        self.assertEqual(act("play-here", mode="demo")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "failed")
        self.assertFalse(fx.branch("demo")["gameRunning"], "a build that failed is not played")
        os.remove(fx.fail_flag)

        # Play starts the demo slice there, once.
        self.assertEqual(act("play-here", mode="demo")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        deadline = time.time() + 10
        while time.time() < deadline and fx.calls()[-1]["args"][0] != "game":
            time.sleep(0.1)
        self.assertEqual(fx.calls()[-1]["args"], ["game", "--start-room=res://Scenes/Rooms/BreachCompound.tscn", "--start-entry=from_hub"])
        self.assertTrue(fx.branch("demo")["gameRunning"])
        self.assertEqual(act("play-here", mode="demo")[0], 409)
        self.assertEqual(act("run-here", suite="quick")[0], 409)
        proc = fx.service.games.procs["demo"]
        proc.kill()
        proc.wait()

        # The feature's folder is as it was.
        self.assertEqual((git(fx.root, "rev-parse", "HEAD"), git(fx.root, "status", "--porcelain")), (head, ""))

        # Wrong words are refused and run nothing.
        before = len(fx.calls())
        self.assertEqual(act("run-here", suite="named")[0], 400)
        self.assertEqual(act("play-here", mode="else")[0], 400)

        # An uncommitted file: counted, and the folder still tests and plays, as it is.
        fx.write("extra.txt", "x")
        self.assertEqual((fx.branch("demo")["here"]["uncommitted"], fx.branch("demo")["here"]["newer"]), (1, 0))
        self.assertEqual(act("run-here", suite="quick")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        result = fx.branch("demo")["hereResults"]["quick"]
        self.assertEqual((result["sha"], result["published"], result["uncommitted"], result["newer"], result["changed"]),
                         (sha, sha, 1, 0, None))

        # A newer commit: the folder still holds the published one. Its own review.json names the tests.
        fx.write("docs/features/demo/review.json",
                 json.dumps(manifest("demo", acceptanceTests=["demo_route", "other_test"], demoSlice=None)))
        fx.commit("More work")
        newer = git(fx.root, "rev-parse", "HEAD")
        here = fx.branch("demo")["here"]
        self.assertEqual((here["uncommitted"], here["newer"], here["acceptanceTests"], here["demoSlice"]),
                         (0, 1, ["demo_route", "other_test"], None))
        self.assertEqual(act("play-here", mode="demo")[0], 409, "the folder's review.json has no demo slice")
        self.assertEqual(act("play-here", mode="start")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        fx.service.games.procs["demo"].kill()
        fx.service.games.procs["demo"].wait()
        self.assertEqual(act("run-here", suite="acceptance")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        result = fx.branch("demo")["hereResults"]["acceptance"]
        self.assertEqual((result["sha"], result["published"], result["newer"]), (newer, sha, 1))
        self.assertEqual([t["scenario"] for t in result["tests"]], ["demo_route", "other_test"])
        # A review.json that can't be read leaves the published one in charge.
        fx.write("docs/features/demo/review.json", "{")
        self.assertEqual(fx.branch("demo")["here"]["acceptanceTests"], ["demo_route"])
        git(fx.root, "checkout", "-q", "--", ".")

        # Behind, diverged, or on another branch: not on top of the published version, so only a pull is offered.
        refused = lambda: (fx.branch("demo")["here"], act("play-here", mode="start")[0], act("run-here", suite="quick")[0])
        before = len(fx.calls())
        git(fx.root, "reset", "-q", "--hard", f"{sha}~1")
        self.assertEqual(refused(), (None, 409, 409), "behind")
        fx.commit("Different work")
        self.assertEqual(refused(), (None, 409, 409), "diverged")
        git(fx.root, "reset", "-q", "--hard", sha)
        self.assertIsNotNone(fx.branch("demo")["here"])
        git(fx.root, "checkout", "-q", "main")
        self.assertEqual(refused(), (None, 409, 409), "another branch")
        self.assertEqual(len(fx.calls()), before)

    def test_a_folder_that_changes_during_the_tests_is_marked(self):
        fx = LocalFixture(self)
        fx.service.config.data["tests"]["quick"] = [PY, "-c", "open('agent-was-here.txt','w').close()"]
        fx.feature("demo", stage="ready-for-review", gatesPassed=5)
        fx.publish("demo")
        self.assertEqual(fx.post("/api/review/branches/demo/run-here", {"suite": "quick"})[0], 202)
        fx.wait_job()
        self.assertIn("agent-was-here.txt", fx.branch("demo")["hereResults"]["quick"]["changed"])

        # A second edit to a file that was already changed when the run started.
        git(fx.root, "clean", "-qfd")
        fx.write("notes.txt", "one")
        fx.service.config.data["tests"]["quick"] = [PY, "-c", "open('notes.txt','a').write(' two')"]
        self.assertEqual(fx.post("/api/review/branches/demo/run-here", {"suite": "quick"})[0], 202)
        fx.wait_job()
        result = fx.branch("demo")["hereResults"]["quick"]
        self.assertEqual((result["uncommitted"], result["changed"]), (1, "files in the folder changed: notes.txt"))

        fx.service.config.data["tests"]["quick"] = [PY, "-c", "import subprocess as s; s.check_call(['git','commit','-q','--allow-empty','-m','agent'])"]
        git(fx.root, "clean", "-qfd")
        self.assertEqual(fx.post("/api/review/branches/demo/run-here", {"suite": "quick"})[0], 202)
        fx.wait_job()
        d = fx.branch("demo")
        self.assertEqual(d["here"]["newer"], 1)
        self.assertIn("another commit", d["hereResults"]["quick"]["changed"], "kept, though the folder has moved on")

    def test_an_old_result_never_counts_for_a_run_here(self):
        fx = LocalFixture(self)
        fx.service.config.data["tests"]["named"] = [PY, "-c", "print('no test ran')"]
        fx.write(".gitignore", "TestResults/\n")
        fx.feature("demo", stage="ready-for-review", gatesPassed=5)
        fx.publish("demo")
        fx.write("TestResults/playtests/demo_route/result.json", json.dumps({"status": "finished", "scenario": "demo_route", "passed": True, "failures": []}))
        self.assertEqual(fx.post("/api/review/branches/demo/run-here", {"suite": "acceptance"})[0], 202)
        fx.wait_job()
        self.assertFalse(any(t["passed"] for t in fx.branch("demo")["hereResults"]["acceptance"]["tests"]))

    def test_the_pulled_copy_and_the_folder_here_stay_apart(self):
        os.environ["STUB_GAME_SECONDS"] = "30"
        self.addCleanup(os.environ.pop, "STUB_GAME_SECONDS", None)
        fx = LocalFixture(self)
        fx.write(".gitignore", "TestResults/\n")
        fx.feature("demo", stage="ready-for-review", gatesPassed=5)
        fx.publish("demo")
        act = lambda action, **body: fx.post(f"/api/review/branches/demo/{action}", body)
        self.assertEqual(act("pull")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        open(fx.fail_flag, "w").close()
        act("run", suite="acceptance")
        fx.wait_job()
        self.assertEqual(fx.branch("demo")["status"], "tests-failed")
        os.remove(fx.fail_flag)
        self.assertEqual(act("run-here", suite="quick")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        d = fx.branch("demo")
        self.assertEqual((d["status"], d["lastJob"]["kind"]), ("tests-failed", "here-tests"))

        # One game for each feature, whichever folder it starts from.
        fx.service.config.data["build"] = [PY, "-c", "import time; time.sleep(3)"]
        self.assertEqual(act("play-here", mode="demo")[0], 202)
        self.assertEqual(act("play", mode="demo")[0], 409)
        self.assertEqual(fx.wait_job()["state"], "passed")
        self.assertEqual(sum(c["args"][0] == "game" for c in fx.calls()), 1)
        proc = fx.service.games.procs["demo"]
        proc.kill()
        proc.wait()

        self.assertEqual(act("discard")[0], 200)
        d = fx.branch("demo")
        self.assertEqual((d["pulled"], list(d["hereResults"])), (False, ["quick"]))

    def test_a_cloud_feature_still_needs_a_pull(self):
        fx = LocalFixture(self)
        fx.push_review("cloud")
        fx.refresh()
        self.assertIsNone(fx.branch("cloud")["here"])
        for action, body in (("run-here", {"suite": "quick"}), ("play-here", {"mode": "demo"}), ("run", {"suite": "quick"}), ("play", {"mode": "demo"})):
            self.assertEqual(fx.post(f"/api/review/branches/cloud/{action}", body)[0], 409, action)
        self.assertEqual(fx.calls(), [])
        self.assertEqual(fx.post("/api/review/branches/cloud/pull")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        self.assertEqual(fx.post("/api/review/branches/cloud/run", {"suite": "quick"})[0], 202)
        fx.wait_job()
        d = fx.branch("cloud")
        self.assertEqual((d["here"], d["results"]["quick"]["passed"], d["results"]["quick"]["folder"]), (None, True, d["worktree"]))

    def test_a_folder_that_changes_during_the_build_runs_no_test(self):
        fx = LocalFixture(self)
        fx.service.config.data["build"] = [PY, "-c", "open('made-by-build.txt','w').close()"]
        fx.feature("demo", stage="ready-for-review", gatesPassed=5)
        fx.publish("demo")
        self.assertEqual(fx.post("/api/review/branches/demo/run-here", {"suite": "quick"})[0], 202)
        job = fx.wait_job()
        self.assertEqual(job["state"], "failed")
        self.assertIn("made-by-build.txt", "\n".join(job["lines"]))
        self.assertNotIn("quick", [c["args"][0] for c in fx.calls()])

    def test_files_saved_during_the_build_do_not_stop_play(self):
        os.environ["STUB_GAME_SECONDS"] = "1"
        self.addCleanup(os.environ.pop, "STUB_GAME_SECONDS", None)
        fx = LocalFixture(self)
        fx.write(".gitignore", "TestResults/\n")
        fx.feature("demo", stage="ready-for-review", gatesPassed=5)
        fx.publish("demo")
        fx.service.config.data["build"] = [PY, "-c", "open('saved-meanwhile.txt','w').close()"]
        self.assertEqual(fx.post("/api/review/branches/demo/play-here", {"mode": "start"})[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        fx.service.games.procs["demo"].wait()

        # What Godot's import writes beside new files doesn't count as an edit.
        fx.service.config.data["build"] = [PY, "-c", "open('New.cs.uid','w').close(); open('art.png.import','w').close()"]
        self.assertEqual(fx.post("/api/review/branches/demo/run-here", {"suite": "quick"})[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        self.assertIsNone(fx.branch("demo")["hereResults"]["quick"]["changed"])

        # A switch to another branch during the build does stop play.
        fx.service.config.data["build"] = [PY, "-c", "import subprocess as s; s.check_call(['git','checkout','-q','main'])"]
        self.assertEqual(fx.post("/api/review/branches/demo/play-here", {"mode": "start"})[0], 202)
        self.assertEqual(fx.wait_job()["state"], "failed")

    def test_local_reads_change_nothing(self):
        # No polling: the dashboard's own fetch would show up in the trace.
        fx = LocalFixture(self, config_overrides={"pollSeconds": 3600})
        fx.refresh()
        fx.feature("demo")
        fx.write("staged.txt", "staged")
        git(fx.root, "add", "staged.txt")
        fx.write("README.md", "changed\n")
        fx.write("untracked.txt", "new")

        def snapshot():
            index = os.path.join(fx.root, ".git", "index")
            with open(index, "rb") as f:
                state = [f.read(), os.stat(index).st_mtime_ns]
            state += [git(fx.root, "--no-optional-locks", "-c", "core.fsmonitor=", *a) for a in
                      (("for-each-ref",), ("rev-parse", "HEAD"), ("symbolic-ref", "HEAD"), ("worktree", "list"))]
            for name in ("staged.txt", "README.md", "untracked.txt"):
                with open(os.path.join(fx.root, name)) as f:
                    state.append(f.read())
            return state + [sorted(os.listdir(os.path.join(fx.root, ".git")))]

        # Programs that a plain git status would start.
        ran = os.path.join(fx.dir, "ran.txt").replace("\\", "/")
        fx.write(".git/marker.sh", f'#!/bin/sh\necho ran >> "{ran}"\ncat\n')
        marker = "sh " + os.path.join(fx.root, ".git", "marker.sh").replace("\\", "/")
        fx.write(".git/info/attributes", ".gitignore filter=lfs\n")
        for key in ("core.fsmonitor", "filter.lfs.clean", "filter.lfs.process"):
            git(fx.root, "config", key, marker)
        # Touch a tracked file, so a plain git status would want to refresh the index.
        os.utime(os.path.join(fx.root, ".gitignore"), (1, 1))
        trace = os.path.join(fx.dir, "trace.txt")
        before = snapshot()
        os.environ["GIT_TRACE"] = trace
        self.addCleanup(os.environ.pop, "GIT_TRACE", None)
        for path in ("/api/review/builds", "/api/review/local/demo", "/local-files/demo/design.html"):
            self.assertEqual(fx.get(path)[0], 200, path)
        os.environ.pop("GIT_TRACE")
        self.assertEqual(snapshot(), before)
        with open(trace) as f:
            text = f.read()
        self.assertIn("status", text, "the trace covers the local reads")
        self.assertNotIn("run_command", text, "git started another program")
        self.assertFalse(os.path.exists(ran), "git ran a configured program")
        # Another process holds the lock, as during a commit.
        lock = fx.write(".git/index.lock", "")
        self.assertEqual(fx.row("demo")["local"]["uncommitted"], 3)
        os.remove(lock)
        for args in (["checkout", "main"], ["worktree", "add", "x"], ["commit", "-m", "x"], ["fetch"]):
            with self.assertRaises(GitError):
                fx.service.local.git.run(fx.root, args)
        self.assertEqual(snapshot(), before)

    def test_progress_rules(self):
        fx = LocalFixture(self, config_overrides={"pollSeconds": 3600})  # a check in the background would use up the one stand-in
        fx.feature("demo")
        rel = "docs/features/demo/progress.json"

        def shown(text):
            fx.service.local._progress.clear()
            if text is None:
                os.remove(os.path.join(fx.root, *rel.split("/")))
            else:
                fx.write(rel, text)
            self.assertEqual(fx.rows("demo"), [("demo", "in-progress")], "the feature is always listed")
            row = fx.row("demo")
            return {**fx.get("/api/review/local/demo")[1], **row["shown"], "title": row["title"]}

        d = shown(progress("demo"))
        self.assertEqual((d["stage"], d["guess"], d["gatesPassed"], d["title"], d["next"], d["session"], d["updated"]),
                         ("building", False, 2, "Feature demo", "Fix the demo run.", "Test session", "2026-12-27T18:20:00Z"))
        self.assertEqual((d["progressError"], d["progressIgnored"]), (None, []))
        for bad in ({"schema": 2}, {"slug": "other"}, {"stage": "testing"}, {"stage": None}, {"next": "x" * 17000}):
            d = shown(progress("demo", **bad))
            self.assertEqual((d["stage"], d["guess"], d["title"]), ("designing", True, "Demo"), bad)
            self.assertTrue(d["progressError"], bad)
        for text in ("{not json", "[" * 9000, "[]", ""):
            d = shown(text)
            self.assertTrue(d["guess"] and d["progressError"], text[:10])
        optional = {"gatesPassed": [7, -1, "2", True, 1.5], "title": ["x" * 81, 5, " "], "next": ["x" * 201, []],
                    "session": ["<b>", "x" * 81], "updated": ["yesterday", 5, "2026-1-2T3:4:5Z", "2026-13-01T00:00:00Z"]}
        for field, values in optional.items():
            for value in values:
                d = shown(progress("demo", **{field: value}))
                self.assertEqual((d["stage"], d["guess"], d["progressIgnored"]), ("building", False, [field]), (field, value))
                self.assertEqual(d[field], "Demo" if field == "title" else None)
        d = shown("\ufeff" + progress("demo"))
        self.assertEqual((d["guess"], d["gatesPassed"]), (False, 2), "PowerShell 5 saves UTF-8 with a byte order mark")
        fx.write("docs/features/demo/acceptance.html", "x")
        d = shown(None)
        self.assertEqual((d["stage"], d["guess"], d["progressError"]), ("building", True, None))
        # Half-saved: the last good version stands in once, then the error shows.
        shown(progress("demo", gatesPassed=3))
        fx.write(rel, '{"schema": 1, "sl')
        self.assertEqual(fx.row("demo")["shown"]["gatesPassed"], 3)
        self.assertTrue(fx.row("demo")["shown"]["guess"])

    def test_local_git_details(self):
        fx = LocalFixture(self, config_overrides={"localFolders": [".", "../second", "../missing", "../plain"]})
        fx.feature("demo")
        for i in range(11):
            fx.commit(f"step {i}")
        for i in range(55):
            fx.write(f"scratch/{i:02}.txt", "x")
        d = fx.get("/api/review/local/demo")[1]
        self.assertEqual((d["ahead"], d["uncommitted"], len(d["files"]), len(d["commits"])), (12, 55, 50, 10))
        self.assertEqual(d["commits"][0]["subject"], "step 10")
        self.assertEqual(d["lastCommit"]["subject"], "step 10")
        shutil.rmtree(os.path.join(fx.root, "scratch"))
        # A branch in a second worktree, and one that isn't open anywhere. A chore branch is not a feature.
        tree = os.path.join(fx.dir, "tree")
        git(fx.root, "worktree", "add", "-q", "-b", "feature/other", tree, "main")
        fx.write("docs/features/other/progress.json", progress("other"), tree)
        fx.commit("other", tree)
        fx.write("docs/features/other/notes.md", "x", tree)
        git(fx.root, "checkout", "-q", "-b", "chore/tidy", "main")
        fx.commit("tidy")
        other, demo = fx.row("other")["local"], fx.row("demo")["local"]
        self.assertEqual((os.path.normcase(other["folder"]), other["uncommitted"]), (os.path.normcase(tree), 1))
        self.assertEqual((demo["open"], demo["session"]), (False, "Test session"))
        self.assertEqual(len(fx.builds()["rows"]), 2)
        # The same feature in a second listed folder: one row, from the folder where the branch is open.
        second = os.path.join(fx.dir, "second")
        git(fx.dir, "clone", "-q", fx.root, second)
        git(second, "checkout", "-q", "feature/demo")
        d = fx.get("/api/review/local/demo")[1]
        self.assertEqual(os.path.normcase(d["folder"]), os.path.normcase(second))
        self.assertEqual([os.path.normcase(p) for p in d["alsoIn"]], [os.path.normcase(fx.root)])
        self.assertEqual(len(fx.rows("demo")), 1)
        # A listed folder that isn't a repo is reported. A missing one is skipped.
        os.makedirs(os.path.join(fx.dir, "plain"))
        errors = fx.builds()["localErrors"]
        self.assertEqual([os.path.basename(e["folder"]) for e in errors], ["plain"])
        self.assertEqual(len(fx.builds()["rows"]), 2)
        # Two calls close together run git once.
        fx.service.local.cache_seconds = 3
        fx.builds()
        real, calls = fx.service.local.git.run, []
        fx.service.local.git.run = lambda *a, **k: calls.append(a) or real(*a, **k)
        fx.builds()
        self.assertEqual(calls, [])

    def test_one_problem_does_not_hide_the_rest(self):
        fx = LocalFixture(self, config_overrides={"localFolders": [".", "../bare.git"]})
        fx.push_review("remote")
        fx.refresh()
        fx.feature("demo")
        fx.commit("odd\u2028subject\x0cwith\x85breaks")
        self.assertEqual(fx.row("demo")["local"]["ahead"], 2)
        self.assertEqual(len(fx.get("/api/review/local/demo")[1]["commits"]), 2)
        # A worktree that lost its .git file, and a feature that can't be read.
        tree = os.path.join(fx.dir, "tree")
        git(fx.root, "worktree", "add", "-q", "-b", "feature/other", tree, "main")
        fx.write("docs/features/other/progress.json", progress("other"), tree)
        fx.commit("other", tree)
        os.remove(os.path.join(tree, ".git"))
        body = fx.builds()
        self.assertEqual({r["id"]: r["group"] for r in body["rows"]},
                         {"remote": "ready", "demo": "in-progress", "other": "in-progress"})
        self.assertEqual([os.path.normcase(e["folder"]) for e in body["localErrors"]], [os.path.normcase(tree)])
        self.assertFalse(fx.row("other")["local"]["open"], "read from its last commit instead")
        # A bare repo has no files of its own, but its branches count.
        git(fx.dir, "clone", "-q", "--bare", fx.root, os.path.join(fx.dir, "bare.git"))
        self.assertEqual(len(fx.builds()["rows"]), 3)
        self.assertEqual(len(fx.builds()["localErrors"]), 1)
        real = fx.service.local.read

        def locked(slug, relpath, place):
            if slug == "demo":
                raise PermissionError(13, "in use")
            return real(slug, relpath, place)
        fx.service.local.read = locked
        self.assertEqual(len(fx.builds()["rows"]), 3)
        self.assertEqual(fx.get("/api/review/local/demo")[1]["pages"], ["design.html", "acceptance.html"])
        self.assertEqual(fx.get("/local-files/demo/design.html")[0], 503)

    def test_a_published_bad_progress_file_is_reported(self):
        fx = LocalFixture(self)
        fx.push_review("demo", files={"docs/features/demo/progress.json": "{broken"})
        fx.refresh()
        d = fx.branch("demo")
        self.assertIsNone(d["progress"])
        self.assertIn("not valid JSON", d["progressError"])

    def test_merged_local_feature_with_a_stale_main(self):
        fx = LocalFixture(self)
        for slug in ("kept", "deleted", "pulled"):
            git(fx.root, "checkout", "-q", "main")
            fx.feature(slug)
            fx.publish(slug)
        self.assertEqual(fx.post("/api/review/branches/pulled/pull")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        stale = git(fx.root, "rev-parse", "main")
        for slug in ("kept", "deleted", "pulled"):
            fx.merge(slug)
        git(fx.remote, "branch", "-D", "review/deleted", "review/pulled")
        fx.refresh()
        self.assertEqual(git(fx.root, "rev-parse", "main"), stale)
        self.assertEqual(fx.rows("kept"), [("kept", "done")])
        self.assertEqual(fx.rows("deleted"), [("deleted", "done")], "listed from main without its branch")
        self.assertEqual(fx.rows("pulled"), [("pulled", "done")])
        # A pulled copy whose branch was deleted without a merge still needs a look.
        fx.push_review("lost")
        fx.refresh()
        fx.post("/api/review/branches/lost/pull")
        fx.wait_job()
        git(fx.remote, "branch", "-D", "review/lost")
        fx.refresh()
        self.assertEqual(fx.rows("lost"), [("lost", "ready")])
        self.assertEqual(fx.row("lost")["review"]["status"], "gone")

    def test_merged_feature_stays_with_documents_tests_and_play(self):
        os.environ["STUB_GAME_SECONDS"] = "3"
        self.addCleanup(os.environ.pop, "STUB_GAME_SECONDS", None)
        fx = LocalFixture(self)
        fx.feature("demo")
        fx.publish("demo")
        self.assertEqual(fx.get("/api/review/merged/demo")[0], 404, "not merged yet")
        self.assertEqual(fx.post("/api/review/merged/demo/run")[0], 404)
        fx.merge("demo")
        self.assertEqual(fx.post("/api/review/branches/demo/clean-up", {"confirm": "demo"})[0], 200)
        git(fx.root, "checkout", "-q", "main")
        git(fx.root, "branch", "-q", "-D", "feature/demo")
        fx.refresh()
        self.assertEqual(fx.rows("demo"), [("demo", "done")])
        row = fx.row("demo")
        self.assertIsNone(row["review"])
        self.assertRegex(row["main"]["merged"], r"^\d{4}-\d\d-\d\d$")
        # Documents: main's copy until this checkout has them, then the page in the Docs view.
        docs = fx.get("/api/review/merged/demo")[1]["docs"]
        self.assertEqual([d["name"] for d in docs], ["acceptance.html", "design.html"])
        self.assertEqual(docs[1]["url"], "/main-files/demo/design.html")
        status, _, headers = fx.request("GET", docs[1]["url"])
        self.assertEqual((status, headers["Content-Security-Policy"].startswith("sandbox")), (200, True))
        self.assertIn(fx.get("/main-files/demo/..%2f..%2f..%2fREADME.md")[0], (403, 404))
        git(fx.root, "pull", "-q", "--ff-only", "origin", "main")
        self.assertEqual(fx.get("/api/review/merged/demo")[1]["docs"][1]["url"], "/docs/features/demo/design.html")
        # Tests run on main, which is built first and only once.
        before = git(fx.root, "rev-parse", "HEAD"), git(fx.root, "for-each-ref")
        self.assertEqual(fx.post("/api/review/merged/demo/run", headers={"X-Review-Token": "wrong"})[0], 403)
        self.assertEqual(fx.post("/api/review/merged/demo/run")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        d = fx.get("/api/review/merged/demo")[1]
        self.assertEqual((d["built"], d["result"]["passed"], d["result"]["sha"], d["result"]["tests"][0]["ticks"]),
                         (True, True, git(fx.remote, "rev-parse", "main"), 42))
        copy = os.path.join(fx.home, "branches", "_main")
        self.assertTrue(all(os.path.normcase(c["cwd"]) == os.path.normcase(copy) for c in fx.calls()))
        self.assertEqual(fx.post("/api/review/merged/demo/play")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        self.assertTrue(fx.get("/api/review/merged/demo")[1]["gameRunning"])
        self.assertEqual(fx.post("/api/review/merged/demo/play")[0], 409)
        self.assertEqual([c["args"][0] for c in fx.calls()].count("build"), 1)
        play = fx.calls()[-1]["args"]
        self.assertEqual(play[0], "game")
        self.assertTrue(play[1].startswith("--start-room=res://Scenes/"), play)
        # Main moves: a running game blocks the update, then the next run builds the new main.
        fx.push_review("other", base="origin/main")
        fx.merge("other")
        self.assertEqual(fx.post("/api/review/merged/demo/run")[0], 409)
        d = fx.get("/api/review/merged/demo")[1]
        self.assertEqual((d["built"], d["result"]["sha"] == d["sha"]), (False, False))
        time.sleep(3.2)
        # A test that doesn't run keeps no old result.
        with open(fx.fail_flag, "w"):
            pass
        fx.post("/api/review/merged/demo/run")
        self.assertEqual(fx.wait_job()["state"], "failed")
        self.assertFalse(fx.get("/api/review/merged/demo")[1]["built"])
        os.remove(fx.fail_flag)
        self.assertTrue(fx.get("/api/review/merged/demo")[1]["result"]["passed"], "no test ran, so the last result stands")
        # A new file in the copy, such as one Godot adds, doesn't block the update.
        with open(os.path.join(copy, "added.uid"), "w") as f:
            f.write("uid")
        # Changed files in the copy are never thrown away.
        with open(os.path.join(copy, "README.md"), "a") as f:
            f.write("mine")
        fx.post("/api/review/merged/demo/run")
        job = fx.wait_job()
        self.assertEqual(job["state"], "failed")
        self.assertIn("README.md", "\n".join(job["lines"]))
        git(copy, "checkout", "-q", "README.md")
        fx.post("/api/review/merged/demo/run")
        self.assertEqual(fx.wait_job()["state"], "passed")
        self.assertTrue(os.path.isfile(os.path.join(copy, "added.uid")))
        self.assertNotIn("_main", [r["id"] for r in fx.builds()["rows"]])
        # A page that differs from main's opens from main. A new round keeps what main holds.
        fx.write("docs/features/demo/design.html", "older or newer")
        fx.write("docs/features/demo/progress.json", progress("demo", stage="designing"))
        d = fx.get("/api/review/merged/demo")[1]
        self.assertEqual([x["url"] for x in d["docs"]], ["/docs/features/demo/acceptance.html", "/main-files/demo/design.html"])
        row = fx.row("demo")
        self.assertEqual((row["group"], row["main"]["slug"], row["local"]["mergedBefore"]), ("in-progress", "demo", True))
        self.assertTrue(fx.get("/api/review/local/demo")[1]["mergedBefore"])
        self.assertEqual((git(fx.root, "rev-parse", "HEAD"), git(fx.root, "for-each-ref")), before)

    def test_every_page_has_the_menu(self):
        fx = LocalFixture(self)
        browser = {"Accept": "text/html,*/*", "Sec-Fetch-Dest": "document"}
        page = "<!doctype html><html><body class='a'><h1>Older: acceptance</h1></body></html>"
        fx.write("docs/features/older/acceptance.html", page)
        fx.write("docs/features/older/brief.md", "# Brief <b>& more</b>")
        fx.write("docs/features/older/bare.html", "<h1>No body tag</h1>")
        fx.write("docs/index.html", "<body>has its own")
        fx.commit("Older work")
        git(fx.root, "push", "-q", "origin", "main")
        fx.push_review("demo", files={"docs/features/demo/brief.md": "# Demo"})
        fx.refresh()

        def read(path, headers=browser):
            status, body, sent = fx.request("GET", path, headers=headers)
            body = body.decode("utf-8") if isinstance(body, bytes) else body
            return status, body, sent
        for path in ("/docs/features/older/acceptance.html", "/docs/features/older/bare.html", "/docs/features/older/brief.md",
                     "/docs/features/older/", "/main-files/older/acceptance.html", "/main-files/older/brief.md",
                     "/review-files/demo/acceptance.html", "/review-files/demo/brief.md"):
            status, body, sent = read(path)
            self.assertEqual((status, body.count('id="docs-menu"')), (200, 1), path)
            self.assertIn('href="/docs/#roadmap"', body, path)
            self.assertIn('href="/docs/#builds"', body, path)
            self.assertTrue(sent["Content-Type"].startswith("text/html"), path)
            self.assertEqual(int(sent["Content-Length"]), len(body.encode("utf-8")), path)
        status, body, _ = read("/docs/features/older/missing.html")
        self.assertEqual((status, body.count('id="docs-menu"')), (404, 1))
        self.assertIn("# Brief &lt;b&gt;&amp; more&lt;/b&gt;", read("/docs/features/older/brief.md")[1])
        index = read("/docs/")[1]
        self.assertNotIn("docs-menu", index, "the index has its own")
        self.assertIn('id="view-builds"', index, "the index comes with the server's code, not from the folder it reads")
        # A page shown inside the Builds page has no second menu, and an agent still reads plain Markdown.
        self.assertEqual(read("/main-files/older/acceptance.html", {**browser, "Sec-Fetch-Dest": "iframe"})[1], page)
        _, body, sent = read("/docs/features/older/brief.md", {"Accept": "*/*"})
        self.assertEqual((body, sent["Content-Type"]), ("# Brief <b>& more</b>", "text/plain; charset=utf-8"))
        with open(os.path.join(fx.root, "docs", "features", "older", "acceptance.html")) as f:
            self.assertEqual(f.read(), page, "the file itself is unchanged")

    def test_older_merged_features_are_listed_by_their_heading(self):
        fx = LocalFixture(self)
        for slug, name in (("older", "acceptance.html"), ("planned", "design.html")):
            fx.write(f"docs/features/{slug}/{name}", "<!doctype html><title>x</title><h1>Older &amp; wiser: acceptance</h1>")
        fx.commit("Older work")
        git(fx.root, "push", "-q", "origin", "main")
        fx.refresh()
        self.assertEqual(fx.rows("older"), [("older", "done")])
        self.assertEqual(fx.row("older")["main"]["title"], "Older & wiser")
        self.assertEqual(fx.rows("planned"), [])
        self.assertEqual(fx.post("/api/review/merged/older/run")[0], 409)

    def test_a_branch_name_windows_cannot_use(self):
        fx = LocalFixture(self, config_overrides={"pollSeconds": 3600})
        fx.push_review("demo")
        git(fx.remote, "pack-refs", "--all")
        packed = os.path.join(fx.remote, "packed-refs")
        with open(packed) as f:
            lines = f.read().splitlines()
        lines.insert(2, lines[1].split()[0] + " refs/heads/review/con")  # git keeps this file sorted
        with open(packed, "w", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        fx.refresh()
        body = fx.builds()
        self.assertIn("demo", [r["id"] for r in body["rows"]])
        self.assertIsNone(body["fetchError"])
        if os.name == "nt":
            self.assertIn("review/con", body["fetchNote"])
        # A real failure still shows as one.
        os.rename(fx.remote, fx.remote + "-away")
        fx.refresh()
        self.assertTrue(fx.builds()["fetchError"])
        os.rename(fx.remote + "-away", fx.remote)

    def test_newer_local_work(self):
        fx = LocalFixture(self)
        fx.feature("demo")
        fx.publish("demo")
        fx.post("/api/review/branches/demo/pull")
        fx.wait_job()
        self.assertEqual(fx.post("/api/review/branches/demo/notes", {"text": "Feels slow"})[0], 200)
        fx.refresh()
        self.assertEqual(fx.row("demo")["local"]["newer"], 0, "a note from the dashboard is not newer local work")
        fx.commit("one")
        fx.commit("two")
        self.assertEqual(fx.rows("demo"), [("demo", "ready")])
        self.assertEqual(fx.row("demo")["local"]["newer"], 2)
        # Merged without those two commits: back in progress, as the same row.
        fx.merge("demo")
        self.assertEqual(fx.rows("demo"), [("demo", "in-progress")])
        local = fx.row("demo")["local"]
        self.assertEqual((local["ahead"], local["slugTaken"], local["mergedBefore"]), (2, False, True))
        # A new round that is only an uncommitted progress change, with no local branch.
        git(fx.root, "checkout", "-q", "main")
        git(fx.root, "branch", "-q", "-D", "feature/demo")
        git(fx.root, "pull", "-q", "--ff-only", "origin", "main")
        self.assertEqual(fx.rows("demo"), [("demo", "done")])
        fx.write("docs/features/demo/design.html", "a stray edit is not a new round")
        self.assertEqual(fx.rows("demo"), [("demo", "done")])
        fx.write("docs/features/demo/progress.json", progress("demo", stage="designing"))
        self.assertEqual(fx.rows("demo"), [("demo", "in-progress")])
        self.assertFalse(fx.row("demo")["local"]["slugTaken"])

    def test_different_work_stays_apart(self):
        fx = LocalFixture(self)
        # A branch built on another unmerged feature adds no local work to that feature.
        fx.feature("base")
        fx.publish("base")
        fx.feature("top")
        git(fx.root, "branch", "-q", "-D", "feature/base")
        self.assertEqual(fx.rows("top"), [("top", "in-progress")])
        self.assertEqual(fx.rows("base"), [("base", "ready")])
        self.assertIsNone(fx.row("base")["local"])
        # A new design started while another feature's branch is checked out does count.
        fx.write("docs/features/idea/brief.md", "# Idea")
        self.assertEqual(fx.rows("idea"), [("idea", "in-progress")])
        shutil.rmtree(os.path.join(fx.root, "docs", "features", "idea"))
        # A remote agent's branch and unrelated local work with the same name.
        fx.push_review("demo")
        fx.refresh()
        git(fx.root, "checkout", "-q", "main")
        fx.feature("demo")
        self.assertEqual(sorted(fx.rows("demo")), [("demo", "ready"), ("local:demo", "in-progress")])
        self.assertTrue(fx.row("local:demo")["local"]["slugTaken"])
        self.assertTrue(fx.get("/api/review/local/demo")[1]["slugTaken"])
        self.assertIsNone(fx.row("demo")["local"])
        # Renamed to a free slug, then published.
        git(fx.root, "branch", "-q", "-m", "feature/demo", "feature/demo-local")
        git(fx.root, "mv", "docs/features/demo", "docs/features/demo-local")
        fx.write("docs/features/demo-local/progress.json", progress("demo-local"))
        fx.publish("demo-local")
        self.assertEqual(fx.rows("demo"), [("demo", "ready")])
        self.assertEqual(fx.rows("demo-local"), [("demo-local", "ready")])

    def test_local_files_are_contained(self):
        fx = LocalFixture(self)
        fx.feature("demo")
        secret = fx.write("secret.txt", "secret")
        status, body, headers = fx.request("GET", "/local-files/demo/design.html")
        self.assertEqual((status, headers["Content-Security-Policy"].startswith("sandbox")), (200, True))
        self.assertIn(b"design", body)
        for path in ("../../../secret.txt", "%2e%2e/%2e%2e/%2e%2e/secret.txt", "..%5C..%5Csecret.txt", "/etc/passwd",
                     urllib.request.quote(secret, safe=""), "missing.html", "", "."):
            status, body = fx.get("/local-files/demo/" + path)
            self.assertIn(status, (403, 404), path)
        self.assertEqual(fx.get("/local-files/nothing/design.html")[0], 404)
        self.assertEqual(fx.get("/local-files/demo/design.html", {"Host": "evil.example"})[0], 403)
        self.assertEqual(fx.get("/api/review/builds", {"Host": "evil.example"})[0], 403)
        # A link that leads outside, made as a folder junction on Windows because file links need extra rights there.
        outside = os.path.join(fx.dir, "outside")
        os.makedirs(outside)
        with open(os.path.join(outside, "secret.html"), "w") as f:
            f.write("secret")
        link = os.path.join(fx.root, "docs", "features", "demo", "link")
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", link, outside], check=True, capture_output=True)
        else:
            os.symlink(outside, link)
        self.assertTrue(os.path.isfile(os.path.join(link, "secret.html")))
        self.assertEqual(fx.get("/local-files/demo/link/secret.html")[0], 404)
        os.rmdir(link) if os.name == "nt" else os.remove(link)
        # The feature's own folder is a link to another place, outside or inside the repo.
        if os.name == "nt":
            inside = os.path.join(fx.root, "docs", "private")
            os.makedirs(inside)
            shutil.copy(os.path.join(outside, "secret.html"), inside)
            for name, target in (("sneaky", outside), ("sly", inside)):
                folder = os.path.join(fx.root, "docs", "features", name)
                subprocess.run(["cmd", "/c", "mklink", "/J", folder, target], check=True, capture_output=True)
                self.assertTrue(os.path.isfile(os.path.join(folder, "secret.html")))
                self.assertEqual(fx.get(f"/local-files/{name}/secret.html")[0], 404, name)
                os.rmdir(folder)
            shutil.rmtree(inside)
        # Not open anywhere: read from the branch's last commit.
        git(fx.root, "checkout", "-q", "main")
        self.assertEqual(fx.get("/local-files/demo/design.html")[0], 200)
        self.assertIn(fx.get("/local-files/demo/../../../README.md")[0], (403, 404))


class ReadyHereTests(unittest.TestCase):
    """Work that says ready for review can be tried from its folder here, whether or not it is on GitHub."""

    def ready(self, fx, slug="bank-shot", data=None, **fields):
        """A worktree with a committed feature that was never pushed, as bank-shot was."""
        folder = os.path.join(fx.dir, slug)
        git(fx.root, "worktree", "add", "-q", "-b", f"feature/{slug}", folder, "main")
        fields.setdefault("stage", "ready-for-review")
        fields.setdefault("gatesPassed", 5)
        fx.write(".gitignore", "TestResults/\n", folder)
        fx.write("tools/review.config.json", '{"projectKey": "game"}', folder)  # so that the command reports
        fx.write(f"docs/features/{slug}/progress.json", progress(slug, **fields), folder)
        fx.write(f"docs/features/{slug}/design.html", "<!doctype html><title>Design</title>", folder)
        fx.write(f"docs/features/{slug}/acceptance.html", "<!doctype html><title>Acceptance</title><p>Bank it</p>", folder)
        if data != "":
            text = data if isinstance(data, str) else json.dumps(data or manifest(slug))
            fx.write(f"docs/features/{slug}/review.json", text, folder)
        fx.commit(f"Ready {slug}", folder)
        return folder

    def act(self, fx, slug, action, **body):
        return fx.post(f"/api/review/branches/{slug}/{action}", body)

    def local(self, fx, slug="bank-shot"):
        return fx.get(f"/api/review/local/{slug}")[1]

    def quiet_game(self, fx, slug):
        proc = fx.service.games.procs[slug]
        proc.kill()
        proc.wait()

    def test_the_bank_shot_case(self):
        os.environ["STUB_GAME_SECONDS"] = "30"
        self.addCleanup(os.environ.pop, "STUB_GAME_SECONDS", None)
        fx = LocalFixture(self)
        folder = self.ready(fx)
        head = git(folder, "rev-parse", "HEAD")
        self.assertEqual(fx.rows("bank-shot"), [("bank-shot", "ready")])
        row = fx.row("bank-shot")
        self.assertEqual((row["review"], row["waiting"]), (None, head))
        ready = self.local(fx)["ready"]
        self.assertEqual((os.path.normcase(ready["here"]["folder"]), ready["why"], ready["sha"]),
                         (os.path.normcase(folder), None, head))
        self.assertEqual((ready["here"]["acceptanceTests"], ready["here"]["demoSlice"]["entry"]), (["demo_route"], "from_hub"))
        status, page, headers = fx.request("GET", ready["acceptancePage"])
        self.assertEqual(status, 200)
        self.assertIn(b"Bank it", page)
        self.assertTrue(headers["Content-Security-Policy"].startswith("sandbox"))

        for suite in ("acceptance", "quick", "full"):
            fx.service.config.data["tests"]["full"] = [PY, STUB, "full"]
            self.assertEqual(self.act(fx, "bank-shot", "run-here", suite=suite)[0], 202, suite)
            self.assertEqual(fx.wait_job()["state"], "passed", suite)
        results = self.local(fx)["ready"]["hereResults"]
        self.assertEqual(sorted(results), ["acceptance", "full", "quick"])
        result = results["acceptance"]
        self.assertEqual((result["passed"], result["sha"], result["published"], result["newer"], result["uncommitted"],
                          result["changed"], result["tests"][0]["scenario"]), (True, head, None, 0, 0, None, "demo_route"))
        self.assertEqual(os.path.normcase(result["folder"]), os.path.normcase(folder))
        self.assertIn("stub done full", "\n".join(self.local(fx)["ready"]["lastLog"]))

        for mode, args in (("demo", ["game", "--start-room=res://Scenes/Rooms/BreachCompound.tscn", "--start-entry=from_hub"]),
                           ("start", ["game", "start"])):
            self.assertEqual(self.act(fx, "bank-shot", "play-here", mode=mode)[0], 202, mode)
            self.assertEqual(fx.wait_job()["state"], "passed", mode)
            deadline = time.time() + 10
            while time.time() < deadline and fx.calls()[-1]["args"] != args:
                time.sleep(0.1)
            self.assertEqual(fx.calls()[-1]["args"], args)
            self.assertTrue(self.local(fx)["ready"]["gameRunning"])
            self.assertEqual(self.act(fx, "bank-shot", "play-here", mode=mode)[0], 409)
            self.quiet_game(fx, "bank-shot")

        self.assertEqual((git(folder, "rev-parse", "HEAD"), git(folder, "status", "--porcelain")), (head, ""))
        self.assertEqual(self.act(fx, "bank-shot", "pull")[0], 404, "there is nothing to pull")
        self.assertFalse(os.path.exists(os.path.join(fx.home, "branches", "bank-shot")))

        # An uncommitted file is counted and the folder still runs. The alert stays the same.
        fx.write("extra.txt", "x", folder)
        self.assertEqual(self.local(fx)["ready"]["here"]["uncommitted"], 1)
        self.assertEqual(fx.row("bank-shot")["waiting"], head)

    def test_publishing_later_keeps_the_row_and_raises_no_second_alert(self):
        fx = LocalFixture(self)
        folder = self.ready(fx)
        head = git(folder, "rev-parse", "HEAD")
        self.assertEqual(self.act(fx, "bank-shot", "run-here", suite="quick")[0], 202)
        fx.wait_job()
        before = fx.row("bank-shot")
        git(folder, "push", "-q", "origin", "feature/bank-shot:review/bank-shot")
        fx.refresh()
        self.assertEqual(fx.rows("bank-shot"), [("bank-shot", "ready")])
        row = fx.row("bank-shot")
        self.assertEqual((row["id"], row["waiting"]), (before["id"], before["waiting"]))
        self.assertEqual(row["waiting"], row["review"]["sha"])
        self.assertNotIn("ready", self.local(fx), "the published panel takes over")
        d = fx.branch("bank-shot")
        self.assertEqual((d["sha"], d["here"]["newer"], d["hereResults"]["quick"]["sha"]), (head, 0, head))
        self.assertEqual(self.act(fx, "bank-shot", "run-here", suite="quick")[0], 202)
        fx.wait_job()
        self.assertEqual(fx.branch("bank-shot")["hereResults"]["quick"]["published"], head)

    def test_a_new_round_after_a_merge_runs_from_the_folder(self):
        fx = LocalFixture(self)
        folder = self.ready(fx, updated="2026-12-27T18:00:00Z")
        git(folder, "push", "-q", "origin", "feature/bank-shot:review/bank-shot")
        fx.refresh()
        fx.merge("bank-shot")
        fx.write("docs/features/bank-shot/progress.json",
                 progress("bank-shot", stage="ready-for-review", gatesPassed=5, updated="2026-12-28T18:00:00Z"), folder)
        fx.write("code.txt", "round two", folder)
        fx.commit("Round two", folder)
        head = git(folder, "rev-parse", "HEAD")
        self.assertEqual(fx.rows("bank-shot"), [("bank-shot", "ready")])
        self.assertEqual(fx.row("bank-shot")["waiting"], head)
        self.assertIsNotNone(self.local(fx)["ready"]["here"])
        self.assertEqual(self.act(fx, "bank-shot", "run-here", suite="quick")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "passed")
        self.assertIsNone(self.local(fx)["ready"]["hereResults"]["quick"]["published"])

    def refused(self, fx, slug):
        """Presses every button, expects each to be refused and nothing to run, and returns the first answer."""
        before = len(fx.calls())
        answers = [self.act(fx, slug, "run-here", suite="quick"), self.act(fx, slug, "play-here", mode="start")]
        self.assertEqual(([a[0] for a in answers], len(fx.calls())), ([409, 409], before), answers)
        return answers[0][1]["error"]

    def why(self, fx, slug="bank-shot"):
        ready = self.local(fx, slug)["ready"]
        self.assertIsNone(ready["here"])
        self.assertEqual(self.refused(fx, slug), ready["why"])
        return ready["why"]

    def test_why_no_review_json(self):
        fx = LocalFixture(self)
        self.ready(fx, data="")
        self.assertEqual(fx.rows("bank-shot"), [("bank-shot", "ready")])
        self.assertIn("no docs/features/bank-shot/review.json", self.why(fx))

    def test_why_broken_review_json(self):
        fx = LocalFixture(self)
        self.ready(fx, data="{")
        self.assertIn("review.json is not valid JSON", self.why(fx))

    def test_why_no_test_or_demo_named(self):
        fx = LocalFixture(self)
        self.ready(fx, data=manifest("bank-shot", acceptanceTests=[], demoSlice=None))
        ready = self.local(fx)["ready"]
        self.assertIn("names no acceptance test or demo slice", ready["why"])
        self.assertIsNotNone(ready["here"], "the other runs still work")
        self.assertEqual(self.act(fx, "bank-shot", "run-here", suite="acceptance")[0], 409)
        self.assertEqual(self.act(fx, "bank-shot", "play-here", mode="demo")[0], 409)
        self.assertEqual(fx.calls(), [])
        self.assertEqual(self.act(fx, "bank-shot", "run-here", suite="quick")[0], 202)
        fx.wait_job()

    def test_why_the_branch_is_not_open(self):
        fx = LocalFixture(self)
        folder = self.ready(fx)
        git(folder, "checkout", "-q", "--detach", "main")
        self.assertEqual(fx.rows("bank-shot"), [("bank-shot", "in-progress")])
        self.assertIsNone(fx.row("bank-shot")["waiting"])
        self.assertIn("No folder on this PC has feature/bank-shot open", self.why(fx))

    def test_why_work_that_is_on_no_feature_branch(self):
        fx = LocalFixture(self)
        fx.write("docs/features/bank-shot/progress.json", progress("bank-shot", stage="ready-for-review", gatesPassed=5))
        self.assertEqual(fx.rows("bank-shot"), [("bank-shot", "in-progress")])
        self.assertIsNone(fx.row("bank-shot")["waiting"])
        self.assertIn("No folder on this PC has feature/bank-shot open", self.why(fx))

    def test_why_another_projects_work(self):
        fx = LocalFixture(self)
        other = os.path.join(fx.dir, "configs")
        git(fx.dir, "init", "-q", "-b", "main", other)
        fx.write("README.md", "another project\n", other)
        fx.commit("base", other)
        git(other, "checkout", "-q", "-b", "feature/theirs")
        fx.write("docs/features/theirs/progress.json", progress("theirs", stage="ready-for-review", gatesPassed=5), other)
        fx.write("docs/features/theirs/review.json", json.dumps(manifest("theirs")), other)
        fx.commit("Ready", other)
        fx.service.config.local_folders.append(other)
        self.assertEqual(fx.rows("theirs"), [("theirs", "in-progress")])
        self.assertIn("This is configs's work", self.why(fx, "theirs"))
        self.assertEqual(git(other, "status", "--porcelain"), "")

    def test_why_only_on_github(self):
        fx = LocalFixture(self)
        git(fx.agent, "checkout", "-q", "-b", "feature/cloud")
        fx.write("docs/features/cloud/progress.json", progress("cloud", stage="ready-for-review", gatesPassed=5), fx.agent)
        fx.commit("Ready", fx.agent)
        git(fx.agent, "push", "-q", "origin", "feature/cloud")
        git(fx.agent, "checkout", "-q", "main")
        fx.refresh()
        self.assertEqual(fx.rows("cloud"), [])
        self.assertEqual([(r["id"], r["group"]) for r in fx.builds()["rows"]], [("cloud", "in-progress")])
        self.assertIn("only on GitHub as feature/cloud", fx.get("/api/review/remote/cloud")[1]["why"])
        self.assertEqual(self.act(fx, "cloud", "run-here", suite="quick")[0], 404)
        self.assertEqual(fx.calls(), [])

    def test_why_github_has_newer_work(self):
        fx = LocalFixture(self)
        folder = self.ready(fx, updated="2026-12-27T18:00:00Z")
        git(folder, "push", "-q", "origin", "feature/bank-shot")
        git(fx.agent, "fetch", "-q", "origin")
        git(fx.agent, "checkout", "-q", "-b", "feature/bank-shot", "origin/feature/bank-shot")
        fx.write("code.txt", "newer", fx.agent)
        fx.commit("Newer", fx.agent)
        git(fx.agent, "push", "-q", "origin", "feature/bank-shot")
        git(fx.agent, "checkout", "-q", "main")
        fx.refresh()
        self.assertEqual(fx.rows("bank-shot"), [("bank-shot", "in-progress")])
        self.assertIn("GitHub has newer work", self.why(fx))

    def test_work_still_being_built_has_no_buttons(self):
        fx = LocalFixture(self)
        self.ready(fx, stage="building", gatesPassed=2)
        self.assertEqual(fx.rows("bank-shot"), [("bank-shot", "in-progress")])
        self.assertNotIn("ready", self.local(fx))
        self.assertEqual(self.act(fx, "bank-shot", "run-here", suite="quick")[0], 404)
        self.assertEqual(fx.calls(), [])

    def test_a_folder_that_changes_after_the_press_is_refused_or_marked(self):
        os.environ["STUB_GAME_SECONDS"] = "1"
        self.addCleanup(os.environ.pop, "STUB_GAME_SECONDS", None)
        fx = LocalFixture(self)
        folder = self.ready(fx)
        head = git(folder, "rev-parse", "HEAD")
        fx.service.config.data["build"] = [PY, "-c", "open('made-by-build.txt','w').close()"]
        self.assertEqual(self.act(fx, "bank-shot", "run-here", suite="quick")[0], 202)
        job = fx.wait_job()
        self.assertEqual(job["state"], "failed")
        self.assertIn("made-by-build.txt", "\n".join(job["lines"]))
        self.assertNotIn("quick", [c["args"][0] for c in fx.calls()])

        git(folder, "clean", "-qfd")
        fx.service.config.data["build"] = [PY, "-c", "import subprocess as s; s.check_call(['git','reset','-q','--hard','main'])"]
        self.assertEqual(self.act(fx, "bank-shot", "play-here", mode="start")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "failed", "moved back from the commit it had")
        self.assertNotIn("game", [c["args"][0] for c in fx.calls()])

        git(folder, "reset", "-q", "--hard", head)
        fx.service.config.data["build"] = [PY, "-c", "import subprocess as s; s.check_call(['git','checkout','-q','--detach'])"]
        self.assertEqual(self.act(fx, "bank-shot", "play-here", mode="start")[0], 202)
        self.assertEqual(fx.wait_job()["state"], "failed", "no longer on its branch")

        # Switched away between the last look and the press.
        fx.service.local.cache_seconds = 60
        git(folder, "checkout", "-q", "feature/bank-shot")
        fx.service.local._scanned = None
        fx.builds()
        git(folder, "checkout", "-q", "-b", "chore/other")
        calls = len(fx.calls())
        self.assertEqual(self.act(fx, "bank-shot", "run-here", suite="quick")[0], 409)
        self.assertEqual(len(fx.calls()), calls)

    # tools/feature.py says at once what Builds would say

    def set_ready(self, fx, folder, slug="bank-shot"):
        """Runs the status command in the folder, as the agent does."""
        done = subprocess.run([sys.executable, os.path.join(TOOLS, "feature.py"), "--root", folder, slug, "ready-for-review",
                               "--session", "S"], capture_output=True, text=True, encoding="utf-8")
        with open(os.path.join(folder, "docs", "features", slug, "progress.json"), encoding="utf-8") as f:
            self.assertEqual((done.returncode, json.load(f)["stage"]), (0, "ready-for-review"), done.stderr)
        return done.stdout

    def said(self, out):
        return [line for line in out.splitlines() if line.startswith(("Warning:", "Note:", "It can be tested", "This computer"))]

    ALL_WELL = "It can be tested and played from this folder on Builds."

    def test_the_status_command_says_all_is_well(self):
        fx = LocalFixture(self)
        folder = self.ready(fx, stage="building", gatesPassed=4)
        self.assertEqual(self.said(self.set_ready(fx, folder)), [self.ALL_WELL], "its own status file doesn't count")
        os.environ["AGENT_WORK_HOME"] = os.path.join(fx.dir, "none")  # like a cloud computer
        self.assertEqual(self.said(self.set_ready(fx, folder)), [
            "This computer runs no dashboard, so the user can try it once it is pushed to review/bank-shot."])

    def test_the_status_command_and_the_page_say_the_same(self):
        for data, start in ((manifest("bank-shot", acceptanceTests=[], demoSlice=None), "Note: review.json names no acceptance test or demo slice"),
                            (manifest("bank-shot", demoSlice=None), "Note: review.json names no demo slice")):
            with self.subTest(start):
                fx = LocalFixture(self)
                folder = self.ready(fx, data=data)
                said = self.said(self.set_ready(fx, folder))
                self.assertTrue(said[0].startswith(start), said)
                self.assertEqual(said[0].split(": ", 1)[1], self.local(fx)["ready"]["why"])
                self.assertIn(self.ALL_WELL, said)

    def test_the_status_command_warns_about_the_branch_and_uncommitted_files(self):
        fx = LocalFixture(self)
        folder = self.ready(fx)
        fx.write("code.txt", "x", folder)
        fx.write("more.txt", "x", folder)
        said = self.said(self.set_ready(fx, folder))
        ready = self.local(fx)["ready"]
        self.assertEqual(said, ["Warning: " + ready["uncommitted"]])
        self.assertTrue(ready["uncommitted"].startswith("2 files are not committed yet"), ready["uncommitted"])

        git(folder, "checkout", "-q", "-b", "chore/other")
        said = self.said(self.set_ready(fx, folder))
        self.assertIn("Warning: This folder doesn't have feature/bank-shot open, so there is nothing to run.", said)
        self.assertNotIn(self.ALL_WELL, said)

    TAKEN = "review/bank-shot is other work that already has this name, so rename this feature to test, play or publish it."

    def test_a_name_taken_by_other_work_is_said_and_nothing_is_promised(self):
        fx = LocalFixture(self)
        folder = self.ready(fx)
        fx.push_review("bank-shot")
        fx.refresh()
        git(folder, "fetch", "-q", "origin")
        self.assertIn(("local:bank-shot", "in-progress"), fx.rows("bank-shot"))
        said = self.said(self.set_ready(fx, folder))
        self.assertEqual(said, ["Warning: " + self.TAKEN])
        self.assertEqual(self.local(fx)["taken"], self.TAKEN)

    def test_nothing_is_promised_for_a_folder_behind_its_review_branch(self):
        fx = LocalFixture(self)
        folder = self.ready(fx)
        fx.write("code.txt", "x", folder)
        fx.commit("More", folder)
        git(folder, "push", "-q", "origin", "feature/bank-shot:review/bank-shot")
        git(folder, "reset", "-q", "--hard", "HEAD~1")
        self.assertEqual(self.said(self.set_ready(fx, folder)), [])

    def test_a_named_acceptance_page_that_is_missing_shows_a_sentence(self):
        fx = LocalFixture(self)
        self.ready(fx, data=manifest("bank-shot", acceptancePage="docs/features/bank-shot/nope.html"))
        ready = self.local(fx)["ready"]
        self.assertIsNone(ready["acceptancePage"])
        self.assertEqual(ready["noPage"], "There is no docs/features/bank-shot/nope.html, so there is no acceptance page to read.")

    def test_a_byte_order_mark_is_fine_before_and_after_publishing(self):
        fx = LocalFixture(self)
        folder = self.ready(fx, data="\ufeff" + json.dumps(manifest("bank-shot")))
        self.assertIsNotNone(self.local(fx)["ready"]["here"])
        git(folder, "push", "-q", "origin", "feature/bank-shot:review/bank-shot")
        fx.refresh()
        self.assertIsNone(fx.branch("bank-shot")["error"])

    def git_processes(self, fx, path):
        count, real = [0], subprocess.Popen.__init__

        def counting(proc, args, *rest, **named):
            count[0] += isinstance(args, list) and args[0] == "git"
            real(proc, args, *rest, **named)
        subprocess.Popen.__init__ = counting
        try:
            self.assertEqual(fx.get(path)[0], 200)
        finally:
            subprocess.Popen.__init__ = real
        return count[0]

    def test_looking_at_a_detail_does_not_build_every_row_again(self):
        fx = LocalFixture(self, config_overrides={"pollSeconds": 3600})
        folder = self.ready(fx)
        for i in range(4):
            fx.push_review(f"other-{i}")
        fx.refresh()
        fx.service.local.cache_seconds = fx.service.rows_seconds = 30
        fx.builds()
        self.assertLess(self.git_processes(fx, "/api/review/local/bank-shot"), 10)
        # A press still looks at how things are now.
        fx.write("docs/features/bank-shot/progress.json", progress("bank-shot", updated="2026-12-28T18:00:00Z"), folder)
        fx.service.local._scanned = None
        self.assertEqual(self.act(fx, "bank-shot", "run-here", suite="quick")[0], 404)
        self.assertEqual(fx.calls(), [])
