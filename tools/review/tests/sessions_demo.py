"""Starts the Sessions page on throwaway folders, with stub.py in place of claude.exe, and moves it one step per Enter.

Run from the repo root: python tools/review/tests/sessions_demo.py
It has its own work database, never the real one. It removes everything when the last step is done or you stop it.
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from review.tests import test_review as t  # noqa: E402
from review.tests.page_demo import Cleanups  # noqa: E402
from work import client  # noqa: E402


def session(sid, name, status="idle", waiting=None):
    return {"sessionId": sid, "name": name, "status": status, **({"waitingFor": waiting} if waiting else {})}


def command(fx, script, sid, slug, *args):
    """Runs a status or report command as the session would."""
    subprocess.run([sys.executable, os.path.join(t.TOOLS, script), "--root", fx.root, slug, *args],
                   check=True, stdout=subprocess.DEVNULL, env={**os.environ, "CLAUDE_CODE_SESSION_ID": sid})
    time.sleep(1.1)  # the times are in whole seconds


def main():
    t.setUpModule()
    cleanups = Cleanups()
    agents = None
    try:
        fx = t.LocalFixture(cleanups, config_overrides={"claudeCommand": [t.PY, t.STUB]})
        agents = os.path.join(fx.dir, "agents.json")

        def show(sessions):
            """What Claude's list says from now on: sessions, or "fail"."""
            client.write_file(agents, (sessions if isinstance(sessions, str) else json.dumps(sessions)).encode("utf-8"))
            fx.service.sessions.read_once()

        client.write_file(agents, b"[]")
        os.environ["STUB_AGENTS"] = agents

        # One review build nobody has looked at, and features in progress on this PC.
        fx.push_review("bullet-fix", data=t.manifest("bullet-fix", title="Bullet trail fix"),
                       files={"docs/features/bullet-fix/progress.json": t.progress("bullet-fix", title="Bullet trail fix",
                                                                                   stage="ready-for-review", gatesPassed=5)})
        fx.write("tools/review.config.json", '{"projectName": "the sample", "projectKey": "game"}')
        fx.commit("Add the settings")
        fx.refresh()
        for slug, title, sid, stage, next_step in (
                ("live-agent-status", "Live agent status", "infra", "designing", "Approve the design"),
                ("level-tools", "Level tools", "level", "building", "Run the demo scenario")):
            t.git(fx.root, "checkout", "-q", "main")
            fx.feature(slug, title=title)
            command(fx, "feature.py", sid, slug, stage, "--next", next_step, "--session", title, "--title", title)
            if slug == "live-agent-status":  # a second session on the same feature
                command(fx, "report.py", "helper", slug, "--note", "Helping.", "--session", "Infra helper")
            fx.commit(f"Status of {slug}")
        fx.refresh()
        os.environ["CLAUDE_CODE_SESSION_ID"] = "fix"  # its feature is not in this folder, so report.py can't send this
        client.report(fx.root, "bullet-fix", "note", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "Bullet fix",
                      message="Fixed.", title="Bullet trail fix")

        infra = session("infra", "Infra", "waiting", "input needed")
        helper = session("helper", "Infra helper", "busy")
        level = session("level", "Level tools", "busy")
        fix, docs = session("fix", "Bullet fix"), session("docs", "Docs review")
        other = session("orchestrator", "Feature Orchestrator")
        show([infra, helper, level, {**fix, "status": "busy"}, {**docs, "status": "busy"}, other])
        show([infra, helper, level, fix, docs, other])
        print(f"READY http://127.0.0.1:{fx.port}/docs/#builds\nTurn on alerts in Builds, then press Enter for each step.", flush=True)

        def step(number, what):
            sys.stdin.readline()
            print(f"Step {number}: {what}", flush=True)

        step(1, "Level tools asks for a permission. The count is 3, with a notification.")
        show([infra, helper, session("level", "Level tools", "waiting", "permission prompt"), fix, docs, other])
        step(2, "Level tools finishes. The count is 2.")
        done = session("level", "Level tools")
        show([infra, helper, done, fix, docs, other])
        step(3, 'Level tools leaves the list. It stays under Finished, "Not running".')
        show([infra, helper, fix, docs, other])
        step(4, "The list can't be read. The count is 1?.")
        show("fail")
        step(5, "The list is back. The count is 2, with no new notification.")
        show([infra, helper, done, fix, docs, other])
        step(6, 'The server stops answering. The page says "can\'t read" after about 40 s.')
        fx.httpd.shutdown()
        fx.httpd.server_close()
        print("Press Enter to remove everything.", flush=True)
        sys.stdin.readline()
    except KeyboardInterrupt:
        pass
    finally:
        for action in cleanups.actions:
            action()


if __name__ == "__main__":
    main()
