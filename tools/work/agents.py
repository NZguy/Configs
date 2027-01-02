"""Reads Claude's own list of the sessions on this PC, with `claude agents --json`.

The only file that knows Claude's fields. Nothing else of Claude's is read.
"""
import glob
import json
import os
import re
import subprocess
import threading

from review import jobs


class ReadFailed(Exception):
    """The list could not be read. The message says why."""


def find_claude():
    """The desktop app's copy of claude.exe, or None. Looked for on every read, because each update moves it."""
    found = []
    for base, app in (("LOCALAPPDATA", ("Claude-Data", "claude_*")), ("APPDATA", ("Claude",))):
        root = os.environ.get(base)
        if root:
            found += glob.glob(os.path.join(glob.escape(root), *app, "claude-code", "*", "*", "claude.exe"))

    def rank(path):
        folder = os.path.dirname(path)
        version = os.path.basename(os.path.dirname(folder))
        return os.path.exists(os.path.join(folder, ".verified")), [int(n) for n in re.findall(r"\d+", version)]

    return max(found, key=rank, default=None)


def session(entry):
    """One entry of the list as {id, name, state, waitingFor, note, cwd}, or None if it has nothing to tell it by."""
    if not isinstance(entry, dict):
        return None
    sid = entry.get("sessionId") or entry.get("id") or (f"pid:{entry['pid']}" if entry.get("pid") else None)
    if not sid:
        return None
    status, state, waiting = entry.get("status"), entry.get("state"), entry.get("waitingFor")
    note = None
    if status == "waiting" or state == "blocked" or waiting:
        found = "needs"
    elif status == "busy" or state == "working":
        found = "working"
    elif status == "idle" or state == "done":
        found = "idle"
    else:
        found, note = "other", f"New state: {status or state or 'none'}"
    return {"id": str(sid), "name": str(entry.get("name") or "Unnamed session"), "state": found,
            "waitingFor": str(waiting) if waiting else None, "note": note,
            "cwd": entry.get("cwd") if isinstance(entry.get("cwd"), str) else None}


class ClaudeSource:
    timeout_seconds = 10

    def __init__(self, command=None):
        self.command = command  # None finds the program. [] turns reading off
        self._proc = None
        self._closed = False
        self._lock = threading.Lock()  # never held while the program runs

    def read(self):
        command = self.command
        if command == []:
            raise ReadFailed("Reading sessions is turned off")
        if command is None:
            found = find_claude()
            if not found:
                raise ReadFailed("claude.exe was not found")
            command = [found]
        with self._lock:
            if self._closed:
                raise ReadFailed("The dashboard is stopping")
            try:
                self._proc = proc = subprocess.Popen(
                    [*command, "agents", "--json"], cwd=os.path.expanduser("~"),
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    encoding="utf-8", errors="replace",
                    creationflags=subprocess.CREATE_NO_WINDOW if jobs.IS_WINDOWS else 0,
                    start_new_session=not jobs.IS_WINDOWS)  # so kill_tree works there
            except OSError as e:
                raise ReadFailed(f"claude.exe can't be started: {e.strerror}")
        try:
            out, _ = proc.communicate(timeout=self.timeout_seconds)
        except subprocess.TimeoutExpired:
            jobs.kill_tree(proc)
            try:
                proc.communicate(timeout=1)
            except subprocess.TimeoutExpired:
                # A child of the program still holds its output. The pipes are left to the threads reading them:
                # on Windows, closing one here would block until that child ends.
                pass
            raise ReadFailed(f"claude.exe took more than {self.timeout_seconds:g} seconds")
        finally:
            self._proc = None
        if proc.returncode != 0:
            raise ReadFailed(f"claude.exe failed with exit code {proc.returncode}")
        try:
            entries = json.loads(out)
        except (ValueError, RecursionError):
            entries = None
        if not isinstance(entries, list):
            raise ReadFailed("claude.exe did not print a list of sessions")
        return [s for s in map(session, entries) if s]

    def close(self):
        """Ends a read that is running, and allows no more."""
        with self._lock:
            self._closed = True
            proc = self._proc
        if proc:
            jobs.kill_tree(proc)
