"""What tools/feature.py and tools/report.py share: they send a report to the dashboard, or save it for later.

A command never opens the database. If the dashboard is off, the report waits as a file in the outbox.
"""
import hashlib
import http.client
import json
import os
import platform
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

from review.manifest import valid_slug

SECONDS = 2  # how long to wait for the dashboard
MAX_PICTURE = 10 * 1024 * 1024
STARTS = {"png": b"\x89PNG\r\n\x1a\n", "jpg": b"\xff\xd8\xff", "webp": b"RIFF"}
REFUSALS = (400, 413)  # anything else, such as 404 from another program on that port, is not an answer about the report


class Wrong(Exception):
    """The dashboard refused the report, or a picture can't be used."""


def normal_home():
    return os.path.join(os.path.expanduser("~"), ".agent-work")


def home():
    return os.environ.get("AGENT_WORK_HOME") or normal_home()


def project(root):
    """{"key", "name"} from the project's settings. key is None when nothing should be reported."""
    try:
        with open(os.path.join(root, "tools", "review.config.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    key = data.get("projectKey")
    return {"key": key if isinstance(key, str) and valid_slug(key) else None, "name": str(data.get("projectName") or "this project")}


def reports(root):
    """Whether commands in this folder report. A cloud computer has no work folder, because only the dashboard makes it."""
    return bool(project(root)["key"]) and os.path.isdir(home())


def write_file(path, data):
    """Replaces the file in one step, so nobody reads half of it."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    partial = f"{path}.{uuid.uuid4().hex}.partial"
    with open(partial, "wb") as f:
        f.write(data)
    for attempt in range(20):
        try:
            os.replace(partial, path)
            return
        except PermissionError:  # Windows, while another program is reading it
            if attempt == 19:
                os.remove(partial)
                raise
            time.sleep(0.05)


def git(root, *args):
    if not os.path.exists(os.path.join(root, ".git")):
        return None
    try:
        done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=10,
                              env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else None


def picture(path, caption):
    """Copies a picture into the work folder, under a name made from its contents."""
    try:
        if os.path.getsize(path) > MAX_PICTURE:
            raise Wrong(f"{path} is over 10 MB.")
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise Wrong(f"{path} can't be read: {e.strerror}.")
    kind = next((k for k, start in STARTS.items() if data.startswith(start) and (k != "webp" or data[8:12] == b"WEBP")), None)
    if kind is None:
        raise Wrong(f"{path} is not a PNG, JPG or WebP picture.")
    name = f"{hashlib.sha256(data).hexdigest()}.{kind}"
    target = os.path.join(home(), "pictures", name)
    if not os.path.exists(target):
        write_file(target, data)
    return {"file": name, "caption": caption}


def report(root, feature, kind, at, session, **fields):
    """Sends one report. Returns True if it was stored, or False if it was saved for later. Raises Wrong if it was refused."""
    who = {k: v for k, v in (("id", os.environ.get("CLAUDE_CODE_SESSION_ID")), ("name", session)) if v}
    data = {"key": str(uuid.uuid4()), "feature": feature, "kind": kind, "created_at": at, "session": who or None,
            "host": platform.node() or None, "folder": root, "branch": git(root, "symbolic-ref", "--short", "-q", "HEAD"),
            "commit": git(root, "rev-parse", "HEAD"), **fields}
    data = {k: v for k, v in data.items() if v is not None}
    key = project(root)["key"]
    try:
        token = ask("/api/review/token")["token"]
        try:
            send(f"/api/v1/projects/{key}/reports", data, token)
            return True
        except urllib.error.HTTPError as e:
            if e.code in REFUSALS:
                raise Wrong(problem(e))
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        pass
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + f"-{data['key']}.json"
    write_file(os.path.join(home(), "outbox", name), json.dumps({"project": key, "report": data}, indent=2, ensure_ascii=False).encode("utf-8"))
    return False


def problem(error):
    try:
        return str(json.loads(error.read())["error"])
    except (OSError, ValueError, KeyError, TypeError):
        return f"the dashboard answered {error.code}"


def address():
    with open(os.path.join(home(), "server.json"), encoding="utf-8") as f:
        return f"http://127.0.0.1:{int(json.load(f)['port'])}"


def ask(path):
    with urllib.request.urlopen(address() + path, timeout=SECONDS) as answer:
        return json.load(answer)


def send(path, data, token):
    request = urllib.request.Request(address() + path, data=json.dumps(data).encode("utf-8"), method="POST",
                                     headers={"Origin": address(), "X-Review-Token": token, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=SECONDS) as answer:
        return json.load(answer)


def updates(root, slug):
    """A feature's updates from the dashboard, newest first, or None if it doesn't answer."""
    try:
        return ask(f"/api/v1/projects/{project(root)['key']}/features/{slug}")["updates"]
    except urllib.error.HTTPError as e:
        return [] if e.code == 404 and problem(e) == "no such feature" else None
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        return None


def blocks(root):
    """{slug: why it is blocked, or None} from the dashboard, or None if it doesn't answer."""
    try:
        plan = ask(f"/api/v1/projects/{project(root)['key']}/roadmap")
        return {f["slug"]: f["blocked_reason"] for f in [f for e in plan["epics"] for f in e["features"]] + plan["other"]}
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        return None
