"""Starts the Builds page on a throwaway repo with sample features, for checking the page in a browser.

Run from the repo root: python tools/review/tests/page_demo.py
It has its own work database, never the real one. With --damaged, that database can't be opened.
It prints the address and the repo's folder, and removes everything when you press Enter or stop it. Steps: docs/dashboard.md.
"""
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from review.tests import test_review as t  # noqa: E402

DOCS = os.path.join(os.path.dirname(t.TOOLS), "docs")
PICTURE = "roadmap.jpg"


class Cleanups:
    def __init__(self):
        self.actions = []

    def addCleanup(self, action):
        self.actions.append(action)


def command(fx, script, *args):
    """Runs a status or report command as an agent would."""
    subprocess.run([sys.executable, os.path.join(t.TOOLS, script), "--root", fx.root, *args], check=True, stdout=subprocess.DEVNULL)
    time.sleep(1.1)  # the times are in whole seconds


def main():
    t.setUpModule()
    cleanups = Cleanups()
    fx = t.LocalFixture(cleanups)
    try:
        # The page itself, committed on main as in the real repo.
        shutil.copytree(os.path.join(DOCS, "review"), os.path.join(fx.root, "docs", "review"))
        shutil.copy(os.path.join(DOCS, "index.html"), os.path.join(fx.root, "docs", "index.html"))
        fx.write("tools/review.config.json", '{"projectName": "the sample", "projectKey": "game"}')
        fx.commit("Add the page")
        t.git(fx.root, "push", "-q", "origin", "main")
        t.git(fx.agent, "pull", "-q", "--ff-only", "origin", "main")

        fx.feature("old-round", title="Old round", stage="ready-for-review", gatesPassed=5)
        fx.publish("old-round")
        fx.merge("old-round")
        t.git(fx.remote, "branch", "-D", "review/old-round")  # cleaned up, and still listed from main
        t.git(fx.root, "pull", "-q", "--ff-only", "origin", "main")
        t.git(fx.root, "checkout", "-q", "main")
        t.git(fx.root, "merge", "-q", "--ff-only", "origin/main")

        fx.push_review("crouch", data=t.manifest("crouch", title="Crouch and hide"), base="origin/main",
                       files={"docs/features/crouch/progress.json": t.progress("crouch", stage="ready-for-review", gatesPassed=5)})
        fx.refresh()
        # A design with no branch, in a second worktree on main's commit.
        tree = os.path.join(fx.dir, "design-tree")
        t.git(fx.root, "worktree", "add", "-q", "--detach", tree, "main")
        fx.write("docs/features/lantern/progress.json",
                 t.progress("lantern", title="Lantern", stage="awaiting-approval", gatesPassed=0, next=None), tree)
        fx.write("docs/features/lantern/design.html", "<!doctype html><title>Lantern design</title><h1>Lantern</h1>", tree)

        # Published, with its branch still open in a worktree: it can be tested and played with no pull.
        here = os.path.join(fx.dir, "vault-door")
        t.git(fx.root, "worktree", "add", "-q", "-b", "feature/vault-door", here, "main")
        fx.write("docs/features/vault-door/progress.json",
                 t.progress("vault-door", title="Vault door", stage="ready-for-review", gatesPassed=5, next=None), here)
        fx.write("docs/features/vault-door/review.json", t.json.dumps(t.manifest("vault-door", title="Vault door")), here)
        fx.write("docs/features/vault-door/acceptance.html", "<!doctype html><title>Acceptance</title><h1>Vault door</h1>", here)
        fx.commit("Publish vault door", here)
        t.git(here, "push", "-q", "origin", "feature/vault-door:review/vault-door")
        fx.refresh()

        # Ready for review and never pushed: tried from its folder.
        bank = os.path.join(fx.dir, "bank-shot")
        t.git(fx.root, "worktree", "add", "-q", "-b", "feature/bank-shot", bank, "main")
        fx.write("docs/features/bank-shot/progress.json",
                 t.progress("bank-shot", title="Bank shot", stage="ready-for-review", gatesPassed=5, next=None), bank)
        fx.write("docs/features/bank-shot/review.json", t.json.dumps(t.manifest("bank-shot", title="Bank shot")), bank)
        fx.write("docs/features/bank-shot/design.html", "<!doctype html><title>Bank shot design</title><h1>Bank shot</h1>", bank)
        fx.write("docs/features/bank-shot/acceptance.html", "<!doctype html><title>Acceptance</title><h1>Bank shot</h1>", bank)
        fx.commit("Bank shot ready", bank)

        fx.feature("enemy-hearing", title="Enemy hearing", next="Fix the demo run, then the full check.")
        fx.write("docs/features/enemy-hearing/acceptance.html", "<!doctype html><title>Acceptance</title><h1>Acceptance</h1>")
        fx.commit("Add footstep noise")
        for name in ("noise.txt", "ears.txt"):
            fx.write(name, "x")
        command(fx, "feature.py", "enemy-hearing", "building", "--gate", "3", "--next", "Have it reviewed")
        command(fx, "report.py", "enemy-hearing", "--note", "Guards now turn towards footsteps.\nRunning is heard from further away than walking.",
                "--picture", os.path.join(DOCS, "features", "feature-status", "screenshots", PICTURE), "--caption", "A sample picture")
        command(fx, "feature.py", "enemy-hearing", "--blocked", "Should guards hear through walls?")
        fx.refresh()
        if "--damaged" in sys.argv:
            fx.stop()
            with open(os.path.join(fx.work_home, "work.db"), "wb") as f:
                f.write(b"broken " * 900)
            fx.start()
        report = os.path.join(t.TOOLS, "report.py")
        print(f"""To send a report yourself, run these in another PowerShell window:
$env:AGENT_WORK_HOME = "{fx.work_home}"
python "{report}" enemy-hearing --root "{fx.root}" --note "Hello from me"
""")
        print(f"READY http://127.0.0.1:{fx.port}/docs/#builds\nMain folder: {fx.root}", flush=True)
        sys.stdin.readline()
    except KeyboardInterrupt:
        pass
    finally:
        for action in cleanups.actions:
            action()


if __name__ == "__main__":
    main()
