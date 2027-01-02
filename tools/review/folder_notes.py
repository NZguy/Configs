"""Notes and "Looks good" for work that has no pulled copy: they go to the feature's own folder on this PC.

A note is added to the end of docs/features/<name>/playtest-notes.md. No git command changes anything, no folder is
made, and the file must really be inside the feature's folder. "Looks good" is kept by the dashboard with the version
it was said for, and ends when the work changes. Neither ever merges anything.
"""
import os
from datetime import datetime

from . import ready
from . import status as st
from .errors import ApiError
from .gitops import GitError
from .local import FEATURES, GENERATED

MAX_NOTE = 5000
SHOWN = 20000  # characters of the notes a detail view gets, from the end
NOTES_FILE = "playtest-notes.md"


class FolderNotes:
    """Part of ReviewService."""

    def _notes_place(self, slug, press=False, seen=None):
        """(folder, why not): where this feature's notes go, the folder that Play uses.

        press: looks at how things are now, before anything is written.
        seen: (the feature, the published commit or None) a view has just looked up, so it isn't asked for twice.
        """
        branch = self.config.local_prefix + slug
        if press:
            self.local.forget()
        feature, published = seen or (self.features.on_this_pc()[0].get(slug), self._published(slug))
        folder = None
        if feature and feature["project"]:
            return None, f"This is {feature['project']}'s work, which has its own rows."
        if published:
            here = self._here(slug, published)
            folder = here and here["folder"]
        elif feature:
            place = next((p for p in feature["places"] if p["open"] and p["branch"] == branch), None)
            if place and not self._finished(slug, place):
                folder = place["folder"]
            elif place:
                return None, "This work is already on main."
        if folder is None:
            if slug in self.features.on_main() and not published:
                return None, "This work is already on main."
            return None, ready.not_open(branch)
        return folder, None

    def _finished(self, slug, place):
        main = self.git.main_sha()
        return bool(main and slug in self.features.on_main() and not place["uncommitted"]
                    and place["sha"] in self.git.reachable(main))

    def _notes_path(self, folder, slug):
        """The notes file in the folder, checked to be really there: no link leads anywhere else."""
        expected = os.path.join(os.path.realpath(folder), *FEATURES.split("/"), slug)
        where = f"{FEATURES}/{slug}"
        if not os.path.isdir(expected):
            raise ApiError(409, f"There is no {where} folder in {folder}, and the dashboard makes none.")
        path = os.path.join(expected, NOTES_FILE)
        linked = os.path.normcase(os.path.realpath(expected)) != os.path.normcase(expected)
        if not linked and os.path.lexists(path):
            linked = (not os.path.isfile(path) or os.path.islink(path) or os.stat(path).st_nlink > 1
                      or os.path.normcase(os.path.realpath(path)) != os.path.normcase(path))
        if linked:
            raise ApiError(409, f"{where}/{NOTES_FILE} in {folder} leads somewhere else through a link, so nothing was written.")
        return path

    def _folder_notes(self, slug, text):
        text = (text or "").strip()
        if not text or len(text) > MAX_NOTE:
            raise ApiError(400, f"write a note of up to {MAX_NOTE} characters")
        folder, why = self._notes_place(slug, press=True)
        if not folder:
            raise ApiError(409, why)
        try:
            if self.local.snapshot(folder)["branch"] != self.config.local_prefix + slug:
                raise ApiError(409, ready.not_open(self.config.local_prefix + slug))
            path = self._notes_path(folder, slug)
            section = f"\n## {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n{text}\n"
            new_file = not os.path.isfile(path)
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write((f"# Playtest notes: {slug}\n" if new_file else "") + section)
        except (GitError, OSError) as e:
            raise ApiError(409, f"The note could not be written: {e}")
        kept = self.state.branch(slug).get("folderNotes") or f"# Playtest notes: {slug}\n"
        self.state.update(slug, folderNotes=(kept + section)[-SHOWN:], lastNote=section.strip())
        return {"sent": True, "folder": folder}

    def _shown_notes(self, slug, folder):
        """The notes as the page shows them: the folder's file, or the kept copy if the file no longer has the last note."""
        entry = self.state.branch(slug)
        text = None
        if folder:
            try:
                with open(self._notes_path(folder, slug), encoding="utf-8", errors="replace") as f:
                    text = f.read()[-SHOWN:]
            except (ApiError, OSError):
                pass
        if entry.get("lastNote") and (text is None or entry["lastNote"] not in text.replace("\r\n", "\n")):
            return entry["folderNotes"]
        return text

    # The version "Looks good" and a test result are for

    def _version(self, slug, snapshot, folder):
        progress = f"{FEATURES}/{slug}/progress.json"
        return {"folder": folder, "branch": snapshot["branch"], "head": snapshot["head"], "published": self._published(slug),
                "files": {n: list(s) if isinstance(s, tuple) else s for n, s in snapshot["files"].items() if n != progress}}

    def _still(self, slug, version):
        """Whether the work is as it was. A note and the status file may have changed since."""
        if not version:
            return False
        try:
            folder = version["folder"]
            if not os.path.isdir(folder):
                return False
            now = self._version(slug, self.local.snapshot(folder), folder)
            if (now["branch"], now["published"]) != (version["branch"], version["published"]):
                return False
            ours = {f"{FEATURES}/{slug}/progress.json", f"{FEATURES}/{slug}/{NOTES_FILE}"}
            if self.local.committed_between(folder, version["head"], now["head"]) - ours:
                return False
        except (GitError, OSError):
            return False
        old, new, absent = version["files"], now["files"], object()
        # Godot's import writes these beside new scripts and assets, so one that appears is not somebody's edit.
        return not any(old.get(n, absent) != new.get(n, absent) and not (n not in old and n.endswith(GENERATED))
                       for n in old.keys() | new.keys())

    def _folder_mark(self, slug, playtested, approved):
        folder, why = self._notes_place(slug, press=True)
        if not folder:
            raise ApiError(409, why)
        if approved:
            row = next((r for r in self.builds()["rows"] if r["id"] == slug), None)
            if not row or row["group"] != "ready" or not row["shown"] or row["shown"]["stage"] != "ready-for-review":
                raise ApiError(409, '"Looks good" is for work that is ready for review.')
        try:
            version = self._version(slug, self.local.snapshot(folder), folder)
        except (GitError, OSError) as e:
            raise ApiError(409, f"the folder can't be read: {e}")
        if version["branch"] != self.config.local_prefix + slug:
            raise ApiError(409, ready.not_open(self.config.local_prefix + slug))
        playtested = bool(playtested) or bool(approved)
        self.state.update(slug, folderMark={"playtested": playtested, "approved": bool(approved), "version": version})
        return {"playtested": playtested, "approved": bool(approved), "folder": folder}

    def _folder_marks(self, slug):
        """(approved, playtested) as said for the work as it is now."""
        mark = self.state.branch(slug).get("folderMark") or {}
        if not (mark.get("playtested") or mark.get("approved")) or not self._still(slug, mark.get("version")):
            return False, False
        return bool(mark.get("approved")), bool(mark.get("playtested"))

    def _folder_view(self, slug, seen=None):
        """What a detail view says about the folder, for a feature with no pulled copy."""
        folder = self._notes_place(slug, seen=seen)[0]
        approved, playtested = self._folder_marks(slug)
        return {"notes": self._shown_notes(slug, folder), "notesFolder": folder, "approved": approved, "playtested": playtested}

    def _folder_results(self, slug):
        """The folder's test results, each saying whether the work is still what was tested."""
        out = {}
        for suite, result in (self.state.branch(slug).get("hereResults") or {}).items():
            result = dict(result)
            version = result.pop("version", None)
            if version:
                result["current"] = not result.get("changed") and self._still(slug, version)
            out[suite] = result
        return out

    def _newer_work(self, row):
        """Whether the row's folder holds work past the published commit. A note and the status file don't count."""
        local, slug = row["local"], row["slug"]
        if not local:
            return False
        folder = local["folder"]
        ours = {f"{FEATURES}/{slug}/progress.json", f"{FEATURES}/{slug}/{NOTES_FILE}"}
        try:
            if local["newer"] and self.local.committed_between(folder, row["review"]["sha"], local["branch"]) - ours:
                return True
            if not (local["open"] and local["uncommitted"]):
                return False
            files = set(self.local.snapshot(folder)["files"]) - ours
            # Godot's import writes these beside new scripts and assets, so a new one is not somebody's edit.
            made = [f for f in files if f.endswith(GENERATED)]
            if made:
                tracked = self.local.git.run(folder, ["ls-files", "-z", "--", *made]).split("\0")
                files -= set(made) - set(tracked)
            return bool(files)
        except (GitError, OSError):
            return True  # the folder can't be read, so nobody can say it is what was approved

    def _looks_good(self, row):
        """Whether the user has said so for the work the row shows."""
        if row["group"] != "ready" or row["id"] != row["slug"]:
            return False
        entry = self.state.branch(row["slug"])
        review = row["review"]
        if (entry.get("approved") and review and review["sha"] and entry.get("pulledSha") == review["sha"]
                and not self._newer_work(row)):
            return True
        return bool((entry.get("folderMark") or {}).get("approved")) and self._folder_marks(row["slug"])[0]
