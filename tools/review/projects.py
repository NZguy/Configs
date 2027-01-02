"""The projects the dashboard tracks: a ReviewService for each one, behind the same routes.

The first project is the folder the server was started for. The others are added on the Projects page and kept in the
work database. Builds and Roadmap answers are worked out for one project at a time, kept, and given at once. Whether a
job or a game is running is read when the page asks. A project that can't be read shows why and leaves the others alone.

Adding a project writes nothing into its folder, and a folder that is gone is never made again.
"""
import json
import os
import re
import sqlite3
import threading
import time
from datetime import datetime

from work import client
from work.store import CantOpen, Refused, Store, utc

from . import documents
from .config import Config
from .features import ROADMAP, dashboard_home, is_dashboard_roadmap
from .gitops import folder_prefix, norm, read_git, repo_top
from .manifest import valid_slug
from .service import ApiError, ReviewService

SETTINGS = os.path.join("tools", "review.config.json")
IN_USE_SECONDS = 900  # after a report, a button or a look at one of its features
BUSY_EVERY = 10
QUIET_EVERY = 300
NEVER = float("-inf")
UNLISTED_SECONDS = 30 * 86400  # how long a folder that reported is offered for adding


class Project:
    def __init__(self, key, name, folder, hidden=False, first=False):
        self.key, self.name, self.folder, self.hidden, self.first = key, name, folder, hidden, first
        self.service = None
        self.problem = None  # why it can't be read
        self.warning = None  # something to put right that stops nothing
        self.cache = None  # (the builds answer, the roadmap answer)
        self.read_at = None  # when it was last read, as seconds since 1970
        self.read = None  # the same on the monotonic clock
        self.used = NEVER
        self.due = False  # next in line for a turn
        self.asked = None  # when a report or a button last asked for it, until it is read
        self.changes = self.seen = 0  # buttons pressed on it, and how many the last read came after
        self.stamp = None  # the settings file's time when the service was made
        self.cloning = False  # its review copy was asked for
        self.lock = threading.RLock()

    @property
    def stale(self):
        """Something was done to it with a button, so the next answer reads it first."""
        return self.changes != self.seen

    def press(self):
        self.changes += 1


def common_dir(folder):
    """The repo's shared git folder, which every worktree of it names. None without git."""
    top = repo_top(folder)
    out = top and read_git(folder, ["rev-parse", "--git-common-dir"], check=False, top=top)
    return os.path.realpath(os.path.join(folder, out.strip())) if out else None


def within(path, folder):
    return (norm(os.path.realpath(path)) + os.sep).startswith(norm(os.path.realpath(folder)) + os.sep)


def slug_of(folder):
    return re.sub(r"[^a-z0-9]+", "-", os.path.basename(os.path.normpath(folder)).lower()).strip("-")[:56] or "project"


def free_key(wanted, taken):
    key, number = wanted, 1
    while key in taken or not valid_slug(key):
        number += 1
        key = f"{wanted}-{number}"
    return key


def settings_stamp(folder):
    try:
        return os.stat(os.path.join(folder, SETTINGS)).st_mtime_ns
    except OSError:
        return None


def load_config(folder):
    """The folder's settings, or the defaults when it has no settings file."""
    if os.path.isfile(os.path.join(folder, SETTINGS)):
        return Config.load(folder, SETTINGS)
    return Config(folder, {})


class Projects:
    busy_every = BUSY_EVERY
    quiet_every = QUIET_EVERY
    in_use_seconds = IN_USE_SECONDS

    def __init__(self, root, config_path, home, pages):
        """root: the first project's folder. config_path: its settings file, or None. home: the work folder, or None.

        pages: where this server shows the dashboard's own documents.
        """
        self.home, self.pages = home, pages
        self.fresh = False  # reads every project on every answer, for tests and a server that does not poll
        self.store, self.store_error = None, None
        self._lock = threading.RLock()  # over the list of projects
        self._homes = {}  # a folder that reported -> the folder to offer for it
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._poll_wake = threading.Event()
        self._threads = []
        if home:
            try:
                self.store = Store(home)
            except (CantOpen, OSError) as e:
                self.store_error = str(e)
        rows = self._listed()

        root = os.path.abspath(root)
        config = Config.load(root, config_path) if config_path else Config(root, {})
        mine = next((r for r in rows if norm(r["folder"]) == norm(root)), None)
        taken = (self._try(Store.keys) or set()) | {r["key"] for r in rows}
        key = mine["key"] if mine else config.project_key or free_key(slug_of(root), taken)
        name = config.project_name if config.named else os.path.basename(root)
        self.first = Project(key, name, root, first=True)  # never hidden: it takes in reports and backs up for all
        self.token = None
        self.first.service = self._service(self.first, config)
        self.token = self.first.service.token
        if self.first.service.work:
            self.first.service.work.check()  # takes in what waited, before anything is answered
        self._entries = []
        self.first.service.open_sessions(home)
        self.first.service.sessions.projects = self.listed_entries
        self.first.service.on_stop = self.stop
        self.all = [self.first]
        for r in rows:
            if r["key"] != key and norm(r["folder"]) != norm(root):
                self.all.append(Project(r["key"], r["name"], r["folder"], r["hidden"]))
        if self.store:
            self._try(Store.set_folder, key, root, False)
        self._write_list()

    # The database

    def _try(self, action, *args):
        """One step on the store, or None when there is no database or it can't be used."""
        if not self.store:
            return None
        try:
            return action(self.store, *args)
        except (sqlite3.Error, OSError, Refused) as e:
            self.store_error = f"The database can't be used: {e}"
            return None

    def _listed(self):
        return self._try(Store.listed) or []

    def _write_list(self):
        """projects.json, which the report commands read to find the key of a folder that has no settings file."""
        found = []
        for p in self.all:
            shared = common_dir(p.folder) if os.path.isdir(p.folder) else None
            found.append({"key": p.key, "name": p.name, "folder": p.folder, "git": shared,
                          "inside": folder_prefix(p.folder) if shared else "", "first": p.first})
        self._entries = found
        if not (self.store and self.home):
            return
        try:
            client.write_file(os.path.join(self.home, "projects.json"), json.dumps({"projects": found}, indent=2).encode("utf-8"))
        except OSError as e:
            self.store_error = f"projects.json can't be written: {e}"

    def listed_entries(self):
        """The shown projects' entries of projects.json, for finding a session's project."""
        keys = {p.key for p in self.shown()}
        return [e for e in self._entries if e["key"] in keys]

    # One service for each project

    def _service(self, p, config=None):
        if config is None:
            p.stamp = settings_stamp(p.folder)
            config = load_config(p.folder)
        if not config.named and not p.first:  # the first keeps "this project", as it always read
            config.project_name = p.name
        service = ReviewService(config, self.token, added=not p.first)
        service.url_prefix = "" if p.first else f"/projects/{p.key}"
        service.features.own = p.first
        service.features.pages = self.pages
        service.local.elsewhere = lambda: [q.folder for q in self.all if q is not p]
        if self.home:
            service.open_work(self.home, self.store, p.key, p.name)
        if not p.first:
            service.sessions = self.first.service.sessions
        service.changed = p.press
        p.warning = None
        if config.project_key and config.project_key != p.key:
            p.warning = (f'Its settings now say projectKey "{config.project_key}", but it is listed as "{p.key}". '
                         "Change it back in tools/review.config.json.")
        return service

    def _open(self, p):
        """The project's service, made or made again if its settings changed. Raises with why it can't be."""
        if not os.path.isdir(p.folder):
            raise ApiError(409, f"The folder is gone: {p.folder}")
        if p.first:
            return p.service
        if repo_top(p.folder) is None:
            raise ApiError(409, "This folder has no Git repo any more. Run git init in it.")
        service = p.service
        idle = service is None or (not service.runner.busy_with() and not any(map(service.games.running, list(service.games.procs))))
        if service is None or (idle and settings_stamp(p.folder) != p.stamp):
            try:
                p.service = self._service(p)
            except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
                p.service = None
                raise ApiError(409, f"tools/review.config.json can't be used: {e}")
        return p.service

    def service(self, key=None):
        """The service for a route: the first project's without ?project=."""
        if key is None or key == self.first.key:
            return self.first.service
        p = next((p for p in self.all if p.key == key and not p.hidden), None)
        if p is None:
            raise ApiError(404, "no such project")
        with p.lock:
            service = self._open(p)
        return service

    def folder_of(self, key):
        """A listed project's folder, for its documents. None when no project has this key, or it is removed."""
        return next((p.folder for p in self.shown() if p.key == key), None)

    def documents(self):
        """Every shown project's documents. The dashboard's own go with the first project, as its roadmap does."""
        found = []
        for p in self.shown():
            if p.first:  # the index page takes the place of its docs/index.html
                found += documents.listing(p.folder, p.key, skip=("docs/index.html",))
            else:
                found += documents.listing(p.folder, p.key, address=f"/projects/{p.key}/")
        own = dashboard_home()
        listed = any(norm(os.path.realpath(p.folder)) == norm(os.path.realpath(own)) for p in self.shown())
        if not self.first.hidden and not listed:
            found += documents.listing(own, self.first.key, "dashboard/", "/dashboard/", skip=("docs/index.html",))
        return found

    def unlisted(self):
        """[{folder, lastReport}] for folders that reported with a key no listed project has, newest first."""
        found = {}
        listed = {norm(os.path.realpath(p.folder)) for p in self.all}
        keys = {p.key for p in self.all}
        for path, key, at in self._try(Store.unlisted, utc(time.time() - UNLISTED_SECONDS)) or []:
            # A share that is away holds everything up, so it is not touched.
            if key in keys or path.replace("/", "\\").startswith("\\\\") or not os.path.isabs(path) or not os.path.isdir(path):
                continue
            folder = self._main_folder(path, key)
            if norm(os.path.realpath(folder)) not in listed and folder not in found:
                found[folder] = datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()
        return [{"folder": folder, "lastReport": at} for folder, at in found.items()]

    def _main_folder(self, path, key):
        """The same place in the repo's main worktree, when a worktree reported and its settings give the same key."""
        if (path, key) not in self._homes:
            shared = common_dir(path)
            main = shared and os.path.basename(shared) == ".git" and os.path.normpath(
                os.path.join(os.path.dirname(shared), folder_prefix(path)))
            try:
                same = main and load_config(main).project_key == key
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                same = False
            self._homes[(path, key)] = main if same else os.path.realpath(path)
        return self._homes[(path, key)]

    def used(self, key=None, pressed=False, reported=False):
        """A report, a button or a look at one of its features: it is read often for a while.

        After a button, the next answer reads it first. After a report or a button it is also next in the reading turn,
        which wakes at once.
        """
        for p in self.all:
            if p.key == (key or self.first.key):
                p.used = time.monotonic()
                if not (pressed or reported):
                    continue
                if pressed:
                    p.press()
                if p.service:
                    p.service.local.forget()  # what was just written must be seen
                p.due, p.asked = True, p.used
                self._wake.set()

    # Reading

    def shown(self):
        return [p for p in self.all if not p.hidden]

    def compute(self, p):
        """Reads one project. Whatever is wrong with it stays with it."""
        with p.lock:
            p.due, p.asked, changes = False, None, p.changes
            try:
                service = self._open(p)
                service.choose_git()
                service.features.own_roadmap = not any(
                    q is not p and is_dashboard_roadmap(os.path.join(q.folder, *ROADMAP.split("/"))) for q in self.shown())
                if not p.first and service.remote and not service.git.ready() and not p.cloning:
                    p.cloning = True  # once: a failed copy shows why, and Set up asks again
                    service.setup()
                builds = service.builds()
                p.cache, p.problem = (builds, service.roadmap(builds)), None
            except Exception as e:  # the others must still load
                p.cache, p.problem = None, str(e) or type(e).__name__
            p.read_at, p.read, p.seen = time.time(), time.monotonic(), changes

    def _bring_up_to_date(self):
        for p in self.shown():
            # Only the first project is waited for at the start. Another shows "reading" until its first turn. Apart
            # from that, an answer waits only for a project whose button was just pressed.
            if self.fresh or (p.first and p.read is None):
                self.compute(p)
            elif p.stale:
                with p.lock:
                    if p.stale:  # the turn may have read it meanwhile
                        self.compute(p)

    def _live(self, p, branch):
        """A branch as it was read, with whether its game is running now."""
        return {**branch, "gameRunning": p.service.games.running(branch["slug"])} if branch else None

    def _state(self, p):
        service, errors = p.service, []
        if p.problem:
            errors.append(p.problem)
        if p.warning:
            errors.append(p.warning)
        job = None
        if service and not p.hidden and not p.problem:
            config = service.config
            # Only a command of it can miss Godot.
            if config.command_names() and config.needs_godot() and config.resolve_godot() is None:
                errors.append("Godot was not found. Set GODOT_BIN, or GODOT_BIN in .runsettings.")
            if service.no_main:
                errors.append("This project has no main or master branch. Set mainBranch in tools/review.config.json.")
            if service.remote and service.fetch_error:
                errors.append("Could not reach the remote: " + service.fetch_error if service.git.ready() else service.fetch_error)
            if service.fetch_note:
                errors.append(service.fetch_note)
            if service.work and service.work.error:
                errors.append(service.work.error)
            setup = service.runner.last.get("setup")
            if setup and setup.state == "failed" and not service.git.ready():
                errors.append("Making the review copy failed: " + " ".join(list(setup.lines)[-3:]))
            running = service.runner.busy_with()
            job = running.snapshot(since=10 ** 9) if running else None
        state = "hidden" if p.hidden else "problem" if p.problem else "reading" if p.read is None else "ok"
        return {"key": p.key, "name": p.name, "folder": p.folder, "hidden": p.hidden, "state": state, "errors": errors,
                "lastRead": p.read_at, "commands": service.config.command_names() if service else [],
                "remote": bool(service and service.remote), "cloneReady": bool(p.cache and p.cache[0]["cloneReady"]), "job": job}

    def builds(self):
        """The first project's answer as it always was, with every listed project's rows, each marked with its key."""
        self._bring_up_to_date()
        first = self.first.service
        if self.first.cache:
            out = dict(self.first.cache[0])
        else:
            out = {"branches": [], "lastChecked": None, "fetchError": None, "job": None, "godotFound": True, "cloneReady": True,
                   "reviewHome": first.config.review_home, "cloneDir": first.config.clone_dir, "remoteUrl": ""}
        running = first.runner.busy_with()
        out.update(job=running.snapshot(since=10 ** 9) if running else None,
                   work=first.work.summary() if first.work else None, branches=[], rows=[], localErrors=[])
        for p in self.shown():
            if not p.cache:
                continue
            answer = p.cache[0]
            out["branches"] += [{**self._live(p, b), "key": p.key} for b in answer["branches"]]
            out["rows"] += [{**r, "review": self._live(p, r["review"]), "key": p.key} for r in answer["rows"]]
            out["localErrors"] += [{**e, "key": p.key} for e in answer["localErrors"]]
        # In progress: work with no commit yet first, then the newest commit, whichever project it is in.
        active = [r for r in out["rows"] if r["group"] == "in-progress"]
        active.sort(key=lambda r: ((r["local"] or r["remote"] or {}).get("lastCommit") or {"at": float("inf")})["at"], reverse=True)
        out["rows"] = [r for r in out["rows"] if r["group"] != "in-progress"] + active
        out["projects"] = [self._state(p) for p in self.all]
        out["unlisted"] = self.unlisted()
        return out

    def roadmap(self):
        self._bring_up_to_date()
        first = self.first.cache
        out = {"cloneReady": first[1]["cloneReady"] if first else True, "epics": [], "other": [],
               "error": first[1]["error"] if first else None, "projects": [self._state(p) for p in self.all]}
        for p, state in zip(self.all, out["projects"]):
            if p.hidden or not p.cache:
                continue
            plan = p.cache[1]
            out["epics"] += [{**e, "key": p.key} for e in plan["epics"]]
            out["other"] += [{**o, "key": p.key} for o in plan["other"]]
            # A roadmap is optional, so a project added without one has nothing wrong with it.
            missing = p.service and plan["error"] == p.service.features.no_roadmap()
            if plan["error"] and (p.first or not missing):
                state["errors"].append(plan["error"])
        return out

    # The Projects page

    def look(self, folder):
        """What adding the folder would do, as {folder, key, name, remote, commands}. Raises with why it can't be added."""
        if not isinstance(folder, str) or not folder.strip().strip('"'):
            raise ApiError(400, "Paste the folder's full path.")
        folder = folder.strip().strip('"')
        share = "A folder on a network share can't be added."
        if folder.replace("/", "\\").startswith("\\\\"):  # before it is touched: one that is away holds everything up
            raise ApiError(409, share)
        if not os.path.isabs(folder):
            raise ApiError(400, "Paste the folder's full path.")
        folder = os.path.realpath(folder)
        if folder.startswith("\\\\"):
            raise ApiError(409, share)
        if not os.path.isdir(folder):
            raise ApiError(409, f"There is no folder at {folder}.")
        top = repo_top(folder)
        if not top or (read_git(folder, ["rev-parse", "--is-inside-work-tree"], check=False, top=top) or "").strip() != "true":
            raise ApiError(409, "This folder has no Git repo. Run git init first.")
        homes = {p: self._review_home(p) for p in self.all}
        for p, used in homes.items():
            if used and within(folder, used):
                raise ApiError(409, f"That folder is inside the review copy of {p.name}.")
        same = next((p for p in self.all if norm(os.path.realpath(p.folder)) == norm(folder)), None)
        if same and not same.hidden:
            raise ApiError(409, f"That folder is already listed, as {same.name}.")
        try:
            config = load_config(folder)
            commands = [{"name": name, "run": self._command_text(config, name)} for name in config.command_names()]
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
            raise ApiError(409, f"tools/review.config.json can't be used: {e}")
        key = same.key if same else config.project_key
        if key and not same:
            other = next((p for p in self.all if p.key == key), None)
            if other and os.path.isdir(other.folder):
                raise ApiError(409, f'The projectKey "{key}" belongs to {other.name} in {other.folder}. '
                                    "Give this project a projectKey of its own in tools/review.config.json.")
        if not key:
            key = free_key(slug_of(folder), (self._try(Store.keys) or set()) | {p.key for p in self.all})
        home = config.review_home
        for p in self.all:
            if p is same or p.key == key:
                continue
            if homes[p] and norm(home) == norm(homes[p]):
                raise ApiError(409, f"Its reviewHome, {home}, is the one {p.name} uses. Name another in tools/review.config.json.")
            if within(home, p.folder):
                raise ApiError(409, f"Its reviewHome, {home}, is inside {p.name}. Name another in tools/review.config.json.")
        name = config.project_name if config.named else os.path.basename(folder)
        return {"folder": folder, "key": key, "name": name, "remote": bool(config.remote_url()) and not folder_prefix(folder),
                "commands": commands}

    @staticmethod
    def _review_home(p):
        """Where a project keeps its review copy and state, from its settings when it has not been read yet."""
        if p.service:
            return p.service.config.review_home
        try:
            return load_config(p.folder).review_home if os.path.isdir(p.folder) else None
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            return None

    @staticmethod
    def _command_text(config, name):
        template = config.data["tests"].get(name.split(".", 1)[1]) if name.startswith("tests.") else config.data.get(name)
        lines = template if isinstance(template[0], list) else [template]
        return "; then ".join(" ".join(map(str, line)) for line in lines)

    def add(self, folder):
        with self._lock:
            if not self.store:
                raise ApiError(503, self.store_error or "This dashboard has no database, so no project can be added.")
            found = self.look(folder)
            key, name, folder = found["key"], found["name"], found["folder"]
            old = next((p for p in self.all if p.key == key), None)
            try:
                self.store.add_project(key, name)
                self.store.set_folder(key, folder)
            except (sqlite3.Error, OSError) as e:
                raise ApiError(503, f"The database can't be written: {e}")
            p = Project(key, name, folder)
            self.all = [p if q is old else q for q in self.all] if old else [*self.all, p]
            self._write_list()
            self.first.press()  # its roadmap leaves out the dashboard's own, when that is the project added
            try:
                self.store.collect()  # reports that waited for this project
            except (sqlite3.Error, OSError):
                pass  # the next check takes them in
        self._wake.set()
        self._poll_wake.set()
        return {"added": True, "key": key}

    def hide(self, key, hidden):
        """Takes a project off every page, or puts it back. Nothing is deleted, in its folder or the database."""
        with self._lock:
            p = next((p for p in self.all if p.key == key), None)
            if p is None:
                raise ApiError(404, "no such project")
            if p.first and hidden:
                raise ApiError(409, f"{p.name} is the project this dashboard was started for, so it can't be removed.")
            if not self.store:
                raise ApiError(503, self.store_error or "This dashboard has no database.")
            try:
                self.store.set_hidden(key, hidden)
            except (sqlite3.Error, OSError, Refused) as e:
                raise ApiError(503, f"The database can't be written: {e}")
            p.hidden, p.read, p.cache = hidden, None, None
            self.first.press()
        self._wake.set()
        return {"key": key, "hidden": hidden}

    # Turns and checks in the background

    def start(self):
        """Reads the projects in turn, checks each one's remote, and reads the sessions."""
        self.first.service.sessions.start()
        self._threads = [threading.Thread(target=loop, daemon=True) for loop in (self._turns, self._checks)]
        for thread in self._threads:
            thread.start()

    def in_use(self, p):
        return time.monotonic() - p.used < self.in_use_seconds or bool(p.service and p.service.runner.busy_with())

    def _next(self):
        """The project whose turn it is, or None."""
        best, found = None, None
        now = time.monotonic()
        for p in self.shown():
            if p.read is None:
                return p
            every = self.busy_every if self.in_use(p) else self.quiet_every
            late = (now - p.read) / every
            asked = p.asked  # a report or a button: the newest goes first
            if p.due or p.stale or late >= 1:
                if late > 2:  # or frequent reports from one project would keep the others waiting for ever
                    rank = (-1, -late)
                elif asked is not None:
                    rank = (0, -asked)
                else:
                    rank = (1 if p.due or p.stale else 2, -late)
                if best is None or rank < best:
                    best, found = rank, p
        return found

    def _turns(self):
        while not self._stop.is_set():
            p = None if self.fresh else self._next()
            if p is None:
                self._wake.wait(min(0.5, self.busy_every / 4))
                self._wake.clear()
            else:
                self.compute(p)

    def _checks(self):
        """GitHub, the waiting reports and the daily backup, one project after another."""
        woken = False  # by Refresh, whose request has already seen to the first project
        while not self._stop.is_set():
            for p in self.shown():
                if self._stop.is_set():
                    return
                if woken and p.first:
                    continue
                try:
                    with p.lock:  # or a request could make a second service after a settings change
                        service = self._open(p)
                    service.refresh(check=p.first)
                except Exception as e:  # the next project must still be checked
                    if p.service:
                        p.service.fetch_error = p.service.fetch_error or str(e)
                p.due = True
            woken = self._poll_wake.wait(self.first.service.config.poll_seconds)
            self._poll_wake.clear()

    def refresh(self):
        """Reads the others again soon. The first is refreshed by the caller, which waits for it."""
        self._poll_wake.set()

    def stop(self):
        self._stop.set()
        self._wake.set()
        self._poll_wake.set()
        for thread in self._threads:
            thread.join(30)
        self._threads = []
        if self.store:
            self.store.close()
