"""Finds features being worked on in the user's own folders, before they are published. Reads only.

Nothing here writes to those folders. LocalGit refuses every git command that is not a plain read, and runs them without
the optional locks that could get in the way of a session working there.
"""
import json
import os
import re
import subprocess
import threading
import time
from urllib.parse import urlsplit

from . import manifest as mf
from . import status as st
from .config import read_text, remote_address
from .gitops import GitError, folder_prefix, norm, read_git, repo_top

FEATURES = "docs/features"
# The user's own playtest notes. Never counted as work: not as an uncommitted file, nor as a change to the folder.
NOTES = re.compile(r"^docs/features/[^/]+/playtest-notes\.md$")
CACHE_SECONDS = 3
COMMITS_SHOWN = 10
FILES_SHOWN = 50
COMMITS_READ = 300  # for the files a branch changed. Fits in one command line
GENERATED = (".uid", ".import")
NAME_LENGTH = 60  # of another project's name on the page
NO_COMMIT = "0" * 40  # the HEAD of a repo or worktree with no commit yet


def _real(path):
    """One way to write a folder, to tell whether two are the same."""
    return norm(os.path.realpath(path))


def repo_name(address):
    """The repository's name from a remote's address, or None. Nothing else of the address, which may hold a token."""
    if "://" in address:
        try:
            path = urlsplit(address).path
        except ValueError:
            return None
    elif re.match(r"[^/\\]{2,}:", address):  # host:path, but not a drive letter
        head, path = address.split(":", 1)
        if "@" in path:
            return None  # such as user:token@host
    else:
        path = address
    name = re.split(r"[/\\]", path.rstrip("/\\"))[-1]
    name = name.removesuffix(".git")
    return name if name and "@" not in name else None


def repo_key(address):
    """(host, path) of the repository an address names, or None. The same for its https and ssh forms, whatever the
    case, with or without .git. Credentials and ports are left out. Only for comparing: never shown or logged."""
    if not address:
        return None
    host, path = "", address
    if "://" in address:
        try:
            parts = urlsplit(address)
            host, path = parts.hostname or "", parts.path
        except ValueError:
            return None
        if not host and parts.scheme != "file":
            return None
    elif re.match(r"[^/\\]{2,}:", address):  # host:path, but not a drive letter
        host, path = address.split(":", 1)
        host = host.rsplit("@", 1)[-1]
    path = re.sub(r"[/\\]+", "/", path)  # git's config file doubles the backslashes of a Windows path
    path = path.strip("/").lower().removesuffix(".git").rstrip("/")
    return (host.lower(), path) if path else None


def _stamp(folder, name):
    try:
        found = os.lstat(os.path.join(folder, *name.split("/")))
    except OSError:
        return None  # deleted
    return found.st_size, found.st_mtime_ns


class LocalGit:
    def __init__(self, root=None):
        """root: a project's folder that is inside its repo, so git may look above it for the repo."""
        self.root = root

    def run(self, folder, args, check=True, binary=False):
        inside = self.root and (norm(folder) + os.sep).startswith(norm(self.root) + os.sep)
        top = repo_top(folder) if inside else self._same_subfolder(folder)
        return read_git(folder, args, check, binary, top=top)

    def _same_subfolder(self, folder):
        """The worktree's folder, when folder is the place in it that the project's folder is in its repo. Else None."""
        home = self.root and repo_top(self.root)
        top = home and repo_top(folder)
        if not top or norm(home) == norm(self.root) or norm(os.path.relpath(folder, top)) != norm(os.path.relpath(self.root, home)):
            return None
        return top

    def lines(self, folder, args):
        """Split only at line feeds: a commit subject may hold other characters that splitlines() would split at."""
        return [line for line in self.run(folder, args).split("\n") if line]


def said(folder, message):
    """A problem that is not about reading a folder, in the form the errors have. The page shows the message as it is."""
    return {"folder": folder, "error": message, "message": message}


class LocalFeatures:
    def __init__(self, config):
        self.config = config
        self.git = LocalGit(config.root)
        self._prefix = None  # the project's place inside its repo, which is "" for almost every project
        self.cache_seconds = CACHE_SECONDS
        self.more_folders = None  # gives the folders agents reported from. Set when there is a work database
        self.elsewhere = frozenset  # gives the other listed projects' folders, whose work is on their own rows
        self._lock = threading.Lock()
        self._scanned = None  # (time, key, features, errors)
        self._history = {}  # commit -> tuple of every commit it contains, which never changes
        self._folders = {}  # commit -> feature folders committed in it
        self._touched = {}  # (subfolder, commits) -> whether they changed anything under it
        self._changes = {}  # commits -> the files they changed
        self._shown = {}  # (commit, slug) -> the status file there, for a branch that isn't open
        self._progress = {}  # file -> [last good text, whether it already stood in for an unreadable one]

    @property
    def prefix(self):
        if self._prefix is None:
            self._prefix = folder_prefix(self.config.root) if os.path.isdir(self.config.root) else ""
        return self._prefix

    def _within(self, trees):
        """The project's folder in each worktree of its repo."""
        if not self.prefix:
            return trees
        found = [{**t, "path": os.path.normpath(os.path.join(t["path"], self.prefix)), "prefix": self.prefix} for t in trees]
        return [t for t in found if os.path.isdir(t["path"])]

    def forget(self):
        """Drops the last scan, so the next one looks again: something was just written."""
        self._scanned = None

    def scan(self, main_commits, main_features, main_sha, taken=frozenset):
        """({slug: feature}, [errors]). Reused for a few seconds, so open tabs don't multiply the git calls.

        main_commits, main_features: the dashboard's own main. taken: gives its other names in use, such as review
        branches. It runs git, so it is only asked for a new scan.
        A feature of another project has that project's name as "project", and one of the dashboard's own has None.
        """
        with self._lock:
            now = time.monotonic()
            if self._scanned and self._scanned[1] == main_sha and now - self._scanned[0] < self.cache_seconds:
                return self._scanned[2], self._scanned[3]
            features, errors = self._scan(main_commits, main_features, taken())
            self._scanned = (time.monotonic(), main_sha, features, errors)
            return features, errors

    def _scan(self, main_commits, main_features, taken):
        places, others, errors, seen = {}, [], [], set()
        for folder, reported in self._places_to_scan():
            if not os.path.isdir(folder) or _real(folder) in seen:
                continue
            try:
                trees = self._worktrees(folder)
                seen.update(_real(t["path"]) for t in trees)
                top = trees[0]["path"] if trees else folder  # a bare repo has no folder of files
                if self._listed_elsewhere([t["path"] for t in trees] or [folder]):
                    continue
                repo = self._repo(top, trees, main_commits, main_features)
                found = list(self._places(top, self._within(trees) if repo["own"] else trees, repo, errors))
                if repo["own"]:
                    for slug, place in found:
                        places.setdefault(slug, []).append(place)
                elif found or repo["no_main"]:
                    others.append({**repo, "places": found, "name": self._name(top), "folder": top})
            except (GitError, OSError) as e:
                if not (reported and "not a git repository" in str(e)):
                    errors.append({"folder": folder, "error": str(e)})
            except Exception as e:  # whatever is wrong with one repo, the others must still show
                errors.append({"folder": folder, "error": f"{type(e).__name__}: {e}"})
        names = self._add_others(places, others, set(main_features) | taken, errors)
        features = {}
        for slug, found in places.items():
            found.sort(key=lambda p: (p["branch"] is not None and p["open"], p["time"]), reverse=True)
            try:
                features[slug] = {**self._feature(slug, found), "project": names.get(slug)}
            except Exception as e:
                errors.append({"folder": os.path.join(found[0]["folder"], *FEATURES.split("/"), slug), "error": str(e)})
        return features, errors

    def _listed_elsewhere(self, paths):
        """Whether a repo holds another listed project, and not this one."""
        others = self.elsewhere()
        if not others:
            return False
        tops = [_real(p) + os.sep for p in paths]

        def holds(folder):
            return any((_real(folder) + os.sep).startswith(top) for top in tops)
        return not holds(self.config.root) and any(map(holds, others))

    def _add_others(self, places, others, taken, errors):
        """Adds other projects' places to places, and returns {slug: its project's name}.

        Repos with commits in common are one project. A name that is already used, by the dashboard's own project or
        another one, leaves the feature out, because two features under one name can't be told apart.
        """
        projects = []  # each one: {"name", "history", "places": {slug: [place]}, "folders": {slug: folder}}
        for repo in sorted(others, key=lambda r: (r["name"].lower(), norm(r["folder"]))):
            project = next((p for p in projects if not p["history"].isdisjoint(repo["history"])), None)
            if project is None:
                project = {"name": repo["name"], "history": set(), "places": {}, "folders": {}}
                projects.append(project)
            project["history"] |= repo["history"]
            for slug, place in repo["places"]:
                project["places"].setdefault(slug, []).append(place)
                project["folders"].setdefault(slug, repo["folder"])
            if repo["no_main"]:
                errors.append(said(repo["folder"], f"{repo['name']} in {repo['folder']} has no {self.config.main_branch} "
                                                   "branch, so only its uncommitted work is listed."))
        own = set(places) | taken
        used, names = {slug: self.config.project_name for slug in own}, {}
        for project in projects:
            for slug, found in sorted(project["places"].items()):
                if slug in used:
                    folder = project["folders"][slug]
                    errors.append(said(folder, f'"{slug}" is used by both {used[slug]} and {project["name"]}. '
                                               f"The one in {folder} is left out. Rename it there."))
                    continue
                used[slug] = names[slug] = project["name"]
                places[slug] = found
        return names

    def _repo(self, folder, trees, main_commits, main_features):
        """What the repo's work is compared with: {"own", "commits", "features", "history", "no_main"}.

        The dashboard's own project is one whose origin names the same repository, or whose history shares commits with
        the dashboard's main, however old the copy. The address finds a shallow copy, which may show no shared commit.
        It is compared with that main. Any other repo is compared with its local main and origin's together. commits is
        what counts as finished there. features is None when it has no main, so that only uncommitted work counts.
        no_main: that leaves feature branches out, which the page says.
        """
        own = {"own": True, "commits": main_commits, "features": main_features, "history": set(), "no_main": False}
        if not main_commits:
            return own  # there is nothing to tell projects apart with
        address = repo_key(self.config.remote_url())
        if address and repo_key(remote_address(folder, self.config.remote)) == address:
            return own
        mains = self._main_tips(folder)
        heads = [t["head"] for t in trees if t["head"] and t["head"] != NO_COMMIT]
        branches = [line for line in self.git.lines(folder, ["for-each-ref", "--format=%(objectname)",
                                                             f"refs/heads/{self.config.local_prefix}"])]
        history = set()
        for sha in dict.fromkeys([*mains, *heads, *branches]):
            if sha not in history:
                try:
                    commits = self._commits(folder, sha)
                except GitError:
                    continue  # such as a worktree's HEAD that names no commit. _places reports that worktree
                if not main_commits.isdisjoint(commits):
                    return own
                history.update(commits)
        if not mains:
            return {"own": False, "commits": frozenset(history), "features": None, "history": history, "no_main": bool(branches)}
        finished = frozenset().union(*(self._commits(folder, sha) for sha in mains))
        features = set().union(*(self._committed_folders(folder, sha) for sha in mains))
        return {"own": False, "commits": finished, "features": features, "history": history, "no_main": False}

    def _main_tips(self, folder):
        """The commits of the local main and origin's, or else of the branch origin's HEAD names. Empty if neither."""
        remote, form = f"refs/remotes/{self.config.remote}/", "--format=%(refname)%00%(objectname)%00%(symref)"
        head = remote + "HEAD"

        def tips(branch, *more):
            wanted = [f"refs/heads/{branch}", remote + branch]
            lines = self.git.lines(folder, ["for-each-ref", form, *wanted, *more])
            refs = {ref: (sha, symref) for ref, sha, symref in (line.split("\0") for line in lines)}
            return [refs[name][0] for name in wanted if name in refs], refs.get(head)
        found, default = tips(self.config.main_branch, head)
        if not found and default and default[1].startswith(remote):
            found = tips(default[1][len(remote):])[0]
        return found

    def _name(self, path):
        """Another project's name: its own setting, else its repository's name, else its folder's.

        A copied setting or a fork can give the dashboard's own name, which would hide that it is another project.
        """
        try:
            name = json.loads(read_text(os.path.join(path, "tools", "review.config.json")) or "{}").get("projectName")
        except (ValueError, AttributeError, RecursionError):
            name = None
        own = self.config.project_name.casefold()
        for found in (name, repo_name(remote_address(path, self.config.remote) or "")):
            if isinstance(found, str) and found.strip() and found.strip().casefold() != own:
                return found.strip()[:NAME_LENGTH]
        return os.path.basename(os.path.realpath(path))[:NAME_LENGTH]

    def _places_to_scan(self):
        """(folder, whether a report named it): the listed folders, then those agents reported from.

        A reported folder that is no longer a repo's folder, or is one of the dashboard's own, is left out. So is a
        network share, since one that can't be reached holds up every scan.
        """
        for folder in self.config.local_folders:
            yield folder, False
        home = _real(self.config.review_home)
        for path in self.more_folders() if self.more_folders else ():
            if path.startswith("\\\\"):
                continue
            try:
                folder = os.path.realpath(path)  # the database keeps paths in lower case. This gives the name as it is
            except OSError:
                continue  # such as a drive that wants a password
            if not (norm(folder) + os.sep).startswith(home + os.sep) and os.path.exists(os.path.join(folder, ".git")):
                yield folder, True

    def _worktrees(self, folder):
        trees = []
        for line in self.git.lines(folder, ["worktree", "list", "--porcelain"]):
            key, _, value = line.partition(" ")
            if key == "worktree":
                trees.append({"path": os.path.normpath(value), "head": None, "branch": None})
            elif key == "bare":
                trees.pop()  # no files to look at
            elif key == "HEAD":
                trees[-1]["head"] = value
            elif key == "branch":
                trees[-1]["branch"] = value[len("refs/heads/"):]
        return [t for t in trees if os.path.isdir(t["path"])]

    def _places(self, folder, trees, repo, errors):
        main_commits, main_features = repo["commits"], repo["features"]
        prefix = self.config.local_prefix
        branches = {}
        out = self.git.lines(folder, ["for-each-ref", "--format=%(refname)%00%(objectname)%00%(committerdate:unix)%00%(subject)",
                                      f"refs/heads/{prefix}"])
        for line in out:
            ref, sha, at, subject = line.split("\0", 3)
            slug = ref[len(f"refs/heads/{prefix}"):]
            if mf.valid_slug(slug):
                ahead = [c for c in self._commits(folder, sha) if c not in main_commits]
                branches[slug] = {"sha": sha, "time": int(at), "subject": subject, "ahead": ahead}

        # In a project that is a subfolder, another folder's branch is not its work.
        inside = self.prefix if trees and trees[0].get("prefix") else ""
        for info in branches.values():
            info["touches"] = not inside or self._touches(folder, info["ahead"], inside)
        opened = set()
        for tree in trees:
            try:
                found = list(self._places_in(tree, branches, main_features))
            except (GitError, OSError) as e:
                errors.append({"folder": tree["path"], "error": str(e)})  # one broken worktree doesn't hide the rest
                continue
            opened.update(slug for slug, place in found if place["branch"])
            yield from found
        for slug, info in branches.items():
            if info["ahead"] and info["touches"] and slug not in opened:
                yield slug, {"folder": trees[0]["path"] if trees else folder, "open": False, "branch": f"{prefix}{slug}",
                             "prefix": inside,
                             "sha": info["sha"], "time": info["time"], "subject": info["subject"],
                             "ahead": info["ahead"], "uncommitted": []}

    def _places_in(self, tree, branches, main_features):
        prefix = self.config.local_prefix
        path, own, inside = tree["path"], None, tree.get("prefix", "")
        if tree["branch"] and tree["branch"].startswith(prefix):
            own = tree["branch"][len(prefix):]
        changed = self._changed(path, inside)
        if inside and own in branches and not (branches[own]["touches"] or changed):
            branches = {k: v for k, v in branches.items() if k != own}
        for slug in self._feature_folders(path) | ({own} if own in branches else set()):
            under = [f for f in changed if f.startswith(f"{FEATURES}/{slug}/")]
            new = main_features is not None and slug not in main_features and self._has_files(path, slug)
            if new and slug != own and own is not None:
                # A branch built on another feature carries that feature's folder. Only a folder never committed is new work.
                new = slug not in self._committed_folders(path, tree["head"], inside)
            # Without a main, nothing tells a new folder from a finished one but its uncommitted files.
            again = bool(under) and (main_features is None or slug == own or f"{FEATURES}/{slug}/progress.json" in under)
            info = branches.get(slug) if slug == own else None
            if not (new or again or (info and info["ahead"])):
                continue
            yield slug, {"folder": path, "open": True, "prefix": inside, "branch": f"{prefix}{slug}" if info else None,
                         "sha": info["sha"] if info else None, "time": info["time"] if info else 0,
                         "subject": info["subject"] if info else None, "ahead": info["ahead"] if info else [],
                         "uncommitted": changed if info else under}

    def _touches(self, folder, commits, inside):
        """Whether any of these commits changed a file under this folder of the repo."""
        seen = (inside, tuple(commits[:200]))
        if seen not in self._touched:
            names = self.git.run(folder, ["log", "--no-walk", "--no-renames", "--format=", "--name-only", "-z", *seen[1]]) if commits else ""
            self._touched[seen] = any(name.lstrip("\n").startswith(inside) for name in names.split("\0"))
        return self._touched[seen]

    def newer(self, folder, head, sha):
        """How many commits head has past sha, or None when head is not sha and doesn't contain it."""
        if head == sha:
            return 0
        history = self._commits(folder, head)
        if sha not in history:
            return None
        return len(set(history) - set(self._commits(folder, sha)))

    def snapshot(self, folder):
        """The folder's branch, commit and changed files, each with its size and time. Asks git now, not the last scan."""
        trees = self._worktrees(folder)
        tree = next((t for t in trees if norm(t["path"]) == norm(folder)), None)
        inside = ""
        if tree is None and self.prefix:
            tree = next((t for t in self._within(trees) if norm(t["path"]) == norm(folder)), None)
            inside = self.prefix
        if tree is None:
            raise GitError("it is no longer a folder of the repo")
        return {"branch": tree["branch"], "head": tree["head"],
                "files": {name: _stamp(folder, name) for name in self._changed(folder, inside)}}

    def committed_between(self, folder, old, new):
        """The files that differ between two commits, as paths from the project's folder."""
        if old == new:
            return set()
        inside = self.prefix if norm(folder).endswith(norm(self.prefix or ".")) else ""
        out = self.git.run(folder, ["diff-tree", "-r", "-z", "--name-only", "--no-renames", old, new])
        return {f[len(inside):] for f in out.split("\0") if f and f.startswith(inside)}

    def differs(self, folder, before):
        """Why the folder is no longer as the snapshot found it, or None when it is."""
        try:
            now = self.snapshot(folder)
        except (GitError, OSError) as e:
            return f"the folder can't be read: {e}"
        if (now["branch"], now["head"]) != (before["branch"], before["head"]):
            return "the folder has moved to another commit"
        old, new, absent = before["files"], now["files"], object()
        # Godot's import writes these beside new scripts and assets, so one that appears is not somebody's edit.
        changed = sorted(n for n in old.keys() | new.keys()
                         if old.get(n, absent) != new.get(n, absent) and not (n not in old and n.endswith(GENERATED)))
        return f"files in the folder changed: {', '.join(changed[:5])}" if changed else None

    def _commits(self, folder, sha):
        if sha not in self._history:
            self._history[sha] = tuple(self.git.run(folder, ["rev-list", sha]).split())
        return self._history[sha]

    def _changed(self, path, inside=""):
        """Every changed or untracked file, as paths from the project's folder with forward slashes, notes aside."""
        parts = self.git.run(path, ["status", "--porcelain", "-z", "--untracked-files=all"]).split("\0")
        files, i = [], 0
        while i < len(parts):
            if len(parts[i]) > 3:
                files.append(parts[i][3:])
                if "R" in parts[i][:2] or "C" in parts[i][:2]:
                    i += 1  # a rename is followed by its old name
            i += 1
        return [f[len(inside):] for f in files if f.startswith(inside) and not NOTES.match(f[len(inside):])]

    def _feature_folders(self, path):
        base = os.path.join(path, *FEATURES.split("/"))
        if not os.path.isdir(base):
            return set()
        return {n for n in os.listdir(base) if mf.valid_slug(n) and os.path.isdir(os.path.join(base, n))}

    def _has_files(self, path, slug):
        return any(files for _, _, files in os.walk(os.path.join(path, *FEATURES.split("/"), slug)))

    def _committed_folders(self, path, head, inside=""):
        if head not in self._folders:
            text = self.git.run(path, ["show", f"{head}:{inside}{FEATURES}"], check=False) or ""
            self._folders[head] = {line[:-1] for line in text.splitlines()[2:] if line.endswith("/")}
        return self._folders[head]

    # One feature

    def _feature(self, slug, places):
        place = places[0]
        raw = self._read_progress(slug, place)
        progress, error, ignored = (None, None, []) if raw is None else st.parse_progress(raw, slug)
        pages = [p for p in ("design.html", "acceptance.html") if self._has_page(slug, p, place)]
        file = f"{FEATURES}/{slug}/progress.json"
        files = self._changes_in(place["folder"], place["ahead"], place.get("prefix", "")) | set(place["uncommitted"])
        copy = {"progress": progress, "code": any(not f.startswith("docs/") for f in files), "acceptance": "acceptance.html" in pages,
                "only_progress": files == {file},
                "worked": self._worked(place, [f for f in place["uncommitted"] if f != file])}
        return {
            **copy, "slug": slug, "session": (progress or {}).get("session"), "updated": (progress or {}).get("updated"),
            "progressError": error, "progressIgnored": ignored, "pages": pages,
            "folder": place["folder"], "open": place["open"], "branch": place["branch"], "sha": place["sha"],
            "lastCommit": {"at": place["time"], "subject": place["subject"]} if place["ahead"] else None,
            "aheadCommits": place["ahead"], "uncommitted": place["uncommitted"],
            "alsoIn": [p["folder"] for p in places[1:] if norm(p["folder"]) != norm(place["folder"])],
            "place": place,
            "places": places,  # every folder or branch with work on it, the one shown first
            "copies": [progress, *(p for p in (self._other_copy(slug, place) for place in places[1:]) if p)],
        }

    def _changes_in(self, folder, commits, inside=""):
        """The files these commits changed. Merges, such as main merged into the branch, don't count."""
        key = tuple(commits[:COMMITS_READ])
        if key and key not in self._changes:
            out = self.git.run(folder, ["log", "--no-walk", "--no-merges", "--name-only", "--format=", "-z", *key])
            self._changes[key] = {f.strip("\n") for f in out.split("\0")} - {""}
        return {f[len(inside):] for f in self._changes.get(key, set()) if f.startswith(inside) and not NOTES.match(f[len(inside):])}

    def _own_time(self, folder, commits):
        """When the newest of these commits was made, leaving out merges."""
        key = ("time", *commits[:COMMITS_READ])
        if commits and key not in self._changes:
            out = self.git.run(folder, ["log", "--no-walk", "--no-merges", "--format=%ct", *key[1:]])
            self._changes[key] = max(map(int, out.split()), default=None)
        return self._changes.get(key)

    def _worked(self, place, changed):
        """When the latest work was: the newest own commit, or the newest change to an uncommitted file."""
        times = [t for t in [self._own_time(place["folder"], place["ahead"])] if t]
        for name in changed if place["open"] else []:
            try:
                times.append(os.path.getmtime(os.path.join(place["folder"], *name.split("/"))))
            except OSError:
                pass  # deleted
        return max(times, default=None)

    def _has_page(self, slug, page, place):
        try:
            return self.read(slug, page, place) is not None
        except OSError:
            return True  # there, but locked by whoever is saving it

    def read(self, slug, relpath, place):
        """A file from the feature's folder: from disk where the branch is open, else from its last commit."""
        if not place["open"]:
            return self.git.run(place["folder"], ["show", f"{place['sha']}:{place.get('prefix', '')}{FEATURES}/{slug}/{relpath}"],
                                check=False, binary=True)
        expected = os.path.join(os.path.realpath(place["folder"]), *FEATURES.split("/"), slug)
        base = os.path.realpath(expected)
        full = os.path.realpath(os.path.join(base, *relpath.split("/")))
        try:
            # The feature folder, and the file in it, must really be where they appear to be: no links leading out.
            if norm(base) != norm(expected) or os.path.commonpath([base, full]) != base:
                return None
            if not os.path.isfile(full):
                return None
        except ValueError:
            return None
        with open(full, "rb") as f:
            return f.read()

    def _read_progress(self, slug, place):
        """The progress file's text, or None. While it is being saved, the last good version stands in for one refresh."""
        key = (norm(place["folder"]), slug)
        try:
            raw = self.read(slug, "progress.json", place)
        except OSError:
            raw = b""
        if raw is None:
            self._progress.pop(key, None)
            return None
        text = raw.decode("utf-8-sig", "replace")
        if mf.is_json(text):
            self._progress[key] = [text, False]
            return text
        kept = self._progress.get(key)
        if kept and not kept[1]:
            kept[1] = True
            return kept[0]
        return text

    def _other_copy(self, slug, place):
        """The status in another folder or branch, or None. One that can't be read right now is read the next time."""
        key = (place["sha"], slug)
        if not place["open"] and key in self._shown:
            return self._shown[key]
        try:
            raw = self.read(slug, "progress.json", place)
        except (GitError, OSError):
            return None
        found = st.parse_progress(raw.decode("utf-8-sig", "replace"), slug)[0] if raw is not None else None
        if not place["open"]:
            self._shown[key] = found
        return found

    def commits(self, feature):
        if not feature["sha"]:
            return []
        out = self.git.lines(feature["folder"], ["log", f"--max-count={COMMITS_SHOWN}", "--format=%H%x00%h%x00%an%x00%ad%x00%s",
                                                 "--date=short", feature["sha"]])
        ahead, rows = set(feature["aheadCommits"]), []
        for line in out:
            full, sha, author, date, subject = line.split("\0", 4)
            if full in ahead:
                rows.append({"sha": sha, "author": author, "date": date, "subject": subject})
        return rows
