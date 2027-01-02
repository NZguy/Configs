"""Reads what exists outside the database into it: the roadmap, the status files, and what git says is done.

This is how cloud agents' work and earlier work gets in. Reading the same thing again adds nothing.
"""
import functools
import json
import os
import sqlite3

from review import status as st
from review.features import join_roadmaps
from review.manifest import valid_slug

from .store import CantOpen, Refused, Store, storable


class Work:
    """The dashboard's side of the database. When it can't be used, error says why and everything else goes on."""

    def __init__(self, home, key, title, store=None):
        """store: one that other projects use too. It is then closed by whoever opened it."""
        self.key, self.store, self.error = key, None, None
        self._read = set()  # the status files read already, only to save work
        self._epics = None
        self._own = store is None
        try:
            store = store or Store(home)
            store.add_project(key, title)
            self.store = store
        except (CantOpen, sqlite3.Error, OSError) as e:
            self.error = str(e)

    def close(self):
        if self.store and self._own:
            self.store.close()

    def _try(self, action, *args):
        """Runs one step on the store: (whether it worked, its result). A failure shows on the page until a step works again."""
        if not self.store:
            return False, None
        try:
            result = action(self.store, *args)
        except (sqlite3.Error, OSError, Refused) as e:
            self.error = f"The database can't be used: {e}"
            return False, None
        self.error = None
        return True, result

    def check(self):
        """At the start and at each check: what waited, and the day's backup."""
        self._try(lambda store: (store.collect(), store.back_up()))

    def roadmap(self, epics):
        if epics and epics != self._epics and storable(epics) and self._try(Store.set_roadmap, self.key, epics)[0]:
            self._epics = epics

    def files(self, copies):
        """copies: (slug, progress) for every copy of every status file."""
        for slug, progress in copies:
            if not progress:
                continue
            seen = (slug, json.dumps(progress, sort_keys=True))
            if seen in self._read:
                continue
            if storable(progress) and not self._try(Store.from_file, self.key, slug, progress["title"], progress["kind"], entries(progress))[0]:
                return  # the rest would wait and fail too
            self._read.add(seen)

    def done(self, features, merged_at):
        """features: {slug: main's status file, or None} for what git shows as done. merged_at: gives the times of its merges."""
        worked, stages = self._try(Store.stages, self.key)
        for slug, progress in features.items():
            if not worked:
                return
            if stages.get(slug) != "done":
                merged = {(e["stage"], e["at"]) for e in entries(progress)} if progress else set()
                worked = self._try(Store.finish, self.key, slug, merged, functools.partial(merged_at, slug))[0]

    def blocks(self):
        """{slug: why, or None}. Empty when the database can't be read, so the status files decide."""
        return self._try(Store.blocks, self.key)[1] or {}

    def folders(self, host):
        """The folders agents on this computer reported from. Empty when the database can't be read."""
        return self._try(Store.folders, self.key, host)[1] or []

    def folder(self, root, more=()):
        """A project without git: its roadmap and status files as they are in its folder."""
        text = read(os.path.join(root, "docs", "roadmap.json"))
        if text is not None:
            epics, _, complete = join_roadmaps(*st.parse_roadmap(text), more)
            if complete:
                self.roadmap(epics)
        base = os.path.join(root, "docs", "features")
        for slug in sorted(os.listdir(base)) if os.path.isdir(base) else ():
            text = read(os.path.join(base, slug, "progress.json")) if valid_slug(slug) else None
            if text is not None:
                self.files([(slug, st.parse_progress(text, slug)[0])])

    def summary(self):
        """For the Builds page."""
        refused = self._try(Store.refused_count)[1] or 0
        return {"project": self.key if self.store else None, "error": self.error, "refused": refused,
                "refusedFolder": self.store.refused if self.store else None}


def entries(progress):
    """The stage changes a status file tells of. The current gates, next step and reason go with the current stage."""
    now = {"gates": progress["gatesPassed"], "next": progress["next"], "reason": progress["reason"]}
    found, current = [], False
    for e in progress["history"]:
        entry = {"stage": e["stage"], "at": e["at"], "session": e["session"], "blocked": e.get("blocked") or ""}
        if (e["stage"], e["at"]) == (progress["stage"], progress["updated"]):
            entry.update(now)
            current = True
        found.append(entry)
    if progress["updated"] and not current:
        # Without a block it says nothing about one: on this PC, a block is only in the database.
        found.append({"stage": progress["stage"], "at": progress["updated"], "session": progress["session"], "blocked": progress["blocked"], **now})
    return found


def read(path):
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError:
        return None
