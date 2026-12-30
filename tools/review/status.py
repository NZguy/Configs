"""What a feature's status is: how it is written in progress.json, and which stage to show when copies differ.

Everything that reads a status goes through here, and tools/feature.py is the only thing that writes one. Nothing here
runs git or touches a file, so the rules can be tested on their own. features.py collects what they need.
"""
import json
import os
import re
from datetime import datetime, timezone

from .manifest import SESSION, UTC_TIME, valid_slug

WRITTEN = ("designing", "awaiting-approval", "approved", "building", "ready-for-review", "parked", "dropped")
LABELS = {"planned": "Planned", "designing": "Designing", "awaiting-approval": "Awaiting approval", "approved": "Approved",
          "building": "Building", "ready-for-review": "Ready for review", "done": "Done", "parked": "Parked", "dropped": "Dropped"}
STOPPED = ("parked", "dropped")
GATES = 6
SMALL_CHANGE = "small-change"
MAX_PROGRESS = 16 * 1024
MAX_TEXT = 200
MAX_TITLE = 80
MAX_HISTORY = 60
DOC_PATH = re.compile(r"^docs/[A-Za-z0-9._/-]+\.(md|html)$")
FIELDS = ("stage", "gatesPassed", "title", "next", "session", "updated", "blocked", "reason", "kind", "history")


def text_up_to(limit):
    return lambda v: isinstance(v, str) and bool(v.strip()) and len(v) <= limit


def is_time(v):
    try:
        return isinstance(v, str) and bool(UTC_TIME.match(v) and datetime.strptime(v, "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return False


def is_session(v):
    return isinstance(v, str) and bool(SESSION.match(v))


def is_event(v):
    return (isinstance(v, dict) and v.get("stage") in WRITTEN and is_time(v.get("at")) and is_session(v.get("session"))
            and (v.get("blocked") is None or text_up_to(MAX_TEXT)(v["blocked"])))


CHECKS = {
    "gatesPassed": lambda v: type(v) is int and 0 <= v <= GATES,
    "title": text_up_to(MAX_TITLE),
    "next": text_up_to(MAX_TEXT),
    "session": is_session,
    "updated": is_time,
    "blocked": text_up_to(MAX_TEXT),
    "reason": text_up_to(MAX_TEXT),
    "kind": lambda v: v == SMALL_CHANGE,
    "history": lambda v: isinstance(v, list) and all(is_event(e) for e in v),
}


def parse_progress(text, slug):
    """Reads progress.json into (progress, error, ignored fields). Progress is None when the file can't be used."""
    if len(text.encode("utf-8")) > MAX_PROGRESS:
        return None, "progress.json is over 16 KB", []
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as e:
        return None, f"progress.json is not valid JSON: {e}", []
    if not isinstance(data, dict) or data.get("schema") != 1:
        return None, "progress.json schema must be 1", []
    if data.get("slug") != slug:
        return None, f"progress.json slug '{str(data.get('slug'))[:80]}' does not match the folder '{slug}'", []
    old_block = data.get("stage") == "blocked"  # how a block was written before it became a mark on the stage
    if data.get("stage") not in WRITTEN and not old_block:
        return None, "progress.json stage must be one of " + ", ".join(WRITTEN), []
    ignored = [k for k, ok in CHECKS.items() if data.get(k) is not None and not ok(data[k])]
    progress = {"stage": data["stage"], **{k: None if k in ignored else data.get(k) for k in CHECKS}}
    history = data.get("history")
    progress["history"] = [e for e in history if is_event(e)] if isinstance(history, list) else []  # one bad line doesn't lose the rest
    if old_block:
        progress["stage"] = "building" if progress["gatesPassed"] else "designing"
        progress["blocked"] = progress["blocked"] or progress["next"] or "No reason given"
    return progress, None, ignored


def parse_roadmap(text, name="docs/roadmap.json"):
    """Reads roadmap.json into (epics, error). Epics are in order, each with its features in order."""
    try:
        data = json.loads(text)
        if not isinstance(data, dict) or data.get("schema") != 1:
            raise ValueError("schema must be 1")
        epics, seen = [], set()
        for epic in data["epics"]:
            page = epic.get("page")
            if not valid_slug(epic["id"]) or not text_up_to(MAX_TITLE)(epic["title"]):
                raise ValueError("an epic needs an id and a title")
            if page is not None and (not DOC_PATH.match(page) or ".." in page):
                raise ValueError(f"the page of {epic['id']} must be a page under docs/")
            features = []
            for f in epic["features"]:
                if not valid_slug(f["slug"]) or f["slug"] in seen:
                    raise ValueError(f"slug '{str(f['slug'])[:80]}' is not valid or is used twice")
                if not text_up_to(MAX_TITLE)(f["title"]) or not text_up_to(MAX_TEXT)(f["summary"]):
                    raise ValueError(f"{f['slug']} needs a title and a summary")
                seen.add(f["slug"])
                features.append({k: f[k] for k in ("slug", "title", "summary")})
            epics.append({"id": epic["id"], "title": epic["title"], "page": page, "features": features})
        return epics, None
    except (ValueError, RecursionError) as e:
        return [], f"{name} can't be used: {e}"
    except (KeyError, TypeError, AttributeError) as e:
        return [], f"{name} can't be used: {type(e).__name__} {e}"


# Which stage to show
#
# A copy is one place a feature's status can be: {"progress", "code", "acceptance", "worked", "only_progress"}.
# code: a file outside docs/ changed on its branch. worked: when its latest work was, in seconds.
# only_progress: progress.json is the only file that changed.


def finished(main):
    """Whether main holds the finished feature: one that was published for review, or an older one with no progress file.

    The file's stage doesn't matter, because asking for the merge is accepting it. One merged early was never published.
    """
    return bool(main and main["acceptance"] and (main["published"] or main["progress"] is None))


def seconds(updated):
    return datetime.strptime(updated, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp() if updated else None


def _result(stage, progress=None, **marks):
    result = {k: (progress or {}).get(k) for k in FIELDS}
    result["history"] = result["history"] or []
    result.update(stage=stage, label=LABELS[stage], guess=False, fromGit=False, stale=False)
    if stage == "done":
        result.update(blocked=None, next=None, gatesPassed=GATES)
    result.update(marks)
    return result


def _of_copy(copy, stale_minutes):
    """The stage of unpublished work: what its file says, corrected where git proves it wrong."""
    progress = copy["progress"]
    if progress is None:
        return _result("building" if copy["code"] or copy["acceptance"] else "designing", guess=True)
    if progress["stage"] == "approved" and copy["code"]:
        return _result("building", progress, fromGit=True)
    updated = seconds(progress["updated"])
    late = updated is not None and copy["worked"] is not None and copy["worked"] - updated > stale_minutes * 60
    return _result(progress["stage"], progress,
                   stale=late and progress["stage"] in ("designing", "building") and not progress["blocked"])


def shown(work, published, main, planned, stale_minutes):
    """The one status to show for a feature, or None if nothing says it exists.

    work: the newest unpublished copy with unmerged work. published: its unmerged review branch, with "at", the time of
    its commit. main: {"progress", "acceptance", "published"} from main. planned: whether it is on the roadmap.
    """
    done = finished(main)
    if work and done:
        before, now = main["progress"], work["progress"]
        if work["only_progress"] and (now is None or now["stage"] in ("ready-for-review", (before or {}).get("stage"))):
            work = None  # nothing new was started
        elif now is not None and now == before:
            work = {**work, "progress": None}  # left over from the last round
    if published:
        # The published version waits for the user, unless the agent has said something else since.
        progress = work and work["progress"]
        said = seconds(progress["updated"]) if progress else None
        before = seconds((published["progress"] or {}).get("updated")) or published["at"]
        if said is not None and said > before and progress["stage"] != "ready-for-review":
            return _of_copy(work, stale_minutes)
        newest = progress if said is not None and said > before else published["progress"]
        return _result("ready-for-review", newest)
    if work:
        return _of_copy(work, stale_minutes)
    if done:
        return _result("done", main["progress"])
    if main and main["progress"]:
        return _result(main["progress"]["stage"], main["progress"])
    if main and main["acceptance"]:
        return _result("building", guess=True)
    return _result("planned") if planned else None


def group(stage, kind, published, branch, here=False):
    """The list a feature belongs to in Builds. branch: whether it has a branch or local work.

    here: the dashboard's own project has its newest work in a folder on this PC, so it can be tried without GitHub."""
    if stage == "done":
        return SMALL_CHANGE if kind == SMALL_CHANGE else "done"
    if stage in STOPPED:
        return "stopped"
    return "ready" if stage == "ready-for-review" and (published or here) else "in-progress"


def stage_text(status):
    """For example "Building, gate 3 of 6"."""
    text = status["label"]
    if status["stage"] == "building" and status["gatesPassed"] is not None:
        text += f", gate {min(status['gatesPassed'] + 1, GATES)} of {GATES}"
    return text + (" (guess)" if status["guess"] else "")


COMMAND = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "feature.py").replace("\\", "/")


def start_prompt(feature, epic, project):
    """The text that Copy start prompt gives, to paste into any session."""
    slug = feature["slug"]
    lines = [f'Start the feature "{feature["title"]}" (slug: {slug}) in {project}, with the feature-design skill.',
             f"Its plan: {epic['page']}. " if epic["page"] else f"What it adds: {feature['summary']}. ",
             f'Set its status with: python {COMMAND} {slug} designing --session "this session\'s name"',
             "On a cloud computer, clone https://github.com/NZguy/Configs beside this repo and use ../Configs/tools/feature.py.",
             f"Then keep it current at each step. On a cloud computer, push feature/{slug} after each step so it shows on my dashboard."]
    lines[1] += f"Get the latest main first, and work on the branch feature/{slug}."
    return "\n".join(lines)
