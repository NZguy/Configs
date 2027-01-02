"""Starts the dashboard on made-up projects, for trying several projects in a browser.

Run from the repo root: python tools/review/tests/projects_demo.py
Sample Game is the project the server is started for (no GitHub copy, with features ready for review, blocked and being
built). Moon Diner is listed too, and has no commands. Tiny Farm waits in the next folder for you to add on the Projects
page. jam-test has sent a report without being listed, so it is offered under Not in your projects. Play and test
buttons run a stand-in that needs no game engine.

The sessions listed are made up; yours are not read. Everything is in a temporary folder with its own work database,
never the real one, on a free port, never 8000. It is all removed when you press Enter or stop it. Steps: docs/dashboard.md.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, TOOLS)

from review.tests import test_review as t  # noqa: E402
import docs_server  # noqa: E402

PICTURE = os.path.join(os.path.dirname(TOOLS), "docs", "features", "feature-status", "screenshots", "roadmap.jpg")
STAND_IN = [t.PY, t.STUB]


def settings(name, key=None, play=True, tests=True, claude=()):
    """claude: the command that lists sessions. None of the demo's projects reads the real list."""
    data = {"projectName": name, "claudeCommand": list(claude)}
    if key:
        data["projectKey"] = key
    if play:
        data["play"] = [*STAND_IN, "game", "start"]
        data["playDemo"] = [*STAND_IN, "game", "--start-room={room}", "--start-entry={entry}"]
    if tests:
        data["build"] = [*STAND_IN, "build"]
        data["tests"] = {"quick": [*STAND_IN, "quick"], "full": [*STAND_IN, "full"], "named": [*STAND_IN, "named", "--tests", "{tests}"]}
    return json.dumps(data, indent=2)


def write(folder, rel, text):
    full = os.path.join(folder, *rel.split("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def page(title, text=""):
    return f"<!doctype html><meta charset=utf-8><title>{title}</title><h1>{title}</h1><p>{text or 'A sample page.'}</p>"


def commit(folder, message):
    t.git(folder, "add", "-A")
    t.git(folder, "commit", "-q", "-m", message)


def roadmap(epic, title, features):
    return json.dumps({"schema": 1, "epics": [{"id": epic, "title": title, "page": f"docs/epics/{epic}.html",
                       "features": [{"slug": s, "title": n, "summary": x} for s, n, x in features]}]}, indent=2)


def project(folder, files):
    os.makedirs(folder)
    t.git(folder, "init", "-q")
    t.git(folder, "symbolic-ref", "HEAD", "refs/heads/main")
    write(folder, ".gitignore", "TestResults/\n")
    for rel, text in files.items():
        write(folder, rel, text)
    commit(folder, "Start")
    return folder


def feature(main, folder, slug, title, stage, files=None, **status):
    """A feature in a worktree of its own, on feature/<slug>."""
    t.git(main, "worktree", "add", "-q", "-b", f"feature/{slug}", folder, "main")
    write(folder, f"docs/features/{slug}/progress.json", t.progress(slug, title=title, stage=stage, session="Sample session", **status))
    write(folder, f"docs/features/{slug}/design.html", page(f"{title} design"))
    for rel, text in (files or {}).items():
        write(folder, f"docs/features/{slug}/{rel}", text)
    commit(folder, f"{title}: {stage}")


def ready_files(slug, title):
    review = t.manifest(slug, title=title, demoSlice={"room": "Barn", "entry": "front_door"},
                        publisher={"kind": "local", "session": "Sample session"})
    return {"review.json": json.dumps(review, indent=2), "acceptance.html": page(f"{title}: acceptance", "Try the door, then send a note.")}


def build(top):
    sample = project(os.path.join(top, "sample-game"), {
        # Its sessions are made up: the stand-in reads them from a file the demo writes.
        "tools/review.config.json": settings("Sample Game", "sample-game", claude=[t.PY, t.STUB, "agents"]),
        "docs/roadmap.json": roadmap("farmyard", "The farmyard", [("well", "Stone well", "Water for the yard."),
                                                                   ("barn-door", "Barn door", "A door that opens both ways."),
                                                                   ("night-lights", "Night lights", "Lamps after dark."),
                                                                   ("rain", "Rain", "Weather."), ("scarecrow", "Scarecrow", "Keeps the birds off."),
                                                                   ("storm", "Storms", "Thunder and wind.")]),
        "docs/features/well/progress.json": t.progress("well", title="Stone well", stage="done", gatesPassed=6, next=None,
                                                       session="Sample session"),
        "docs/features/well/acceptance.html": page("Stone well: acceptance"),
        "docs/features/storm/progress.json": t.progress("storm", title="Storms", stage="parked", gatesPassed=0, next=None,
                                                        reason="Rain comes first.", session="Sample session"),
        "docs/epics/farmyard.html": page("The farmyard"), "README.md": "# Sample Game\n"})
    feature(sample, os.path.join(top, "sample-game-barn"), "barn-door", "Barn door", "ready-for-review",
            ready_files("barn-door", "Barn door"), gatesPassed=5, next=None)
    feature(sample, os.path.join(top, "sample-game-lights"), "night-lights", "Night lights", "building", gatesPassed=2, next="Wire up the lamps.")
    feature(sample, os.path.join(top, "sample-game-rain"), "rain", "Rain", "building", gatesPassed=3, next="Have it reviewed.")

    diner = project(os.path.join(top, "moon-diner"), {
        "tools/review.config.json": settings("Moon Diner (sample)", play=False, tests=False),
        "README.md": "# Moon Diner\n"})
    feature(diner, os.path.join(top, "moon-diner-customers"), "first-customers", "First customers", "awaiting-approval",
            {"brief.md": "# First customers\n\nSomeone walks in and orders.\n"}, gatesPassed=0, next=None)

    farm = project(os.path.join(top, "next-folder", "tiny-farm"), {
        "tools/review.config.json": settings("Tiny Farm (sample)", "tiny-farm", tests=False),
        "docs/roadmap.json": roadmap("growing", "Growing things", [("crops", "Crop growth", "Plants get bigger."), ("market", "Market day", "Sell them.")]),
        "docs/epics/growing.html": page("Growing things"), "README.md": "# Tiny Farm\n"})
    feature(farm, os.path.join(top, "next-folder", "tiny-farm-crops"), "crops", "Crop growth", "ready-for-review",
            ready_files("crops", "Crop growth"), gatesPassed=5, next=None)
    jam = project(os.path.join(top, "jam-test"), {
        "tools/review.config.json": settings("jam-test", "jam-test", play=False, tests=False), "README.md": "# jam-test\n"})
    feature(jam, os.path.join(top, "jam-test-level"), "first-level", "First level", "building", gatesPassed=1, next="Draw the map.")
    return sample, diner, farm, jam


def command(script, root, *args, session=""):
    """Runs a status or report command as an agent would. session: its ID, as Claude gives it to the commands."""
    subprocess.run([sys.executable, os.path.join(TOOLS, script), "--root", root, *args], check=True, stdout=subprocess.DEVNULL,
                   env={**os.environ, "CLAUDE_CODE_SESSION_ID": session})


def sessions(path, top):
    """Made-up sessions: two working, and one in Tiny Farm's folder that waits, which shows once that is added."""
    def entry(sid, name, folder, **state):
        return {"sessionId": sid, "name": name, "cwd": os.path.join(top, folder), **state}

    with open(path, "w", encoding="utf-8") as f:
        json.dump([entry("demo-lights", "Lights", "sample-game-lights", status="busy"),
                   entry("demo-diner", "Diner", "moon-diner-customers", status="busy"),
                   entry("demo-farm", "Farm art", os.path.join("next-folder", "tiny-farm"), status="waiting",
                         waitingFor="permission to run a command")], f)


def main():
    top = os.path.realpath(tempfile.mkdtemp(prefix="projects-demo-"))
    os.environ["AGENT_WORK_HOME"] = os.path.join(top, "work")
    os.environ["DASHBOARD_HOME"] = os.path.join(top, "no-dashboard")
    os.environ["STUB_GAME_SECONDS"] = os.environ.get("STUB_GAME_SECONDS", "20")
    httpd = None
    try:
        t.setUpModule()
        sample, diner, farm, jam = build(top)
        os.environ["STUB_AGENTS"] = os.path.join(top, "sessions.json")
        sessions(os.environ["STUB_AGENTS"], top)
        with open(os.path.join(os.path.dirname(TOOLS), "docs", "add-a-project.md"), encoding="utf-8") as f:
            write(os.environ["DASHBOARD_HOME"], "docs/add-a-project.md", f.read())  # the Projects page links to it
        port = t.free_port()
        assert port != docs_server.NORMAL_PORT
        httpd, service = docs_server.make_server(sample, port, "tools/review.config.json")
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        httpd.projects.add(diner)
        lights = os.path.join(top, "sample-game-lights")
        command("feature.py", lights, "night-lights", "--blocked", "Should the lamps flicker?", "--session", "Sample session")
        command("report.py", lights, "night-lights", "--session", "Lights", "--note", "The first lamp lights at dusk.",
                "--picture", PICTURE, "--caption", "A sample picture", session="demo-lights")
        # jam-test reports without being listed, so it shows with an Add button and its note waits.
        command("report.py", os.path.join(top, "jam-test-level"), "first-level", "--session", "Jam session", "--note", "The map is half drawn.")
        httpd.projects.used(changed=True)
        print(f"""READY http://127.0.0.1:{port}/docs/#builds

To add on the Projects page: {farm}
To send a report yourself, run these in another PowerShell window:
$env:AGENT_WORK_HOME = "{os.environ['AGENT_WORK_HOME']}"
python "{os.path.join(TOOLS, 'report.py')}" barn-door --root "{os.path.join(top, 'sample-game-barn')}" --note "Hello from me"

Press Enter to stop and remove it all.""", flush=True)
        sys.stdin.readline()
    except KeyboardInterrupt:
        pass
    finally:
        if httpd:
            httpd.projects.stop()
            httpd.projects.first.service.stop()
            httpd.shutdown()
            httpd.server_close()
        time.sleep(1)  # a stand-in game may still hold its folder
        shutil.rmtree(top, onerror=t.remove_read_only)


if __name__ == "__main__":
    main()
