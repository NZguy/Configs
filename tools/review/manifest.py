"""Checks for values that come from a review branch, before any of them reach a command line or a path."""
import json
import re

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
TEST_NAME = re.compile(r"^[a-z0-9_]+$")
ENTRY = re.compile(r"^[A-Za-z0-9_]+$")
SAFE_PATH = re.compile(r"^[A-Za-z0-9._/-]+$")
UTC_TIME = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
DRIVE = re.compile(r"^[A-Za-z]:")
SESSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._:-]{0,79}$")
PUBLISHER_KINDS = ("local", "remote")
RESERVED = {"con", "nul", "aux", "prn"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}


class ManifestError(ValueError):
    pass


def valid_slug(slug):
    return bool(slug) and bool(SLUG.match(slug)) and slug not in RESERVED


def valid_test_name(name):
    return isinstance(name, str) and bool(TEST_NAME.match(name))


def valid_room(room):
    return (isinstance(room, str) and room.startswith("res://Scenes/") and room.endswith(".tscn")
            and ".." not in room and "\\" not in room and SAFE_PATH.match(room[len("res://"):]) is not None)


def valid_free_room(room):
    """Where a game that is not Godot starts its demo: plain text that can't pass for a command's option."""
    return isinstance(room, str) and 0 < len(room) <= 200 and room.isprintable() and not room.startswith("-")


def valid_entry(entry):
    return isinstance(entry, str) and bool(ENTRY.match(entry))


def safe_relative_path(path):
    """A relative path with no traversal, drive letter, backslash or unusual character, else None."""
    if not isinstance(path, str) or not path or path.startswith("/") or DRIVE.match(path):
        return None
    if "\\" in path or not SAFE_PATH.match(path):
        return None
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    return path


def feature_path(slug, path):
    """Checks that a repo path from the manifest lies under docs/features/<slug>/ and returns the part after it."""
    prefix = f"docs/features/{slug}/"
    if not isinstance(path, str) or not path.startswith(prefix):
        return None
    return safe_relative_path(path[len(prefix):])


def parse(text, slug, free_room=False):
    """Parses and checks review.json. Raises ManifestError naming the first problem.

    free_room: the project's commands don't use Godot, so the demo's room need not be a Godot scene.
    """
    if not valid_slug(slug):
        raise ManifestError(f"branch name '{slug}' is not a valid slug")
    try:
        data = json.loads(text)
    except (TypeError, ValueError) as e:
        raise ManifestError(f"review.json is not valid JSON: {e}")
    if not isinstance(data, dict):
        raise ManifestError("review.json must be an object")
    if data.get("schema") != 1:
        raise ManifestError("review.json schema must be 1")
    if data.get("slug") != slug:
        raise ManifestError(f"review.json slug '{data.get('slug')}' does not match the branch '{slug}'")
    title = data.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > 200:
        raise ManifestError("review.json needs a title of up to 200 characters")

    page = data.get("acceptancePage")
    if page is not None and feature_path(slug, page) is None:
        raise ManifestError("acceptancePage must be a plain path under docs/features/<slug>/")

    tests = data.get("acceptanceTests", [])
    if not isinstance(tests, list) or not all(valid_test_name(t) for t in tests):
        raise ManifestError("acceptanceTests must be a list of test names (a-z, 0-9, _)")

    demo = data.get("demoSlice")
    if demo is not None:
        if free_room:
            if not isinstance(demo, dict) or not valid_free_room(demo.get("room")):
                raise ManifestError("demoSlice.room must be up to 200 characters, not starting with -")
        elif not isinstance(demo, dict) or not valid_room(demo.get("room")):
            raise ManifestError("demoSlice.room must be a res://Scenes/ .tscn path")
        if not valid_entry(demo.get("entry", "start")):
            raise ManifestError("demoSlice.entry may only use letters, digits and underscores")

    host = data.get("host")
    if host is not None:
        if not isinstance(host, dict):
            raise ManifestError("host must be an object")
        results = host.get("results")
        if results is not None and feature_path(slug, results) is None:
            raise ManifestError("host.results must be a plain path under docs/features/<slug>/")

    publisher = data.get("publisher")
    if publisher is not None:
        if not isinstance(publisher, dict) or publisher.get("kind") not in PUBLISHER_KINDS:
            raise ManifestError("publisher.kind must be 'local' or 'remote'")
        session = publisher.get("session")
        if not isinstance(session, str) or not SESSION.match(session):
            raise ManifestError("publisher.session must be 1 to 80 letters, digits, spaces or . _ : -")

    return {
        "slug": slug,
        "title": title.strip(),
        "acceptancePage": page,
        "acceptanceTests": list(tests),
        "demoSlice": {"room": demo["room"], "entry": demo.get("entry", "start")} if demo else None,
        "publisher": {"kind": publisher["kind"], "session": publisher["session"]} if publisher else None,
        "host": {
            "commit": str(host.get("commit", ""))[:40] if host else "",
            "ranAt": str(host.get("ranAt", ""))[:40] if host else "",
            "results": host.get("results") if host else None,
        },
    }


def is_json(text):
    try:
        json.loads(text)
        return True
    except (ValueError, RecursionError):
        return False


def summarize_host_results(text):
    """Reads host-results.json into {passed, tests, errors}. Unreadable input gives passed None."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return {"passed": None, "tests": [], "errors": []}
    tests = []
    for entry in data.get("tests", []) if isinstance(data, dict) else []:
        if isinstance(entry, dict):
            tests.append({
                "scenario": str(entry.get("scenario", ""))[:80],
                "passed": entry.get("passed") is True,
                "ticks": entry.get("ticks") if isinstance(entry.get("ticks"), int) else None,
                "failures": [str(f)[:500] for f in entry.get("failures", []) if isinstance(entry.get("failures"), list)][:20],
            })
    errors = [str(e)[:500] for e in data.get("errors", [])][:20] if isinstance(data, dict) and isinstance(data.get("errors"), list) else []
    passed = bool(tests) and all(t["passed"] for t in tests) and not errors
    return {"passed": passed if tests else None, "tests": tests, "errors": errors}
