"""The work database: its rules, and the only connection to it. Only the dashboard's server opens it.

updates holds what happened, and features holds how things are now, worked out again after each update, so the two can't
disagree. The tables are in schema.sql. Nothing here knows about git or review branches.
"""
import json
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from review import status as st
from review.gitops import norm
from review.manifest import valid_slug

VERSION = 1
MAX_NOTE = 1000
MAX_PICTURES = 4
BACKUPS_KEPT = 14
PICTURE = re.compile(r"^[0-9a-f]{64}\.(png|jpg|webp)$")
KEY = re.compile(r"^[A-Za-z0-9-]{8,80}$")
COMMIT = re.compile(r"^[0-9a-f]{7,64}$")
FIELDS = {"key", "feature", "kind", "message", "created_at", "session", "host", "folder", "branch", "commit", "pictures",
          "stage", "gates", "next", "reason", "blocked", "title", "small_change"}
STAGE_FIELDS = ("stage", "gates", "next", "reason", "blocked")
FROM_FILE = "file:"  # how the key of an update that was read from a status file starts
STATE = ("stage", "gates_passed", "next_step", "reason", "blocked_reason", "changed_at")


class Refused(Exception):
    """The report is wrong. Nothing was stored."""


class NoProject(Refused):
    """This dashboard doesn't have the project. Another one may."""


class CantOpen(Exception):
    """The database can't be used. The file was not changed."""


def storable(data):
    """JSON can hold half a character, which can't be stored."""
    try:
        json.dumps(data, ensure_ascii=False).encode("utf-8")
        return True
    except ValueError:
        return False


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    def __init__(self, home):
        self.home = home
        self.pictures = os.path.join(home, "pictures")
        self.outbox = os.path.join(home, "outbox")
        self.refused = os.path.join(self.outbox, "refused")
        self.backups = os.path.join(home, "backups")
        self.path = os.path.join(home, "work.db")
        for folder in (self.pictures, self.refused, self.backups):
            os.makedirs(folder, exist_ok=True)
        self._lock = threading.RLock()
        self.db = self._open()

    def _open(self):
        db = None
        try:
            db = sqlite3.connect(self.path, timeout=1, check_same_thread=False, isolation_level=None)
            db.row_factory = sqlite3.Row
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > VERSION:
                raise CantOpen(f"{self.path} was made by a newer dashboard. Update this one.")
            if version == 0:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql"), encoding="utf-8") as f:
                    db.executescript("BEGIN;\n" + f.read() + "\nCOMMIT;")
            elif db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise CantOpen(f"{self.path} is damaged.")
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "added.sql"), encoding="utf-8") as f:
                db.executescript(f.read())
            db.execute("PRAGMA foreign_keys = ON")
            return db
        except (sqlite3.Error, OSError) as e:
            if db:
                db.close()
            raise CantOpen(f"{self.path} can't be opened: {e}.")
        except CantOpen:
            db.close()
            raise

    def close(self):
        with self._lock:
            self.db.close()

    @contextmanager
    def _saving(self):
        """Everything inside is saved together, or not at all."""
        with self._lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                yield
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    def _one(self, sql, *values):
        return self.db.execute(sql, values).fetchone()

    def _all(self, sql, *values):
        return self.db.execute(sql, values).fetchall()

    # Projects and the roadmap

    def add_project(self, key, title):
        with self._saving():
            self.db.execute("INSERT INTO projects (key, title) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET title = excluded.title",
                            (key, title))

    def _project(self, key):
        row = self._one("SELECT id FROM projects WHERE key = ?", key)
        if row is None:
            raise NoProject(f'no project "{str(key)[:80]}"')
        return row["id"]

    def keys(self):
        """The key of every project the database has heard of."""
        with self._lock:
            return {r["key"] for r in self._all("SELECT key FROM projects")}

    def listed(self):
        """The project folders, in the order they were added, as {key, name, folder, hidden}."""
        with self._lock:
            return [{"key": r["key"], "name": r["title"], "folder": r["path"], "hidden": bool(r["hidden"])} for r in self._all(
                "SELECT p.key, p.title, f.path, f.hidden FROM project_folders f JOIN projects p ON p.id = f.project_id "
                "ORDER BY f.added_at, f.project_id")]

    def set_folder(self, project, path, show=True):
        """Lists a project's folder. show: a hidden one is shown again."""
        with self._saving():
            self.db.execute("INSERT INTO project_folders (project_id, path, added_at) VALUES (?, ?, ?) "
                            "ON CONFLICT (project_id) DO UPDATE SET path = excluded.path, "
                            "hidden = CASE WHEN ? THEN 0 ELSE hidden END",
                            (self._project(project), path, utc_now(), int(show)))

    def set_hidden(self, project, hidden):
        with self._saving():
            self.db.execute("UPDATE project_folders SET hidden = ? WHERE project_id = ?", (int(hidden), self._project(project)))

    def set_roadmap(self, project, epics):
        """Makes the plan match the roadmap file. A feature that left the file stays, without an epic or a place."""
        with self._saving():
            pid = self._project(project)
            self.db.execute("UPDATE features SET epic_id = NULL, position = NULL WHERE project_id = ?", (pid,))
            for place, epic in enumerate(epics, 1):
                self.db.execute("INSERT INTO epics (project_id, key, title, page, position) VALUES (?, ?, ?, ?, ?) "
                                "ON CONFLICT (project_id, key) DO UPDATE SET title = excluded.title, page = excluded.page, "
                                "position = excluded.position", (pid, epic["id"], epic["title"], epic["page"], place))
                epic_id = self._one("SELECT id FROM epics WHERE project_id = ? AND key = ?", pid, epic["id"])["id"]
                for order, f in enumerate(epic["features"], 1):
                    self.db.execute("INSERT INTO features (project_id, epic_id, slug, title, summary, position, changed_at) "
                                    "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (project_id, slug) DO UPDATE SET "
                                    "epic_id = excluded.epic_id, title = excluded.title, summary = excluded.summary, "
                                    "position = excluded.position",
                                    (pid, epic_id, f["slug"], f["title"], f["summary"], order, utc_now()))
            keys = json.dumps([e["id"] for e in epics])
            self.db.execute("DELETE FROM epics WHERE project_id = ? AND key NOT IN (SELECT value FROM json_each(?))", (pid, keys))

    # Reports

    def report(self, project, data):
        """Stores one report. Returns {"update": its number, "stored": "new", "filled" or "already"}, or raises Refused."""
        self._check(data)
        try:
            return self._store(project, data)
        except NoProject:
            self._remember(project, data)
            raise

    def _remember(self, project, data):
        """The folder of a report no project here takes, so the page can offer to add it."""
        if not (isinstance(project, str) and valid_slug(project) and data.get("folder")):
            return
        with self._saving():
            self.db.execute("INSERT INTO unlisted_folders (path, project_key, reported_at) VALUES (?, ?, ?) "
                            "ON CONFLICT (path) DO UPDATE SET project_key = excluded.project_key, "
                            "reported_at = max(reported_at, excluded.reported_at)", (data["folder"], project, data["created_at"]))

    def unlisted(self, since):
        """(folder, key, newest report) for each unlisted folder heard from since, newest first."""
        with self._lock:
            return [tuple(r) for r in self._all("SELECT path, project_key, reported_at FROM unlisted_folders "
                                                "WHERE reported_at >= ? ORDER BY reported_at DESC, path", since)]

    def _store(self, project, data):
        stage = data["kind"] == "stage"
        with self._saving():
            pid = self._project(project)
            row = self._one("SELECT id FROM updates WHERE source_key = ?", data["key"])
            if row:
                return {"update": row["id"], "stored": "already"}
            feature = self._feature(pid, data["feature"], data.get("title"), data.get("small_change"), add=stage or bool(data.get("title")), rename=stage)
            at = data["created_at"]
            session = self._session(data.get("session") or {}, data.get("host"), at)
            values = {"source_key": data["key"], "session_id": session, "folder_id": self._folder(pid, data, at),
                      "gates_passed": data.get("gates"), "next_step": data.get("next"), "reason": data.get("reason"),
                      "message": data.get("message"), "branch": data.get("branch"), "commit_id": data.get("commit"),
                      "received_at": utc_now()}
            # The status file was read first: the report takes over that row, and adds what only it knows.
            read = stage and self._one("SELECT id, session_id FROM updates WHERE feature_id = ? AND stage = ? AND created_at = ? "
                                       "AND substr(source_key, 1, 5) = ?", feature, data["stage"], at, FROM_FILE)
            if read:
                sets = ", ".join(f"{k} = ?" for k in values)
                self.db.execute(f"UPDATE updates SET {sets}, blocked_reason = COALESCE(?, blocked_reason) WHERE id = ?",
                                (*values.values(), data.get("blocked"), read["id"]))
                self._forget_name(read["session_id"])
                update, stored = read["id"], "filled"
            else:
                update, stored = self._insert({**values, "project_id": pid, "feature_id": feature, "kind": data["kind"],
                                               "stage": data.get("stage"), "blocked_reason": data.get("blocked"), "created_at": at}), "new"
            for picture in data.get("pictures") or []:
                self.db.execute("INSERT INTO attachments (update_id, file, caption) VALUES (?, ?, ?)",
                                (update, picture["file"], picture.get("caption")))
            self._work_out(feature)
            return {"update": update, "stored": stored}

    def from_file(self, project, slug, title, kind, entries):
        """Stores the stage changes a status file tells of, as {stage, at, session, gates, next, reason, blocked}.

        One that is known already, from a report or from another copy of the file, is skipped.
        """
        with self._saving():
            pid = self._project(project)
            feature = self._feature(pid, slug, title, kind == st.SMALL_CHANGE or None)
            added = 0
            for e in entries:
                if self._one("SELECT 1 FROM updates WHERE feature_id = ? AND stage = ? AND created_at = ?", feature, e["stage"], e["at"]):
                    continue
                self._insert({"source_key": f"{FROM_FILE}{pid}:{slug}:{e['stage']}:{e['at']}", "project_id": pid, "feature_id": feature,
                              "session_id": self._session({"name": e.get("session")}, None, e["at"]), "kind": "stage", "stage": e["stage"],
                              "gates_passed": e.get("gates"), "next_step": e.get("next"), "reason": e.get("reason"),
                              "blocked_reason": e.get("blocked"), "created_at": e["at"], "received_at": utc_now()})
                added += 1
            if added:
                self._work_out(feature)
            return added

    def finish(self, project, slug, merged, times):
        """Adds the stage change to done, unless it is there or a new round of work has started.

        merged: the (stage, time) of each change in main's status file. times: gives when it was merged, oldest first.
        """
        with self._saving():
            pid = self._project(project)
            feature = self._feature(pid, slug, None, None)
            last = self._one("SELECT stage, created_at FROM updates WHERE feature_id = ? AND stage IS NOT NULL "
                             "ORDER BY created_at DESC, id DESC LIMIT 1", feature)
            if last and last["stage"] == "done":
                return False
            times = [utc(t) for t in times()]
            at = next((t for t in times if last is None or t >= last["created_at"]), None)
            if at is None:
                newer = self._all("SELECT stage, created_at FROM updates WHERE feature_id = ? AND stage IS NOT NULL AND created_at > ?",
                                  feature, times[-1] if times else "")
                if any(u["stage"] not in ("done", "ready-for-review") and (u["stage"], u["created_at"]) not in merged for u in newer):
                    return False  # a new round, which git may not show yet
                # A command after the merge that started nothing, or a computer whose clock was ahead.
                at = last["created_at"] if last else utc_now()
            self._insert({"source_key": f"done:{pid}:{slug}:{at}", "project_id": pid, "feature_id": feature, "kind": "stage",
                          "stage": "done", "gates_passed": st.GATES, "blocked_reason": "", "created_at": at, "received_at": utc_now()})
            self._work_out(feature)
            return True

    def _insert(self, values):
        marks = ", ".join("?" * len(values))
        return self.db.execute(f"INSERT INTO updates ({', '.join(values)}) VALUES ({marks})", tuple(values.values())).lastrowid

    def _feature(self, pid, slug, title, small_change, add=True, rename=True):
        row = self._one("SELECT id, epic_id, title, kind FROM features WHERE project_id = ? AND slug = ?", pid, slug)
        if row is None:
            if not add:
                raise Refused(f'no feature "{slug}"')
            return self.db.execute("INSERT INTO features (project_id, slug, title, kind, changed_at) VALUES (?, ?, ?, ?, ?)",
                                   (pid, slug, title or slug.replace("-", " ").capitalize(),
                                    st.SMALL_CHANGE if small_change else None, utc_now())).lastrowid
        if rename and title and row["epic_id"] is None and title != row["title"]:  # on the roadmap, the file decides
            self.db.execute("UPDATE features SET title = ? WHERE id = ?", (title, row["id"]))
        if small_change and not row["kind"]:
            self.db.execute("UPDATE features SET kind = ? WHERE id = ?", (st.SMALL_CHANGE, row["id"]))
        return row["id"]

    def _session(self, session, host, at):
        sid, name = session.get("id"), session.get("name")
        if not sid and not name:
            return None
        row = (self._one("SELECT id FROM sessions WHERE claude_session_id = ?", sid) if sid
               else self._one("SELECT id FROM sessions WHERE claude_session_id IS NULL AND name = ?", name))
        if row is None:
            return self.db.execute("INSERT INTO sessions (claude_session_id, name, host, first_seen, last_seen) VALUES (?, ?, ?, ?, ?)",
                                   (sid, name, host, at, at)).lastrowid
        # A late report doesn't bring back an older name.
        self.db.execute("UPDATE sessions SET name = CASE WHEN name IS NULL OR ? >= last_seen THEN COALESCE(?, name) ELSE name END, "
                        "host = COALESCE(?, host), first_seen = MIN(first_seen, ?), last_seen = MAX(last_seen, ?) WHERE id = ?",
                        (at, name, host, at, at, row["id"]))
        return row["id"]

    def _forget_name(self, session):
        """Removes a session that was only known by name, once no update points to it."""
        self.db.execute("DELETE FROM sessions WHERE id = ? AND claude_session_id IS NULL "
                        "AND NOT EXISTS (SELECT 1 FROM updates WHERE session_id = sessions.id)", (session,))

    def _folder(self, pid, data, at):
        if not data.get("folder") or not data.get("host"):
            return None
        path = norm(data["folder"])
        self.db.execute("INSERT INTO folders (project_id, host, path, branch, commit_id, reported_at) VALUES (?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT (host, path) DO UPDATE SET project_id = excluded.project_id, branch = excluded.branch, "
                        "commit_id = excluded.commit_id, reported_at = excluded.reported_at WHERE excluded.reported_at >= reported_at",
                        (pid, data["host"], path, data.get("branch"), data.get("commit"), at))
        return self._one("SELECT id FROM folders WHERE host = ? AND path = ?", data["host"], path)["id"]

    def _work_out(self, feature):
        """Where a feature stands: its latest stage change, by time and not by arrival, and the latest word on its block."""
        last = self._one("SELECT stage, gates_passed, next_step, reason, created_at FROM updates WHERE feature_id = ? "
                         "AND stage IS NOT NULL ORDER BY created_at DESC, id DESC LIMIT 1", feature)
        if last is None:
            return
        block = self._one("SELECT blocked_reason FROM updates WHERE feature_id = ? AND blocked_reason IS NOT NULL "
                          "ORDER BY created_at DESC, id DESC LIMIT 1", feature)
        self.db.execute("UPDATE features SET stage = ?, gates_passed = ?, next_step = ?, reason = ?, changed_at = ?, "
                        "blocked_reason = NULLIF(?, '') WHERE id = ?", (*last, block and block["blocked_reason"], feature))

    # What a report may hold

    def _check(self, data):
        def need(ok, message):
            if not ok:
                raise Refused(message)

        def text(value, name, limit):
            need(value is None or (isinstance(value, str) and value.strip() and len(value) <= limit),
                 f"{name} must be up to {limit} characters")

        need(isinstance(data, dict), "a report must be a JSON object")
        need(storable(data), "a report must be plain text")
        unknown = sorted(set(data) - FIELDS)
        need(not unknown, f"unknown field: {', '.join(unknown)[:200]}")
        need(isinstance(data.get("key"), str) and KEY.match(data["key"]), "key must be 8 to 80 letters, digits and hyphens")
        need(isinstance(data.get("feature"), str) and valid_slug(data["feature"]), "feature must be a feature's name")
        need(data.get("kind") in ("stage", "note"), "kind must be stage or note")
        need(st.is_time(data.get("created_at")), "created_at must be a UTC time, such as 2026-12-27T21:05:00Z")
        tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        need(data["created_at"] <= tomorrow, "created_at is in the future. Check this computer's clock")
        if data["kind"] == "stage":
            need(data.get("stage") in st.WRITTEN, "stage must be one of " + ", ".join(st.WRITTEN))
            gates = data.get("gates")
            need(gates is None or (type(gates) is int and 0 <= gates < st.GATES), "gates must be 0 to 5")
            text(data.get("next"), "next", st.MAX_TEXT)
            text(data.get("reason"), "reason", st.MAX_TEXT)
            if data.get("blocked") != "":
                text(data.get("blocked"), "blocked", st.MAX_TEXT)
        else:
            need(not any(k in data for k in STAGE_FIELDS), "a note can't change the stage")
            need(isinstance(data.get("message"), str) and data["message"].strip(), "a note needs a message")
        text(data.get("message"), "message", MAX_NOTE)
        text(data.get("title"), "title", st.MAX_TITLE)
        need(data.get("small_change") in (None, True, False), "small_change must be true or false")
        session = data.get("session")
        need(session is None or (isinstance(session, dict) and set(session) <= {"id", "name"}), "session must have an id and a name")
        text((session or {}).get("id"), "the session's id", 80)
        need((session or {}).get("name") is None or st.is_session(session["name"]),
             "the session's name must be letters, digits, spaces and . _ : -, up to 80")
        text(data.get("host"), "host", 100)
        text(data.get("folder"), "folder", 500)
        text(data.get("branch"), "branch", 250)
        need(data.get("commit") is None or (isinstance(data["commit"], str) and COMMIT.match(data["commit"])), "commit must be a commit's ID")
        pictures = data.get("pictures")
        need(pictures is None or (isinstance(pictures, list) and len(pictures) <= MAX_PICTURES), f"up to {MAX_PICTURES} pictures")
        for p in pictures or []:
            need(isinstance(p, dict) and set(p) <= {"file", "caption"} and self.picture(p.get("file")), "a picture is not in the pictures folder")
            text(p.get("caption"), "a caption", st.MAX_TEXT)

    def picture(self, name):
        """A stored picture's path, or None. Only a name the command would make is looked for."""
        if not isinstance(name, str) or not PICTURE.match(name):
            return None
        path = os.path.join(self.pictures, name)
        return path if os.path.isfile(path) else None

    # Reports that waited while the dashboard was off

    def collect(self):
        """Stores the waiting reports, oldest first. A wrong one moves to outbox/refused, so it can't hold up the rest."""
        with self._lock:
            for name in sorted(n for n in os.listdir(self.outbox) if n.endswith(".json")):
                path = os.path.join(self.outbox, name)
                try:
                    with open(path, encoding="utf-8") as f:
                        text = f.read()
                except FileNotFoundError:
                    continue
                except OSError:
                    return  # held by another program. The next time, so the order is kept
                waiting = None
                try:
                    waiting = json.loads(text)
                    if not isinstance(waiting, dict):
                        raise Refused("not a report")
                    self.report(waiting.get("project"), waiting.get("report"))
                except NoProject:
                    continue  # it waits for that project's dashboard
                except (Refused, ValueError, RecursionError) as e:
                    with open(os.path.join(self.refused, name), "w", encoding="utf-8") as f:
                        json.dump({"error": str(e), "waiting": waiting if waiting is not None else text}, f, indent=2, ensure_ascii=False)
                try:
                    os.remove(path)
                except OSError:
                    return  # stored already, and a second time changes nothing

    def refused_count(self):
        return sum(n.endswith(".json") for n in os.listdir(self.refused))

    # Reading

    def blocks(self, project):
        """{slug: why it is blocked, or None} for every feature in the database."""
        with self._lock:
            return {r["slug"]: r["blocked_reason"] for r in
                    self._all("SELECT slug, blocked_reason FROM features WHERE project_id = ?", self._project(project))}

    def stages(self, project):
        with self._lock:
            return {r["slug"]: r["stage"] for r in self._all("SELECT slug, stage FROM features WHERE project_id = ?", self._project(project))}

    def roadmap(self, project):
        with self._lock:
            pid = self._project(project)
            rows = self._all("SELECT * FROM features WHERE project_id = ? ORDER BY position, slug", pid)
            title = self._one("SELECT title FROM projects WHERE id = ?", pid)["title"]
            return {"project": {"key": project, "title": title},
                    "epics": [{"key": e["key"], "title": e["title"], "page": e["page"],
                               "features": [_feature(r) for r in rows if r["epic_id"] == e["id"]]}
                              for e in self._all("SELECT * FROM epics WHERE project_id = ? ORDER BY position", pid)],
                    "other": [_feature(r) for r in rows if r["epic_id"] is None]}

    def session_features(self, projects):
        """(session ID, project key, slug, title, next step) for each update a Claude session sent to one of these
        projects, newest first."""
        with self._lock:
            return [tuple(r) for r in self._all(
                "SELECT s.claude_session_id, p.key, f.slug, f.title, f.next_step FROM updates u "
                "JOIN sessions s ON u.session_id = s.id JOIN features f ON u.feature_id = f.id "
                "JOIN projects p ON p.id = u.project_id WHERE s.claude_session_id IS NOT NULL "
                "AND p.key IN (SELECT value FROM json_each(?)) ORDER BY u.created_at DESC, u.id DESC", json.dumps(list(projects)))]

    def folders(self, project, host):
        """The folders of this project that were reported from this computer, newest first. Written as gitops.norm does."""
        with self._lock:
            return [r["path"] for r in self._all("SELECT path FROM folders WHERE project_id = ? AND host = ? "
                                                 "ORDER BY reported_at DESC, path", self._project(project), host)]

    def feature(self, project, slug):
        """One feature with its updates, newest first, and the sessions and folders they came from. None if it isn't known."""
        with self._lock:
            row = self._one("SELECT * FROM features WHERE project_id = ? AND slug = ?", self._project(project), slug)
            if row is None:
                return None
            epic = self._one("SELECT key, title FROM epics WHERE id = ?", row["epic_id"])
            pictures = {}
            for a in self._all("SELECT a.* FROM attachments a JOIN updates u ON a.update_id = u.id WHERE u.feature_id = ? ORDER BY a.id", row["id"]):
                pictures.setdefault(a["update_id"], []).append({"file": a["file"], "caption": a["caption"]})
            updates = self._all("SELECT u.*, s.name AS session, s.claude_session_id, f.path AS folder FROM updates u "
                                "LEFT JOIN sessions s ON u.session_id = s.id LEFT JOIN folders f ON u.folder_id = f.id "
                                "WHERE u.feature_id = ? ORDER BY u.created_at DESC, u.id DESC", row["id"])
            mine = "(SELECT {} FROM updates WHERE feature_id = ?)"
            keys = ("id", "kind", "stage", "gates_passed", "next_step", "reason", "blocked_reason", "message", "session",
                    "claude_session_id", "folder", "branch", "commit_id", "created_at", "received_at")
            return {**_feature(row), "epic": dict(epic) if epic else None,
                    "updates": [{**{k: u[k] for k in keys}, "pictures": pictures.get(u["id"], [])} for u in updates],
                    "sessions": [dict(r) for r in self._all("SELECT claude_session_id, name, host, first_seen, last_seen FROM sessions "
                                                            f"WHERE id IN {mine.format('session_id')} ORDER BY last_seen DESC", row["id"])],
                    "folders": [dict(r) for r in self._all("SELECT host, path, branch, commit_id, reported_at FROM folders "
                                                           f"WHERE id IN {mine.format('folder_id')} ORDER BY reported_at DESC", row["id"])]}

    # Backups

    def back_up(self, today=None):
        """One copy a day. The newest are kept."""
        name = f"work-{today or datetime.now().strftime('%Y-%m-%d')}.db"
        path = os.path.join(self.backups, name)
        with self._lock:
            if os.path.exists(path):
                return
            partial = path + ".partial"
            copy = sqlite3.connect(partial)
            try:
                self.db.backup(copy)
            finally:
                copy.close()
            os.replace(partial, path)
            kept = sorted(n for n in os.listdir(self.backups) if re.match(r"^work-\d{4}-\d\d-\d\d\.db$", n))
            for old in kept[:-BACKUPS_KEPT]:
                os.remove(os.path.join(self.backups, old))


def _feature(row):
    return {k: row[k] for k in ("slug", "title", "summary", "kind", *STATE)}
