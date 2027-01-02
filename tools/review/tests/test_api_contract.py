"""The dashboard's HTTP surface, as recorded before the several-projects feature changed anything.

Every route with its method, and the field names and JSON types of each JSON answer. Anything added, removed, renamed
or retyped fails here. The routes come from the two api.py files, and the addresses of files from tools/docs_server.py. The rules for changing it are in docs/features/other-projects/api-changes.md.

Types: s string, n number, b boolean, o object, a array, z null. "s|z" was seen as both. Each line of a shape is one
object ("." is the answer itself, "[]" an item of a list, "*" the items of a list of plain values).
To print the shapes as they are now: set API_CONTRACT_PRINT=1 and run this test.
"""
import inspect
import json
import os
import re
import time
import unittest
import uuid
from unittest import mock

from . import test_review as base
from .test_review import PY, STUB, LocalFixture, git, manifest, progress, setUpModule  # noqa: F401
import docs_server
from review import api
from work import api as work_api

SID = "6c56b801-0000-4000-8000-000000000001"
AT = "2026-12-27T18:20:00Z"


def declared_routes():
    """(method, route) for everything the two api.py files and docs_server.py answer, read from their code."""
    found = set()

    def scan(method, prefix, function, module):
        code = inspect.getsource(function)
        word = "action" if function is api._branch_action else "route"
        found.update((method, prefix + r) for r in re.findall(rf'\b{word} == "([^"]+)"', code))
        found.update((method, api.SESSIONS + r) for r in re.findall(r'SESSIONS \+ "([^"]+)"', code))
        found.update((method, prefix + getattr(module, name).pattern) for name in re.findall(r"\b([A-Z_]+)\.match\(", code))

    scan("GET", api.API, api.handle_get, api)
    scan("GET", api.API, api._project_get, api)
    scan("POST", api.API, api.handle_post, api)
    scan("POST", api.API + "branches/{slug}/", api._branch_action, api)
    scan("GET", work_api.API, work_api.get, work_api)
    scan("POST", work_api.API, work_api.post, work_api)
    found.update(("GET", value) for name, value in vars(api).items() if name.endswith("FILES") and isinstance(value, str))
    if "url.path == SESSIONS:" in inspect.getsource(api.handle_get):
        found.add(("GET", api.SESSIONS))
    if "PROJECT_FILES.fullmatch(" in inspect.getsource(api.handle_get):
        found.add(("GET", api.PROJECT_FILES.pattern))
    # docs_server.py: the addresses it names, this repo's files it serves, and everything else from the project's folder.
    code = inspect.getsource(docs_server.DocsHandler)
    found.update(("GET", path) for path in re.findall(r"'(/[A-Za-z0-9_./-]+)'", code))
    found.update(("GET", "/" + name) for name in docs_server.OWN_FILES)
    found.update(("GET", f"/{name}/") for name in re.findall(r"parts\[0\] == '([a-z]+)'", inspect.getsource(docs_server)))
    found.add(("GET", "/{a file under --root}"))
    return found


def kind(value):
    for types, letter in ((bool, "b"), ((int, float), "n"), (str, "s"), (dict, "o"), (list, "a"), (type(None), "z")):
        if isinstance(value, types):
            return letter


def walk(value, path, shape):
    """Adds to shape, {object's path: {field: types seen}}."""
    if isinstance(value, dict):
        fields = shape.setdefault(path, {})
        for name, item in value.items():
            fields.setdefault(name, set()).add(kind(item))
            walk(item, path.rstrip(".") + "." + name, shape)
    elif isinstance(value, list):
        for item in value:
            if not isinstance(item, (dict, list)):
                shape.setdefault(path + "[]", {}).setdefault("*", set()).add(kind(item))
            walk(item, path + "[]", shape)


def text(shape):
    return "\n".join(f"{path} = " + " ".join(f"{n}:{'|'.join(sorted(t))}" for n, t in sorted(fields.items())).rstrip()
                     for path, fields in sorted(shape.items()))


def parse(block):
    shape = {}
    for line in block.strip().splitlines():
        path, _, fields = line.partition(" =")
        shape[path] = {f.rpartition(":")[0]: set(f.rpartition(":")[2].split("|")) for f in fields.split()}
    return shape


def differences(label, expected, actual):
    found = []
    for path in sorted(set(expected) | set(actual)):
        old, new = expected.get(path, {}), actual.get(path, {})
        for name in sorted(set(old) | set(new)):
            where = f"{label}: {path} field '{name}'"
            if name not in old:
                found.append(f"{where} added ({'|'.join(sorted(new[name]))})")
            elif name not in new:
                found.append(f"{where} removed or renamed")
            elif old[name] != new[name]:
                found.append(f"{where} changed type {'|'.join(sorted(old[name]))} -> {'|'.join(sorted(new[name]))}")
    return found


class Recorder:
    def __init__(self, test, fx):
        self.test, self.fx, self.shapes = test, fx, {}

    def record(self, label, status, body):
        walk(body, ".", self.shapes.setdefault(f"{label} {status}", {}))
        return body

    def get(self, label, path):
        return self.record("GET " + label, *self.fx.get(path))

    def post(self, label, path, body=None):
        return self.record("POST " + label, *self.fx.post(path, body))

    def job(self, label, path, body=None):
        """An action that starts a job, waited for."""
        self.post(label, path, body)
        self.test.assertEqual(self.fx.wait_job()["state"], "passed", label)

    def action(self, slug, name, body=None, job=False):
        (self.job if job else self.post)(f"branches/{{slug}}/{name}", f"/api/review/branches/{slug}/{name}", body)

    def file(self, label, path):
        status, _, headers = self.fx.request("GET", path)
        self.record("GET " + label, status, {"contentType": headers["Content-Type"].split(";")[0]})


def scenario(test):
    """Goes through every route on throwaway repos, and returns what each answered."""
    patches = mock.patch.dict(os.environ, {"STUB_GAME_SECONDS": "1"})
    patches.start()
    test.addCleanup(patches.stop)
    fx = LocalFixture(test, setup=False, config_overrides={"claudeCommand": [PY, STUB, "agents"]})
    agents = os.path.join(fx.dir, "agents.json")
    os.environ["STUB_AGENTS"] = agents
    test.addCleanup(os.environ.pop, "STUB_AGENTS", None)
    r = Recorder(test, fx)

    def sessions(finishing):
        with open(agents, "w") as f:
            json.dump([{"sessionId": SID, "name": "One", "status": "waiting", "waitingFor": "input needed"},
                       {"sessionId": "b", "name": "Two", "status": finishing}], f)
        fx.service.sessions.read_once()

    # Main holds a roadmap, and a branch on GitHub isn't published.
    fx.write("docs/roadmap.json", json.dumps({"schema": 1, "epics": [
        {"id": "epic", "title": "Epic", "page": "docs/epics/epic.md", "features": [
            {"slug": s, "title": s.title(), "summary": "What it is"} for s in ("pub", "wip", "later")]}]}), fx.agent)
    fx.commit("roadmap", fx.agent)
    git(fx.agent, "push", "-q", "origin", "main")
    git(fx.root, "pull", "-q")
    while fx.get("/api/review/builds")[1]["lastChecked"] is None:
        pass
    r.get("builds before setup", "/api/review/builds")
    r.get("token", "/api/review/token")
    r.job("setup", "/api/review/setup")

    history = [{"stage": "designing", "at": AT, "session": "One", "blocked": "Needs art"}]
    git(fx.agent, "checkout", "-q", "-b", "feature/cloud")
    fx.write("docs/features/cloud/progress.json", progress("cloud", history=history), fx.agent)
    fx.write("docs/features/cloud/brief.md", "# Brief", fx.agent)
    fx.commit("cloud", fx.agent)
    git(fx.agent, "push", "-q", "origin", "feature/cloud")
    git(fx.agent, "checkout", "-q", "main")
    for slug in ("pub", "drop", "keep"):
        fx.push_review(slug, files={f"src/{slug}.txt": "one", f"docs/features/{slug}/progress.json": progress(slug, history=history)})
    base.ReadyHereTests.ready(None, fx, "here")
    fx.feature("wip", history=history)
    git(fx.root, "checkout", "-q", "main")
    r.post("refresh", "/api/review/refresh")

    # A published branch: pull, run, play, review.
    r.get("branches", "/api/review/branches")
    r.action("pub", "pull", job=True)
    r.action("pub", "run", {"suite": "acceptance"}, job=True)
    r.action("pub", "run", {"suite": "named", "tests": ["other_test"]}, job=True)
    r.action("pub", "play", {"mode": "demo"})
    while fx.service.games.running("pub"):
        pass
    r.action("pub", "mark", {"playtested": True})
    r.post("branches/{slug}/mark, takeBack", "/api/review/branches/pub/mark", {"takeBack": True})
    r.action("pub", "notes", {"text": "Felt slow."})
    copy = fx.service.config.worktree_path("pub")
    fx.write("src/pub.txt", "two", copy)
    r.action("pub", "notes", {"text": "Again"})  # refused: uncommitted changes
    r.get("branches/{slug}", "/api/review/branches/pub")
    r.action("pub", "commit", {"message": "Tune"})
    fx.write("src/pub.txt", "three", copy)
    r.action("pub", "throw-away", {"confirm": True})
    r.action("pub", "notes", {"retry": True})
    r.get("branches/{slug}", "/api/review/branches/pub")
    r.get("job", "/api/review/job")
    r.file("/review-files/{slug}/{path}", "/review-files/pub/acceptance.html")

    r.action("keep", "pull", job=True)
    keep = fx.service.config.worktree_path("keep")
    fx.write("src/keep.txt", "two", keep)
    fx.commit("unsent", keep)
    git(fx.root, "fetch", "-q", "origin")  # a folder on this PC with the published commit: its own "here" block
    git(fx.root, "worktree", "add", "-q", "-b", "feature/keep", os.path.join(fx.dir, "keep-here"), "origin/review/keep")
    r.get("branches/{slug}", "/api/review/branches/keep")
    r.action("keep", "discard")  # refused: unsent commits
    r.action("keep", "discard", {"force": True})
    r.action("drop", "delete-remote", {"confirm": "drop"})

    # Busy and cancel.
    fx.service.config.data["tests"]["quick"] = [PY, STUB, "slow"]
    r.action("pub", "run", {"suite": "quick"})
    r.action("pub", "run", {"suite": "quick"})  # refused: busy
    r.post("job/cancel", "/api/review/job/cancel")
    test.assertEqual(fx.wait_job()["state"], "cancelled")
    fx.service.config.data["tests"]["quick"] = [PY, STUB, "quick"]

    # Work on this PC and on GitHub.
    r.action("here", "run-here", {"suite": "acceptance"}, job=True)
    r.action("here", "play-here", {"mode": "demo"}, job=True)
    while fx.service.games.running("here"):
        pass
    r.get("local/{slug}", "/api/review/local/here")
    r.get("local/{slug}", "/api/review/local/wip")
    r.get("remote/{name}", "/api/review/remote/cloud")
    r.file("/local-files/{slug}/{path}", "/local-files/wip/design.html")
    r.file("/remote-files/{slug}/{path}", "/remote-files/cloud/brief.md")

    # Merged.
    fx.merge("pub")
    r.job("merged/{slug}/run", "/api/review/merged/pub/run")
    r.job("merged/{slug}/play", "/api/review/merged/pub/play")
    while fx.service.games.running("_main"):
        pass
    r.get("merged/{slug}", "/api/review/merged/pub")
    r.file("/main-files/{slug}/{path}", "/main-files/pub/acceptance.html")

    # Reports, and what reads them.
    picture = "a" * 64 + ".png"
    with open(os.path.join(fx.work_home, "pictures", picture), "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
    common = {"feature": "wip", "session": {"id": SID, "name": "One"}, "host": "PC", "folder": fx.root,
              "branch": "feature/wip", "commit": "a" * 40}
    r.post("/api/v1/projects/{key}/reports", "/api/v1/projects/game/reports",
           {**common, "key": str(uuid.uuid4()), "kind": "stage", "stage": "building", "gates": 2, "next": "Test it",
            "reason": "Why", "blocked": "Needs art", "created_at": "2026-12-27T19:00:00Z"})
    r.post("/api/v1/projects/{key}/reports", "/api/v1/projects/game/reports",
           {**common, "key": str(uuid.uuid4()), "kind": "note", "message": "Did it", "created_at": "2026-12-27T19:01:00Z",
            "pictures": [{"file": picture, "caption": "Look"}]})
    r.post("/api/v1/projects/{key}/reports", "/api/v1/projects/nothing/reports", {**common, "key": str(uuid.uuid4()),
           "kind": "note", "message": "Did it", "created_at": "2026-12-27T19:01:00Z"})
    r.get("/api/v1/projects/{key}/roadmap", "/api/v1/projects/game/roadmap")
    r.get("/api/v1/projects/{key}/features/{slug}", "/api/v1/projects/game/features/wip")
    r.file("/api/v1/pictures/{file}", "/api/v1/pictures/" + picture)

    elsewhere = os.path.join(fx.dir, "elsewhere")  # a folder that reports and is not listed
    os.makedirs(elsewhere)
    r.post("/api/v1/projects/{key}/reports", "/api/v1/projects/nothing/reports", {**common, "key": str(uuid.uuid4()),
           "kind": "note", "message": "Hi", "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "folder": elsewhere})
    sessions("busy")
    sessions("idle")  # "Two" has finished, and is not seen yet
    answer = r.get("/api/v1/sessions", "/api/v1/sessions")
    done = next(s for s in answer["sessions"] if s["id"] == "b")
    r.post("/api/v1/sessions/seen", "/api/v1/sessions/seen", {"id": "b", "since": done["since"]})

    r.get("builds", "/api/review/builds")
    r.get("roadmap", "/api/review/roadmap")

    # Clean up a merged branch, last.
    r.action("pub", "clean-up", {"confirm": "pub"})
    other = os.path.join(fx.dir, "other")
    os.makedirs(os.path.join(other, "tools"))
    git(other, "init", "-q")
    with open(os.path.join(other, "tools", "review.config.json"), "w", encoding="utf-8") as f:
        json.dump({"projectKey": "other-one", "play": ["{godot}"]}, f)
    r.post("projects", "/api/review/projects", {"folder": other, "check": True})
    r.post("projects", "/api/review/projects", {"folder": other})
    r.post("projects", "/api/review/projects", {"key": "other-one", "hidden": True})
    r.post("projects", "/api/review/projects", {"folder": other})
    r.post("projects", "/api/review/projects", {"folder": os.path.join(fx.dir, "nowhere")})
    r.post("projects", "/api/review/projects", {})
    # ?project= picks one of the listed projects, on the same routes.
    r.get("local/{slug}?project=", "/api/review/local/wip?project=game")
    r.get("local/{slug}?project=", "/api/review/local/nothing-here?project=other-one")
    r.get("local/{slug}?project=", "/api/review/local/wip?project=unknown")
    r.get("job?project=", "/api/review/job?project=other-one")
    r.action("wip", "mark?project=other-one", {"approved": True})
    r.file("/projects/{key}/local-files/{slug}/{path}", "/projects/game/local-files/wip/design.html")
    r.file("/projects/{key}/local-files/{slug}/{path}", "/projects/unknown/local-files/wip/design.html")
    r.file("/projects/{key}/docs/{path}", "/projects/game/docs/roadmap.json")
    r.file("/projects/{key}/docs/{path}", "/projects/unknown/docs/roadmap.json")
    # Notes, "Looks good" and results for a feature with no pulled copy.
    folder = os.path.join(fx.dir, "folder-work")
    git(fx.root, "worktree", "add", "-q", "-b", "feature/folder-work", folder, "main")
    fx.write("docs/features/folder-work/progress.json", progress("folder-work", stage="ready-for-review"), folder)
    fx.write("docs/features/folder-work/review.json", json.dumps(manifest("folder-work")), folder)
    fx.commit("ready", folder)
    r.job("branches/{slug}/run-here", "/api/review/branches/folder-work/run-here", {"suite": "quick"})
    r.post("branches/{slug}/notes, no pulled copy", "/api/review/branches/folder-work/notes", {"text": "Fine."})
    r.post("branches/{slug}/mark, no pulled copy", "/api/review/branches/folder-work/mark", {"approved": True})
    r.get("local/{slug}, no pulled copy", "/api/review/local/folder-work")
    r.post("branches/{slug}/mark, takeBack, no pulled copy", "/api/review/branches/folder-work/mark", {"takeBack": True})
    r.post("branches/{slug}/mark, no pulled copy", "/api/review/branches/folder-work/mark", {"approved": True})
    r.get("builds after looks good", "/api/review/builds")
    git(folder, "push", "-q", "origin", "feature/folder-work:review/folder-work")
    fx.refresh()
    r.get("branches/{slug}, no pulled copy", "/api/review/branches/folder-work")
    r.get("no such route", "/api/review/nothing")
    r.file("/docs/", "/docs/")
    r.file("/docs/review/{file}", "/docs/review/builds.js")
    with mock.patch.dict(os.environ, {"DASHBOARD_HOME": docs_server.CODE_ROOT}):
        r.file("/dashboard/{path}", "/dashboard/README.md")
    r.get("docs", "/api/review/docs")
    r.file("/{a file under --root}", "/README.md")
    return r.shapes


class ApiContractTests(unittest.TestCase):
    def test_routes(self):
        found = declared_routes()
        self.assertEqual({"added": sorted(found - ROUTES), "removed": sorted(ROUTES - found)}, {"added": [], "removed": []})

    def test_answers(self):
        shapes = scenario(self)
        if os.environ.get("API_CONTRACT_PRINT"):
            print("\nSHAPES = {\n" + "".join(f'    "{k}": """\n{text(v)}\n""",\n' for k, v in sorted(shapes.items())) + "}")
        self.assertEqual(sorted(shapes), sorted(SHAPES), "the routes and statuses the scenario records")
        found = [line for label in sorted(SHAPES) for line in differences(label, parse(SHAPES[label]), shapes[label])]
        self.assertFalse(found, "The HTTP answers changed (see api-changes.md):\n" + "\n".join(found))


ROUTES = {
    ("GET", "/api/review/^branches/([^/]+)$"),
    ("GET", "/api/review/^local/([^/]+)$"),
    ("GET", "/api/review/^merged/([^/]+)$"),
    ("GET", "/api/review/^remote/([^/]+)$"),
    ("GET", "/api/review/branches"),
    ("GET", "/api/review/builds"),
    ("GET", "/api/review/docs"),
    ("GET", "/api/review/job"),
    ("GET", "/api/review/roadmap"),
    ("GET", "/api/review/token"),
    ("GET", "/api/v1/^pictures/([^/]+)$"),
    ("GET", "/api/v1/^projects/([^/]+)/features/([^/]+)$"),
    ("GET", "/api/v1/^projects/([^/]+)/roadmap$"),
    ("GET", "/api/v1/sessions"),
    ("GET", "/dashboard/"),
    ("GET", "/dashboard/docs"),
    ("GET", "/dashboard/docs/"),
    ("GET", "/dashboard/docs/index.html"),
    ("GET", "/docs"),
    ("GET", "/docs/"),
    ("GET", "/docs/index.html"),
    ("GET", "/docs/review/board.js"),
    ("GET", "/docs/review/builds.css"),
    ("GET", "/docs/review/builds.js"),
    ("GET", "/docs/review/filter.js"),
    ("GET", "/docs/review/home.js"),
    ("GET", "/docs/review/projects.js"),
    ("GET", "/docs/review/roadmap.js"),
    ("GET", "/docs/review/sessions.js"),
    ("GET", "/{a file under --root}"),
    ("GET", "/local-files/"),
    ("GET", "/projects/"),
    ("GET", "/main-files/"),
    ("GET", "^/projects/([^/]+)(/[a-z]+-files/.*)$"),
    ("GET", "/remote-files/"),
    ("GET", "/review-files/"),
    ("POST", "/api/review/^branches/([^/]+)/([a-z-]+)$"),
    ("POST", "/api/review/^merged/([^/]+)/(run|play)$"),
    ("POST", "/api/review/branches/{slug}/clean-up"),
    ("POST", "/api/review/branches/{slug}/commit"),
    ("POST", "/api/review/branches/{slug}/delete-remote"),
    ("POST", "/api/review/branches/{slug}/discard"),
    ("POST", "/api/review/branches/{slug}/mark"),
    ("POST", "/api/review/branches/{slug}/notes"),
    ("POST", "/api/review/branches/{slug}/play"),
    ("POST", "/api/review/branches/{slug}/play-here"),
    ("POST", "/api/review/branches/{slug}/pull"),
    ("POST", "/api/review/branches/{slug}/run"),
    ("POST", "/api/review/branches/{slug}/run-here"),
    ("POST", "/api/review/branches/{slug}/throw-away"),
    ("POST", "/api/review/job/cancel"),
    ("POST", "/api/review/projects"),
    ("POST", "/api/review/refresh"),
    ("POST", "/api/review/setup"),
    ("POST", "/api/v1/^projects/([^/]+)/reports$"),
    ("POST", "/api/v1/sessions/seen"),
}

SHAPES = {
    "GET /dashboard/{path} 200": """
. = contentType:s
""",
    "GET /docs/ 200": """
. = contentType:s
""",
    "GET /docs/review/{file} 200": """
. = contentType:s
""",
    "GET /{a file under --root} 200": """
. = contentType:s
""",
    "GET /api/v1/pictures/{file} 200": """
. = contentType:s
""",
    "GET /api/v1/projects/{key}/features/{slug} 200": """
. = blocked_reason:s changed_at:s epic:o folders:a gates_passed:n kind:z next_step:s reason:s sessions:a slug:s stage:s summary:s title:s updates:a
.epic = key:s title:s
.folders[] = branch:s commit_id:s host:s path:s reported_at:s
.sessions[] = claude_session_id:s|z first_seen:s host:s|z last_seen:s name:s
.updates[] = blocked_reason:s|z branch:s|z claude_session_id:s|z commit_id:s|z created_at:s folder:s|z gates_passed:n|z id:n kind:s message:s|z next_step:s|z pictures:a reason:s|z received_at:s session:s stage:s|z
.updates[].pictures[] = caption:s file:s
""",
    "GET /api/v1/projects/{key}/roadmap 200": """
. = epics:a other:a project:o
.epics[] = features:a key:s page:s title:s
.epics[].features[] = blocked_reason:s|z changed_at:s gates_passed:n|z kind:z next_step:s|z reason:s|z slug:s stage:s summary:s title:s
.other[] = blocked_reason:s|z changed_at:s gates_passed:n kind:z next_step:s reason:z slug:s stage:s summary:z title:s
.project = key:s title:s
""",
    "GET /api/v1/sessions 200": """
. = age:n error:z ok:b sessions:a
.sessions[] = atLeast:b feature:o|z group:s id:s name:s note:z project:s|z running:b since:n waitingFor:s|z
.sessions[].feature = next:s slug:s title:s
""",
    "GET /local-files/{slug}/{path} 200": """
. = contentType:s
""",
    "GET /main-files/{slug}/{path} 200": """
. = contentType:s
""",
    "GET /remote-files/{slug}/{path} 200": """
. = contentType:s
""",
    "GET /review-files/{slug}/{path} 200": """
. = contentType:s
""",
    "GET branches 200": """
. = branches:a cloneDir:s cloneReady:b fetchError:z fetchNote:z godotFound:b job:z lastChecked:n remoteUrl:s reviewHome:s
.branches[] = error:z gameRunning:b host:b publisher:o pulledSha:z sha:s slug:s status:s sync:o title:s
.branches[].publisher = kind:s session:s
.branches[].sync = ahead:n behind:n
""",
    "GET branches/{slug} 200": """
. = approved:b builtSha:s|z commits:a error:z gameRunning:b here:o|z hereResults:o host:b hostResults:o lastJob:o lastLog:a localCommits:a manifest:o notes:s|z notesError:z playtested:b progress:o progressError:z publisher:o pulled:b pulledSha:s results:o sha:s slug:s status:s sync:o tests:a title:s uncommitted:a worktree:s
.commits[] = author:s date:s sha:s subject:s
.here = acceptanceTests:a demoSlice:o folder:s newer:n uncommitted:n
.here.acceptanceTests[] = *:s
.here.demoSlice = entry:s room:s
.hereResults =
.hostResults = errors:a passed:b tests:a
.hostResults.tests[] = failures:a passed:b scenario:s ticks:n
.lastJob = at:n id:s kind:s log:s sha:s state:s
.lastLog[] = *:s
.localCommits[] = sha:s subject:s
.manifest = acceptancePage:s acceptanceTests:a demoSlice:o host:o publisher:o slug:s title:s
.manifest.acceptanceTests[] = *:s
.manifest.demoSlice = entry:s room:s
.manifest.host = commit:s ranAt:s results:s
.manifest.publisher = kind:s session:s
.progress = blocked:z gatesPassed:n history:a kind:z next:s reason:z session:s stage:s title:s updated:s
.progress.history[] = at:s blocked:s session:s stage:s
.publisher = kind:s session:s
.results = acceptance:o named:o
.results.acceptance = at:n folder:s log:s passed:b sha:s state:s tests:a
.results.acceptance.tests[] = failures:a passed:b scenario:s ticks:n
.results.named = at:n folder:s log:s passed:b sha:s state:s tests:a
.results.named.tests[] = failures:a passed:b scenario:s ticks:n
.sync = ahead:n behind:n
.tests[] = description:s kind:s name:s suites:a
.tests[].suites[] = *:s
.uncommitted[] = *:s
""",
    "GET builds 200": """
. = branches:a cloneDir:s cloneReady:b fetchError:z fetchNote:z godotFound:b job:z lastChecked:n localErrors:a projects:a remoteUrl:s reviewHome:s rows:a unlisted:a work:o
.branches[] = error:z gameRunning:b host:b key:s publisher:o pulledSha:s|z sha:s slug:s status:s sync:o title:s
.branches[].publisher = kind:s session:s
.branches[].sync = ahead:n behind:n
.projects[] = cloneReady:b commands:a errors:a folder:s hidden:b job:z key:s lastRead:n name:s remote:b state:s
.projects[].commands[] = *:s
.rows[] = group:s id:s key:s local:o|z looksGood:b main:o|z project:s remote:o|z review:o|z shown:o slug:s title:s waiting:s|z
.rows[].local = ahead:n branch:s folder:s lastCommit:o mergedBefore:b newer:n open:b session:s slug:s slugTaken:b uncommitted:n
.rows[].local.lastCommit = at:n subject:s
.rows[].main = docs:a merged:s slug:s title:s
.rows[].main.docs[] = *:s
.rows[].remote = branch:s lastCommit:o newer:n notHere:n session:s sha:s slug:s
.rows[].remote.lastCommit = at:n subject:s
.rows[].review = error:z gameRunning:b host:b publisher:o pulledSha:s|z sha:s slug:s status:s sync:o title:s
.rows[].review.publisher = kind:s session:s
.rows[].review.sync = ahead:n behind:n
.rows[].shown = blocked:s|z fromGit:b gatesPassed:n guess:b history:a kind:z label:s next:s|z reason:z session:s stage:s stale:b title:s updated:s
.rows[].shown.history[] = at:s blocked:s session:s stage:s
.work = error:z project:s refused:n refusedFolder:s
.unlisted[] = folder:s lastReport:n
""",
    "GET builds before setup 200": """
. = branches:a cloneDir:s cloneReady:b fetchError:z godotFound:b job:z lastChecked:n localErrors:a projects:a remoteUrl:s reviewHome:s rows:a unlisted:a work:o
.projects[] = cloneReady:b commands:a errors:a folder:s hidden:b job:z key:s lastRead:n name:s remote:b state:s
.projects[].commands[] = *:s
.projects[].errors[] = *:s
.work = error:z project:s refused:n refusedFolder:s
""",
    "GET docs 200": """
. = docs:a
.docs[] = key:s path:s title:s url:s
""",
    "GET job 200": """
. = job:o
.job = exitCode:n finished:n id:s kind:s lineCount:n lines:a slug:s started:n state:s
.job.lines[] = *:s
""",
    "GET local/{slug} 200": """
. = ahead:n alsoIn:a approved:b branch:s commits:a files:a folder:s lastCommit:o mergedBefore:b newer:n notes:z notesFolder:s|z open:b pages:a playtested:b progressError:z progressIgnored:a ready:o session:s slug:s slugTaken:b uncommitted:n updated:s
.commits[] = author:s date:s sha:s subject:s
.lastCommit = at:n subject:s
.pages[] = *:s
.ready = acceptancePage:s gameRunning:b here:o hereResults:o lastJob:o lastLog:a noPage:z published:b sha:s slug:s uncommitted:z why:z
.ready.here = acceptancePage:s acceptanceTests:a demoSlice:o folder:s newer:n uncommitted:n
.ready.here.acceptanceTests[] = *:s
.ready.here.demoSlice = entry:s room:s
.ready.hereResults = acceptance:o
.ready.hereResults.acceptance = at:n changed:z current:b folder:s newer:n passed:b published:z sha:s state:s tests:a uncommitted:n
.ready.hereResults.acceptance.tests[] = failures:a passed:b scenario:s ticks:n
.ready.lastJob = kind:s state:s
.ready.lastLog[] = *:s
""",
    "GET merged/{slug} 200": """
. = built:b docs:a folder:s gameRunning:b hostResults:o lastJob:o lastLog:a manifest:o merged:s result:o sha:s slug:s title:s
.docs[] = name:s url:s
.hostResults = errors:a passed:b tests:a
.hostResults.tests[] = failures:a passed:b scenario:s ticks:n
.lastJob = at:n id:s kind:s log:s sha:s state:s
.lastLog[] = *:s
.manifest = acceptancePage:s acceptanceTests:a demoSlice:o host:o publisher:o slug:s title:s
.manifest.acceptanceTests[] = *:s
.manifest.demoSlice = entry:s room:s
.manifest.host = commit:s ranAt:s results:s
.manifest.publisher = kind:s session:s
.result = at:n passed:b sha:s state:s tests:a
.result.tests[] = failures:a passed:b scenario:s ticks:n
""",
    "GET no such route 404": """
. = error:s
""",
    "GET remote/{name} 200": """
. = ahead:n branch:s commits:a lastCommit:o pages:a progressError:z progressIgnored:a sha:s slug:s why:z
.commits[] = author:s date:s sha:s subject:s
.lastCommit = at:n subject:s
.pages[] = *:s
""",
    "GET roadmap 200": """
. = cloneReady:b epics:a error:z other:a projects:a
.epics[] = done:n features:a id:s key:s page:s title:s
.epics[].features[] = merged:s|z next_up:b prompt:s|z row:s|z shown:o slug:s summary:s title:s where:s|z
.epics[].features[].shown = blocked:s|z fromGit:b gatesPassed:n|z guess:b history:a kind:z label:s next:s|z reason:z session:s|z stage:s stale:b title:s|z updated:s|z
.epics[].features[].shown.history[] = at:s blocked:s session:s stage:s
.other[] = key:s merged:z next_up:b prompt:z row:s shown:o slug:s summary:z title:s where:s
.other[].shown = blocked:s|z fromGit:b gatesPassed:n guess:b history:a kind:z label:s next:s reason:z session:s stage:s stale:b title:s updated:s
.other[].shown.history[] = at:s blocked:s session:s stage:s
.projects[] = cloneReady:b commands:a errors:a folder:s hidden:b job:z key:s lastRead:n name:s remote:b state:s
.projects[].commands[] = *:s
""",
    "GET token 200": """
. = port:n token:s
""",
    "POST /api/v1/projects/{key}/reports 201": """
. = stored:s update:n
""",
    "POST /api/v1/projects/{key}/reports 404": """
. = error:s
""",
    "POST /api/v1/sessions/seen 200": """
. = seen:b
""",
    "POST branches/{slug}/clean-up 200": """
. = cleanedUp:b
""",
    "POST branches/{slug}/commit 200": """
. = committed:b
""",
    "POST branches/{slug}/delete-remote 200": """
. = deleted:b
""",
    "POST branches/{slug}/discard 200": """
. = discarded:b
""",
    "POST branches/{slug}/discard 409": """
. = commits:a error:s
.commits[] = sha:s subject:s
""",
    "POST branches/{slug}/mark 200": """
. = approved:b builtSha:s lastJob:o playtested:b pulledSha:s results:o tests:a
.lastJob = at:n id:s kind:s log:s sha:s state:s
.results = acceptance:o named:o
.results.acceptance = at:n folder:s log:s passed:b sha:s state:s tests:a
.results.acceptance.tests[] = failures:a passed:b scenario:s ticks:n
.results.named = at:n folder:s log:s passed:b sha:s state:s tests:a
.results.named.tests[] = failures:a passed:b scenario:s ticks:n
.tests[] = description:s kind:s name:s suites:a
.tests[].suites[] = *:s
""",
    "POST branches/{slug}/mark, takeBack 200": """
. = approved:b builtSha:s lastJob:o playtested:b pulledSha:s results:o tests:a
.lastJob = at:n id:s kind:s log:s sha:s state:s
.results = acceptance:o named:o
.results.acceptance = at:n folder:s log:s passed:b sha:s state:s tests:a
.results.acceptance.tests[] = failures:a passed:b scenario:s ticks:n
.results.named = at:n folder:s log:s passed:b sha:s state:s tests:a
.results.named.tests[] = failures:a passed:b scenario:s ticks:n
.tests[] = description:s kind:s name:s suites:a
.tests[].suites[] = *:s
""",
    "POST branches/{slug}/notes 200": """
. = sent:b
""",
    "POST branches/{slug}/notes 409": """
. = error:s files:a
.files[] = *:s
""",
    "POST branches/{slug}/play 200": """
. = command:a started:b
.command[] = *:s
""",
    "POST branches/{slug}/play-here 202": """
. = exitCode:z finished:z id:s kind:s lineCount:n lines:a slug:s started:n state:s
""",
    "POST branches/{slug}/pull 202": """
. = exitCode:z finished:z id:s kind:s lineCount:n lines:a slug:s started:n state:s
""",
    "POST branches/{slug}/run 202": """
. = exitCode:z finished:z id:s kind:s lineCount:n lines:a slug:s started:n state:s
""",
    "POST branches/{slug}/run 409": """
. = error:s job:s
""",
    "POST branches/{slug}/run-here 202": """
. = exitCode:z finished:z id:s kind:s lineCount:n lines:a slug:s started:n state:s
""",
    "POST branches/{slug}/throw-away 200": """
. = thrownAway:b
""",
    "POST job/cancel 200": """
. = cancelled:s
""",
    "POST merged/{slug}/play 202": """
. = exitCode:z finished:z id:s kind:s lineCount:n lines:a slug:s started:n state:s
""",
    "POST merged/{slug}/run 202": """
. = exitCode:z finished:z id:s kind:s lineCount:n lines:a slug:s started:n state:s
""",
    "POST projects 200": """
. = added:b commands:a folder:s hidden:b key:s name:s remote:b
.commands[] = name:s run:s
""",
    "POST projects 400": """
. = error:s
""",
    "POST projects 409": """
. = error:s
""",
    "POST refresh 200": """
. = branches:a cloneDir:s cloneReady:b fetchError:z fetchNote:z godotFound:b job:z lastChecked:n remoteUrl:s reviewHome:s
.branches[] = error:z gameRunning:b host:b publisher:o pulledSha:z sha:s slug:s status:s sync:o title:s
.branches[].publisher = kind:s session:s
.branches[].sync = ahead:n behind:n
""",
    "POST setup 202": """
. = exitCode:z finished:z id:s kind:s lineCount:n lines:a slug:s started:n state:s
""",
    "GET job?project= 200": """
. = job:z
""",
    "GET local/{slug}?project= 200": """
. = ahead:n alsoIn:a approved:b branch:s commits:a files:a folder:s lastCommit:o mergedBefore:b newer:n notes:z notesFolder:z open:b pages:a playtested:b progressError:z progressIgnored:a session:s slug:s slugTaken:b uncommitted:n updated:s
.commits[] = author:s date:s sha:s subject:s
.lastCommit = at:n subject:s
.pages[] = *:s
""",
    "GET local/{slug}?project= 404": """
. = error:s
""",
    "POST branches/{slug}/mark?project=other-one 409": """
. = error:s
""",
    "GET /projects/{key}/docs/{path} 200": """
. = contentType:s
""",
    "GET /projects/{key}/docs/{path} 404": """
. = contentType:s
""",
    "GET /projects/{key}/local-files/{slug}/{path} 200": """
. = contentType:s
""",
    "GET /projects/{key}/local-files/{slug}/{path} 404": """
. = contentType:s
""",
    "GET branches/{slug}, no pulled copy 200": """
. = approved:b builtSha:z commits:a error:z gameRunning:b here:o hereResults:o host:z hostResults:o lastJob:o lastLog:a localCommits:a manifest:o notes:s notesError:z notesFolder:s playtested:b progress:o progressError:z publisher:o pulled:b pulledSha:z results:o sha:s slug:s status:s sync:o tests:a title:s uncommitted:a worktree:z
.commits[] = author:s date:s sha:s subject:s
.here = acceptanceTests:a demoSlice:o folder:s newer:n uncommitted:n
.here.acceptanceTests[] = *:s
.here.demoSlice = entry:s room:s
.hereResults = quick:o
.hereResults.quick = at:n changed:z current:b folder:s newer:n passed:b published:z sha:s state:s tests:a uncommitted:n
.hostResults = errors:a passed:z tests:a
.lastJob = kind:s state:s
.lastLog[] = *:s
.manifest = acceptancePage:s acceptanceTests:a demoSlice:o host:o publisher:o slug:s title:s
.manifest.acceptanceTests[] = *:s
.manifest.demoSlice = entry:s room:s
.manifest.host = commit:s ranAt:s results:s
.manifest.publisher = kind:s session:s
.progress = blocked:z gatesPassed:n history:a kind:z next:s reason:z session:s stage:s title:s updated:s
.publisher = kind:s session:s
.results = 
.sync = ahead:n behind:n
""",
    "GET builds after looks good 200": """
. = branches:a cloneDir:s cloneReady:b fetchError:z fetchNote:z godotFound:b job:z lastChecked:n localErrors:a projects:a remoteUrl:s reviewHome:s rows:a unlisted:a work:o
.branches[] = error:z gameRunning:b host:b key:s publisher:o pulledSha:z sha:s slug:s status:s sync:o title:s
.branches[].publisher = kind:s session:s
.branches[].sync = ahead:n behind:n
.projects[] = cloneReady:b commands:a errors:a folder:s hidden:b job:z key:s lastRead:n name:s remote:b state:s
.projects[].commands[] = *:s
.projects[].errors[] = *:s
.rows[] = group:s id:s key:s local:o|z looksGood:b main:o|z project:s remote:o|z review:o|z shown:o slug:s title:s waiting:s|z
.rows[].local = ahead:n branch:s folder:s lastCommit:o mergedBefore:b newer:n open:b session:s slug:s slugTaken:b uncommitted:n
.rows[].local.lastCommit = at:n subject:s
.rows[].main = docs:a merged:s slug:s title:s
.rows[].main.docs[] = *:s
.rows[].remote = branch:s lastCommit:o newer:n notHere:n session:s sha:s slug:s
.rows[].remote.lastCommit = at:n subject:s
.rows[].review = error:z gameRunning:b host:b publisher:o pulledSha:z sha:s slug:s status:s sync:o title:s
.rows[].review.publisher = kind:s session:s
.rows[].review.sync = ahead:n behind:n
.rows[].shown = blocked:s|z fromGit:b gatesPassed:n guess:b history:a kind:z label:s next:s|z reason:z session:s stage:s stale:b title:s updated:s
.rows[].shown.history[] = at:s blocked:s session:s stage:s
.work = error:z project:s refused:n refusedFolder:s
.unlisted[] = folder:s lastReport:n
""",
    "GET local/{slug}, no pulled copy 200": """
. = ahead:n alsoIn:a approved:b branch:s commits:a files:a folder:s lastCommit:o mergedBefore:b newer:n notes:s notesFolder:s open:b pages:a playtested:b progressError:z progressIgnored:a ready:o session:s slug:s slugTaken:b uncommitted:n updated:s
.commits[] = author:s date:s sha:s subject:s
.lastCommit = at:n subject:s
.ready = acceptancePage:z gameRunning:b here:o hereResults:o lastJob:o lastLog:a noPage:s published:b sha:s slug:s uncommitted:z why:z
.ready.here = acceptancePage:s acceptanceTests:a demoSlice:o folder:s newer:n uncommitted:n
.ready.here.acceptanceTests[] = *:s
.ready.here.demoSlice = entry:s room:s
.ready.hereResults = quick:o
.ready.hereResults.quick = at:n changed:z current:b folder:s newer:n passed:b published:z sha:s state:s tests:a uncommitted:n
.ready.lastJob = kind:s state:s
.ready.lastLog[] = *:s
""",
    "POST branches/{slug}/mark, no pulled copy 200": """
. = approved:b folder:s playtested:b
""",
    "POST branches/{slug}/mark, takeBack, no pulled copy 200": """
. = approved:b folder:s playtested:b
""",
    "POST branches/{slug}/notes, no pulled copy 200": """
. = folder:s sent:b
""",
}


if __name__ == "__main__":
    unittest.main()
