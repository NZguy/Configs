"""Which sessions need Duncan: reads Claude's list every 10 seconds and keeps what the list doesn't say.

That is when each session changed state, and which finished ones he hasn't seen. Both go in sessions.json in the work
folder. The file's time is the last good read, so a restart knows how long nothing was watched.
Without a work folder, everything stays in memory.
"""
import json
import os
import sqlite3
import threading
import time

from . import client
from .agents import ReadFailed

KEPT_SECONDS = 7 * 86400  # how long a session that left the list is remembered
BUSY = ("needs", "working")


class Sessions:
    read_seconds = 10
    stale_seconds = 30

    def __init__(self, source, home, work, now=time.time):
        self.source, self.work, self.now = source, work, now
        self.path = os.path.join(home, "sessions.json") if home else None
        self.projects = None  # gives the listed projects, as projects.json writes them, when there are several
        self._places = {}     # a working folder -> its project's key, for the list it was worked out from
        self._listed = None
        self._records, self._last_good = self._load()
        self._live = {}      # id -> its entry in the last good read
        self._folders = {}   # id -> its working folder. Only kept in memory, so sessions.json keeps its fields
        self._good = None    # when this server last read the list
        self._error = None   # why the newest read failed
        self._unsaved = False
        self._lock = threading.Lock()     # over the fields above, never held during a read
        self._reading = threading.Lock()  # so two reads never overlap
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self.source.close()
        if self._thread:
            self._thread.join(5)

    def _loop(self):
        while not self._stop.is_set():
            try:
                self.read_once()
            except Exception as e:  # the next read must still happen
                self._error = str(e)
            self._stop.wait(self.read_seconds)

    def read_once(self):
        with self._reading:
            try:
                found = self.source.read()
            except ReadFailed as e:
                with self._lock:
                    self._error = str(e)
                return
            if not self._stop.is_set():
                with self._lock:
                    self._apply(found)

    def _apply(self, found):
        now = self.now()
        gap = self._last_good is None or now - self._last_good > self.stale_seconds
        live = {s["id"]: s for s in found}
        changed = self._unsaved
        for sid, s in live.items():
            record = self._records.get(sid)
            if record is None:
                if s["state"] != "other":
                    self._records[sid] = {"name": s["name"], "state": s["state"], "since": int(now),
                                          "atLeast": True, "unseen": False, "goneAt": None}
                    changed = True
                continue
            before = dict(record)
            unsure = gap or record["goneAt"] is not None
            record["name"], record["goneAt"] = s["name"], None
            state = s["state"]
            if state == "other":
                pass
            elif state == record["state"]:
                record["atLeast"] = record["atLeast"] or unsure
            else:
                if state in BUSY:
                    record["unseen"] = False
                elif record["state"] in BUSY:
                    record["unseen"] = True
                record.update(state=state, since=int(now), atLeast=unsure)
            changed = changed or record != before
        for sid, record in list(self._records.items()):
            if sid in live:
                continue
            if record["goneAt"] is None:
                record["goneAt"] = int(now)
                changed = True
            elif now - record["goneAt"] > KEPT_SECONDS:
                del self._records[sid]
                changed = True
        self._folders.update({sid: s["cwd"] for sid, s in live.items() if s.get("cwd")})
        self._live, self._good, self._last_good, self._error = live, now, now, None
        self._save(changed)

    def answer(self):
        with self._lock:
            age = None if self._good is None else max(0, self.now() - self._good)
            ok = self._error is None and age is not None and age <= self.stale_seconds
            error = None if ok else self._error or ("Not read yet" if age is None else "Not read for over 30 seconds")
            rows = self._rows() if ok else []
        projects = (self.projects() if self.projects else None) if rows else None
        features = self._features(projects) if rows else {}
        for row in rows:
            key, row["feature"] = features.get(row["id"], (None, None))
            row["project"] = key or self._project_of(self._folders.get(row["id"]), projects)
        return {"ok": ok, "age": None if age is None else round(age, 1), "error": error, "sessions": rows}

    def _rows(self):
        rows = []
        for sid, s in self._live.items():
            record = self._records.get(sid)
            other = s["state"] == "other"
            if other:
                group = "idle"
            elif record["state"] == "idle":
                group = "finished" if record["unseen"] else "idle"
            else:
                group = "needs-you" if record["state"] == "needs" else "working"
            rows.append({"id": sid, "name": s["name"], "group": group, "running": True,
                         "since": None if other else record["since"], "atLeast": not other and record["atLeast"],
                         "waitingFor": s["waitingFor"], "note": s["note"]})
        for sid, record in self._records.items():
            if sid not in self._live and self._finished(record):
                rows.append({"id": sid, "name": record["name"], "group": "finished", "running": False,
                             "since": record["since"], "atLeast": record["atLeast"], "waitingFor": None, "note": None})
        order = {"needs-you": lambda r: (0, r["since"]), "finished": lambda r: (1, -r["since"]),
                 "working": lambda r: (2, r["name"].lower()), "idle": lambda r: (3, r["name"].lower())}
        return sorted(rows, key=lambda r: order[r["group"]](r))

    @staticmethod
    def _finished(record):
        return record["state"] == "idle" and record["unseen"]

    def _features(self, projects):
        """{session ID: (project key, the feature it reported on last)}, across the listed projects."""
        store = self.work and self.work.store
        found = {}
        if store:
            keys = [self.work.key] if projects is None else [p["key"] for p in projects]
            try:
                for sid, key, slug, title, next_step in store.session_features(keys):
                    found.setdefault(sid, (key, {"slug": slug, "title": title, "next": next_step or None}))
            except sqlite3.Error:
                pass  # every session then says it has no feature
        return found

    def _project_of(self, folder, projects):
        """The listed project a working folder belongs to, or None. Asked of git once for each folder."""
        if not folder or not projects:
            return None
        if folder.replace("/", "\\").startswith("\\\\"):  # a share that is away holds everything up, so it is not touched
            return None
        if projects != self._listed:
            self._places, self._listed = {}, projects
        if folder not in self._places:
            entry = client.listed(folder, projects)
            self._places[folder] = entry and entry["key"]
        return self._places[folder]

    def seen(self, sid, since):
        """Marks a finished session as seen. False if it has changed since the page was drawn."""
        with self._lock:
            record = self._records.get(sid)
            live = self._live.get(sid)
            if not record or not self._finished(record) or record["since"] != since or (live and live["state"] == "other"):
                return False
            record["unseen"] = False
            self._save(True)
            return True

    def _load(self):
        """(records, when the list was last read). A missing or damaged file starts empty."""
        if not self.path:
            return {}, None
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            read = os.path.getmtime(self.path)
            fields = {"name": str, "state": str, "since": int, "atLeast": bool, "unseen": bool, "goneAt": (int, type(None))}
            if not all(isinstance(r, dict) and set(r) == set(fields) and all(isinstance(r[k], t) for k, t in fields.items())
                       and r["state"] in (*BUSY, "idle") for r in data.values()):
                return {}, None
        except (OSError, ValueError, AttributeError, RecursionError):
            return {}, None
        return data, read

    def _save(self, changed):
        """Writes the records when they changed, and otherwise only the time of this read."""
        if not self.path or self._last_good is None:
            return
        try:
            if changed or not os.path.exists(self.path):
                self._unsaved = True
                client.write_file(self.path, json.dumps(self._records, indent=2).encode("utf-8"))
                self._unsaved = False
            os.utime(self.path, (self._last_good, self._last_good))
        except OSError:
            pass  # tried again at the next read
