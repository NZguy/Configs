"""HTTP routes for the Builds view, with the security checks every request must pass.

- Host must be 127.0.0.1:<port> or localhost:<port> on every request (blocks DNS rebinding).
- POSTs need a matching Origin and the session token in X-Review-Token (blocks other websites).
- Files from a branch are served with a sandbox CSP, so a branch's page can't call this API.
"""
import hmac
import json
import mimetypes
import re
from urllib.parse import parse_qs, unquote, urlsplit

from work import api as work_api

from . import pages
from .gitops import GitError
from .service import ApiError

API = "/api/review/"
SESSIONS = "/api/v1/sessions"  # needs no database, so it is matched before work_api
FILES = "/review-files/"
LOCAL_FILES = "/local-files/"
MAIN_FILES = "/main-files/"
REMOTE_FILES = "/remote-files/"
PROJECT_FILES = re.compile(r"^/projects/([^/]+)(/[a-z]+-files/.*)$")  # the same four, for another listed project
MAX_BODY = 64 * 1024
DISCARDED = 1024 * 1024  # how much of a refused body is read
BRANCH_ACTION = re.compile(r"^branches/([^/]+)/([a-z-]+)$")
REMOTE = re.compile(r"^remote/([^/]+)$")
LOCAL = re.compile(r"^local/([^/]+)$")
MERGED = re.compile(r"^merged/([^/]+)$")
MERGED_ACTION = re.compile(r"^merged/([^/]+)/(run|play)$")
BRANCH = re.compile(r"^branches/([^/]+)$")
SANDBOX_CSP = "sandbox allow-scripts allow-forms; default-src 'self' 'unsafe-inline' data:; connect-src 'none'"


def allowed_hosts(port):
    return {f"127.0.0.1:{port}", f"localhost:{port}"}


def host_ok(handler, port):
    return handler.headers.get("Host", "") in allowed_hosts(port)


def is_private_static(path):
    """Refuses TestResults/review/, where an older layout kept the dashboard's state, in case a copy is still there.

    Segments are normalised the way the file system sees them: empty and "." segments dropped, and trailing dots
    and spaces stripped (Windows ignores them), so "/TestResults/./review" and "//testresults//review." match too.
    """
    raw = unquote(path).replace("\\", "/").split("/")
    if ".." in raw:
        return True
    segments = [s.rstrip(". ").lower() for s in raw if s not in ("", ".")]
    return segments[:2] == ["testresults", "review"]


def send_json(handler, status, payload):
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    handler.wfile.write(body)


def _asked(url):
    """The ?project= of a route about one project's features. None means the first project, as before there were several."""
    return parse_qs(url.query).get("project", [None])[0]


def handle_get(handler, projects, port):
    """Returns True if the path belonged to the review routes."""
    url = urlsplit(handler.path)
    service, path = projects.first.service, url.path
    other = PROJECT_FILES.fullmatch(path)
    if other:
        try:
            service, path = projects.service(unquote(other.group(1))), other.group(2)
        except ApiError as e:
            send_json(handler, e.status, e.payload)
            return True
    for prefix, read in ((FILES, service.file), (LOCAL_FILES, service.local_file), (MAIN_FILES, service.main_file),
                         (REMOTE_FILES, service.remote_file)):
        if path.startswith(prefix):
            _serve_file(handler, read, path[len(prefix):])
            return True
    if url.path == SESSIONS:
        send_json(handler, 200, service.sessions.answer())
        return True
    if url.path.startswith(work_api.API):
        work_api.get(handler, service.work, url.path, send_json)
        return True
    if not url.path.startswith(API):
        return False
    route = url.path[len(API):]
    try:
        if route == "token":
            send_json(handler, 200, {"token": service.token, "port": port})
        elif route == "branches":
            send_json(handler, 200, service.branches())
        elif route == "builds":
            send_json(handler, 200, projects.builds())
        elif route == "roadmap":
            send_json(handler, 200, projects.roadmap())
        elif route == "docs":
            send_json(handler, 200, {"docs": projects.documents()})
        else:
            _project_get(handler, projects, _asked(url), url, route)
    except ApiError as e:
        send_json(handler, e.status, e.payload)
    except GitError as e:
        send_json(handler, 502, {"error": f"git: {e}"})
    return True


def _project_get(handler, projects, key, url, route):
    service = projects.service(key)
    if REMOTE.match(route):
        send_json(handler, 200, service.remote_detail(unquote(REMOTE.match(route).group(1))))
    elif MERGED.match(route):
        send_json(handler, 200, service.merged_detail(unquote(MERGED.match(route).group(1))))
    elif LOCAL.match(route):
        send_json(handler, 200, service.local_detail(unquote(LOCAL.match(route).group(1))))
    elif route == "job":
        since = parse_qs(url.query).get("since", ["0"])[0]
        send_json(handler, 200, {"job": service.job(int(since) if since.isdigit() else 0)})
    elif BRANCH.match(route):
        send_json(handler, 200, service.detail(unquote(BRANCH.match(route).group(1))))
    else:
        send_json(handler, 404, {"error": "no such route"})
        return
    if not route.startswith(("job", "branches")) or BRANCH.match(route):
        projects.used(key)  # one of its features is being looked at


def checked_body(handler, token, port):
    """The body of a POST from our own page or commands, or None after answering what is wrong with it."""
    try:
        length = int(handler.headers.get("Content-Length", "0"))
    except ValueError:
        length = -1

    def refuse(code, error):
        # Closing with the body unread makes Windows drop the connection, sometimes before the answer arrives.
        handler.rfile.read(min(max(length, 0), DISCARDED))
        send_json(handler, code, {"error": error})

    if handler.headers.get("Origin", "") not in {f"http://{h}" for h in allowed_hosts(port)}:
        return refuse(403, "wrong origin")
    if not hmac.compare_digest(handler.headers.get("X-Review-Token", "").encode(), token.encode()):
        return refuse(403, "missing or wrong token")
    if not handler.headers.get("Content-Type", "").startswith("application/json"):
        return refuse(415, "send JSON")
    if length < 0 or length > MAX_BODY:
        return refuse(413, "request too large")
    try:
        body = json.loads(handler.rfile.read(length) or b"{}")
        if not isinstance(body, dict):
            raise ValueError
    except (ValueError, RecursionError):
        send_json(handler, 400, {"error": "body must be a JSON object"})
        return None
    return body


def handle_post(handler, projects, port):
    url = urlsplit(handler.path)
    service = projects.first.service
    if not url.path.startswith((API, work_api.API)):
        send_json(handler, 404, {"error": "no such route"})
        return
    body = checked_body(handler, service.token, port)
    if body is None:
        return
    if url.path == SESSIONS + "/seen":
        sid, since = body.get("id"), body.get("since")
        if isinstance(sid, str) and type(since) is int and service.sessions.seen(sid, since):
            send_json(handler, 200, {"seen": True})
        else:
            send_json(handler, 409, {"error": "that session has changed, or is not finished"})
        return
    if url.path.startswith(work_api.API):
        work_api.post(handler, service.work, url.path, body, send_json)
        report = work_api.REPORTS.fullmatch(url.path[len(work_api.API):])
        if report:
            projects.used(unquote(report.group(1)), reported=True)
        return

    route, key = url.path[len(API):], _asked(url)
    try:
        if route not in ("refresh", "projects"):
            service = projects.service(key)
        if route == "setup":
            send_json(handler, 202, service.setup())
        elif route == "refresh":
            service.refresh()
            projects.refresh()
            send_json(handler, 200, service.branches())
        elif route == "projects":
            send_json(handler, 200, _projects(projects, body))
        elif route == "job/cancel":
            send_json(handler, 200, service.cancel())
        elif MERGED_ACTION.match(route):
            slug, action = MERGED_ACTION.match(route).groups()
            act = service.run_merged if action == "run" else service.play_merged
            send_json(handler, 202, act(unquote(slug)))
        elif BRANCH_ACTION.match(route):
            slug, action = BRANCH_ACTION.match(route).groups()
            slug = unquote(slug)
            result = _branch_action(service, slug, action, body)
            if result is None:
                send_json(handler, 404, {"error": "no such action"})
            else:
                send_json(handler, 202 if action in ("pull", "run", "run-here", "play-here") else 200, result)
        else:
            send_json(handler, 404, {"error": "no such route"})
    except ApiError as e:
        send_json(handler, e.status, e.payload)
    except GitError as e:
        send_json(handler, 502, {"error": f"git: {e}"})
    finally:
        if route != "projects":  # adding and removing are not about the first project
            projects.used(key, pressed=True)  # whatever was pressed, the next answer reads the project again


def _projects(projects, body):
    """{"folder", "check": true} looks at a folder, {"folder"} adds it, {"key", "hidden"} takes it off the list or back."""
    if isinstance(body.get("key"), str) and isinstance(body.get("hidden"), bool):
        return projects.hide(body["key"], body["hidden"])
    if "folder" not in body:
        raise ApiError(400, "send a folder, or a key and hidden")
    return (projects.look if body.get("check") is True else projects.add)(body["folder"])


def _branch_action(service, slug, action, body):
    if action == "pull":
        return service.pull(slug)
    if action == "run":
        tests = body.get("tests")
        return service.run_tests(slug, body.get("suite"), tests if isinstance(tests, list) else None)
    if action == "play":
        return service.play(slug, body.get("mode"))
    if action == "run-here":
        return service.run_here(slug, body.get("suite"))
    if action == "play-here":
        return service.play_here(slug, body.get("mode"))
    if action == "mark":
        take = body.get("takeBack", False)
        if not isinstance(take, bool):
            raise ApiError(400, "takeBack is true or false.")
        if take:
            if "playtested" in body or "approved" in body:
                raise ApiError(400, "takeBack goes alone, without playtested or approved.")
            return service.take_back(slug)
        return service.mark(slug, body.get("playtested") is True, body.get("approved") is True)
    if action == "notes":
        return service.notes(slug, body.get("text") if isinstance(body.get("text"), str) else "", body.get("retry") is True)
    if action == "commit":
        return service.commit(slug, body.get("message") if isinstance(body.get("message"), str) else "")
    if action == "throw-away":
        return service.throw_away(slug, body.get("confirm"))
    if action == "discard":
        return service.discard(slug, body.get("force") is True)
    if action == "clean-up":
        seen = body.get("sha")
        return service.clean_up(slug, body.get("confirm"), seen if isinstance(seen, str) and seen else None)
    if action == "delete-remote":
        return service.delete_remote(slug, body.get("confirm"))
    return None


def _serve_file(handler, read, rest):
    slug, _, relpath = rest.partition("/")
    try:
        safe, data = read(unquote(slug), unquote(relpath))
    except ApiError as e:
        send_json(handler, e.status, e.payload)
        return
    except GitError as e:
        send_json(handler, 502, {"error": f"git: {e}"})
        return
    ctype = mimetypes.guess_type(safe)[0] or "application/octet-stream"
    if ctype.startswith("text/") or ctype in ("application/json", "application/javascript"):
        ctype += "; charset=utf-8"
    page = pages.with_menu(f"{unquote(slug)}/{safe}", data, handler.headers)
    if page:
        ctype, data = page
    handler.send_response(200)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Content-Security-Policy", SANDBOX_CSP)
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(data)
