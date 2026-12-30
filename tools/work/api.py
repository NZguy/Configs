"""The /api/v1 addresses: send a report, read the plan and a feature's history, and get a picture.

review/api.py calls these, after its own checks: every request for the Host, and every POST for the Origin and the token.
"""
import re
import sqlite3
from urllib.parse import unquote

from .store import NoProject, Refused

API = "/api/v1/"
REPORTS = re.compile(r"^projects/([^/]+)/reports$")
ROADMAP = re.compile(r"^projects/([^/]+)/roadmap$")
FEATURE = re.compile(r"^projects/([^/]+)/features/([^/]+)$")
PICTURE = re.compile(r"^pictures/([^/]+)$")
TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


def get(handler, work, path, send_json):
    route = path[len(API):]
    store = work and work.store
    if not store:
        return send_json(handler, 503, {"error": (work and work.error) or "this dashboard has no database"})
    try:
        if ROADMAP.match(route):
            return send_json(handler, 200, store.roadmap(unquote(ROADMAP.match(route).group(1))))
        if FEATURE.match(route):
            project, slug = map(unquote, FEATURE.match(route).groups())
            found = store.feature(project, slug)
            return send_json(handler, 200 if found else 404, found or {"error": "no such feature"})
        if PICTURE.match(route):
            name = unquote(PICTURE.match(route).group(1))
            path = store.picture(name)
            return _send_picture(handler, path, name) if path else send_json(handler, 404, {"error": "no such picture"})
    except Refused as e:
        return send_json(handler, 404, {"error": str(e)})
    except (sqlite3.Error, OSError) as e:
        return send_json(handler, 503, {"error": f"the database can't be read: {e}"})
    return send_json(handler, 404, {"error": "no such route"})


def post(handler, work, path, body, send_json):
    match = REPORTS.match(path[len(API):])
    if not match:
        return send_json(handler, 404, {"error": "no such route"})
    store = work and work.store
    if not store:
        return send_json(handler, 503, {"error": (work and work.error) or "this dashboard has no database"})
    try:
        store.collect()  # what waited is older
        result = store.report(unquote(match.group(1)), body)
        return send_json(handler, 201 if result["stored"] == "new" else 200, result)
    except NoProject as e:
        return send_json(handler, 404, {"error": str(e)})
    except Refused as e:
        return send_json(handler, 400, {"error": str(e)})
    except (sqlite3.Error, OSError) as e:
        return send_json(handler, 503, {"error": f"the database can't be written: {e}"})


def _send_picture(handler, path, name):
    with open(path, "rb") as f:
        data = f.read()
    handler.send_response(200)
    handler.send_header("Content-Type", TYPES[name.rsplit(".", 1)[1]])
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Cross-Origin-Resource-Policy", "same-origin")
    handler.send_header("Cache-Control", "private, max-age=86400")  # the name is made from the contents
    handler.end_headers()
    handler.wfile.write(data)
