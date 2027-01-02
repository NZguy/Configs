"""The dashboard's own record of each branch, kept as JSON in <reviewHome>/state/, outside the main clone. The token is never stored."""
import json
import os
import threading


class State:
    def __init__(self, directory, lazy=False):
        """lazy: writes nothing until there is something to keep, for a project that has only been added."""
        self.path = os.path.join(directory, "state.json")
        self._lock = threading.RLock()
        self.data = {"branches": {}}
        try:
            with open(self.path, encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict) and isinstance(loaded.get("branches"), dict):
                self.data = loaded
        except (OSError, ValueError):
            pass
        # A job can't survive a server restart, so one saved as running was interrupted.
        for entry in self.data["branches"].values():
            job = entry.get("lastJob")
            if job and job.get("state") == "running":
                job["state"] = "interrupted"
        if not lazy or os.path.exists(self.path):
            self.save()

    def branch(self, slug):
        with self._lock:
            return dict(self.data["branches"].get(slug, {}))

    def update(self, slug, **changes):
        with self._lock:
            entry = self.data["branches"].setdefault(slug, {})
            entry.update(changes)
            self.save()
            return dict(entry)

    def forget(self, slug):
        with self._lock:
            self.data["branches"].pop(slug, None)
            self.save()

    def slugs(self):
        with self._lock:
            return list(self.data["branches"].keys())

    def save(self):
        with self._lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
            os.replace(tmp, self.path)
