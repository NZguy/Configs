"""The review dashboard's actions and branch statuses. The HTTP layer (api.py) only checks requests and calls these."""
import json
import os
import platform
import re
import secrets
import threading
import time
from datetime import datetime

from work.agents import ClaudeSource
from work.read_in import Work
from work.sessions import Sessions

from . import manifest as mf
from . import ready
from .errors import ApiError
from .features import Features
from .folder_notes import MAX_NOTE, FolderNotes
from .gitops import FolderGit, Git, GitError, find_main, folder_prefix, has_commits, repo_top
from .jobs import Busy, Games, Runner, job_env
from .local import FEATURES, FILES_SHOWN, LocalFeatures
from .state import State

SUMMARY_LINE = re.compile(r"^(PASS|FAIL)\s{2}(\S+)\s{2}(.*)$")
TEST_ROW = re.compile(r"^\s+([a-z0-9_]+)\s+(scenario|engine)\b")
SUITE_TAG = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
KIND_WIDTH, TAGS_WIDTH = 9, 18  # column widths in tools/Integ's PrintList
ROWS_SECONDS = 10  # how long a detail view may go by the rows the list was built from. The page asks every 5
NO_GITHUB = "This project has no GitHub copy, so that isn't available for it."
BAD_NAME = re.compile(r"cannot lock ref 'refs/remotes/[^/]+/([^']+)': Unable to create .*: Invalid argument")
MAIN_COPY = "_main"  # the folder and state entry of the dashboard's own copy of main. Not a valid slug, so no branch can clash


class ReviewService(FolderNotes):
    """One project's builds. The token and the sessions are the dashboard's, shared by every project."""

    def __init__(self, config, token=None, added=False):
        """added: a project added on the Projects page, which is written nothing until something is done with it."""
        self.config = config
        self.git = Git(config)
        self.local = LocalFeatures(config)
        self.features = Features(config, self.git, self.local)
        self.no_main = False  # it has commits, and neither main nor master
        self.url_prefix = ""  # "/projects/<key>" in front of its file addresses, unless it is the first project
        self.changed = lambda: None  # told when something here changed, so the next answer is worked out again
        self.on_stop = None
        self.choose_git()
        self.features.kept = lambda: {s for s in self.state.slugs() if s != MAIN_COPY and self._pulled(s, self.state.branch(s))}
        self.state = State(config.state_dir, added)
        self.runner = Runner()
        self.games = Games()
        self.token = token or secrets.token_urlsafe(32)
        self.last_checked = None
        self._built = None  # (time, rows) of the last builds()
        self.rows_seconds = ROWS_SECONDS
        self.fetch_error = None
        self.fetch_note = None
        self.work = None
        self.sessions = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._slug_locks = {}
        self._locks_lock = threading.Lock()

    def choose_git(self):
        """The review clone for a project with a GitHub copy, else its own folder, read only. Asked again at each refresh."""
        config = self.config
        if not os.path.isdir(config.root) or repo_top(config.root) is None:
            return  # a folder without git stays as it was
        if not config.main_named:
            found = find_main(config.root, config.remote)
            config.main_branch = found or "main"
            self.no_main = not found and has_commits(config.root)
        # A subfolder of a repo is read in place too: a review clone would be of the whole repo.
        in_place = not config.remote_url() or bool(folder_prefix(config.root))
        if in_place != isinstance(self.git, FolderGit):
            self.git = self.features.git = FolderGit(config) if in_place else Git(config)

    @property
    def remote(self):
        """Whether the project has a GitHub copy, with everything that needs one."""
        return not isinstance(self.git, FolderGit)

    def _need_remote(self):
        if not self.remote:
            raise ApiError(409, NO_GITHUB)

    def _lock(self, slug):
        """Held across an action's checks and its change, so another press can't slip in between."""
        with self._locks_lock:
            return self._slug_locks.setdefault(slug, threading.RLock())

    # The work database (tools/work)

    def open_work(self, home, store=None, key=None, title=None):
        """Opens the database. A dashboard without one shows what the status files say.

        store: one already open and shared with other projects. key and title: as the project is listed.
        """
        key = key or self.config.project_key
        if not key:
            return
        self.work = Work(home, key, title or self.config.project_name, store)
        self.features.files = self._read_files
        self.features.blocks = self.work.blocks
        self.local.more_folders = lambda: self.work.folders(platform.node())  # as work/client.py sends it
        if store is None:
            self.work.check()  # the first refresh reads in the rest

    def open_sessions(self, home):
        """The sessions on this PC, after open_work. Without a work folder they are only kept in memory."""
        self.sessions = Sessions(ClaudeSource(self.config.claude_command), home, self.work)

    def _read_files(self, copies):
        epics, _, complete = self.features.joined_plan()
        if complete:  # an unreadable file must not take its features off their epics
            self.work.roadmap(epics)
        self.work.files(copies)

    def _done(self, rows):
        sha = self.git.main_sha()
        on_main = self.features.on_main()
        done = {r["slug"]: on_main.get(r["slug"], {}).get("progress") for r in rows
                if r["id"] == r["slug"] and r["shown"] and r["shown"]["stage"] == "done"}
        self.work.done(done, lambda slug: self.git.merge_times(sha, f"{FEATURES}/{slug}"))

    def read_in(self):
        """Brings the database up to date with git, or with the folder of a project that has none."""
        try:
            if self.git.ready():
                self.builds()
            elif not os.path.exists(os.path.join(self.config.root, ".git")):
                self.work.folder(self.config.root, self.features.more_roadmaps())
        except Exception as e:  # the poller must go on
            self.fetch_error = self.fetch_error or str(e)

    # Polling

    def start_poller(self):
        threading.Thread(target=self._poll_loop, daemon=True).start()
        if self.sessions:
            self.sessions.start()

    def stop(self):
        if self.on_stop:
            self.on_stop()
        self._stop.set()
        self._wake.set()
        if self.sessions:
            self.sessions.stop()
        if self.work:
            self.work.close()

    def _poll_loop(self):
        while not self._stop.is_set():
            self.refresh()
            self._wake.wait(self.config.poll_seconds)
            self._wake.clear()

    def refresh(self, check=True):
        """check: also takes in waiting reports and backs the database up, which one project does for all."""
        self.choose_git()
        self._fetch()
        if self.work:
            if check:
                self.work.check()
            self.read_in()

    def _fetch(self):
        if not self.remote:
            self.fetch_error = self.fetch_note = None
            self.last_checked = time.time()
            return
        if not self.git.ready():
            self.fetch_error = "The review clone is not set up yet."
            self.last_checked = time.time()
            return
        try:
            self.git.fetch()
            self.fetch_error = self.fetch_note = None
        except GitError as e:
            names = BAD_NAME.findall(str(e))
            others = [line for line in str(e).splitlines() if line.startswith(("error:", "fatal:")) and not BAD_NAME.search(line)]
            if names and not others:
                # Git still updated every other branch, so this is not a failed check.
                self.fetch_error = None
                self.fetch_note = f"Not shown, because Windows doesn't allow the name: {', '.join(names)}. Everything else is up to date."
            else:
                self.fetch_error, self.fetch_note = str(e), None
        self.last_checked = time.time()

    # Reading

    def _worktree(self, slug):
        return self.config.worktree_path(slug)

    def _pulled(self, slug, st):
        return bool(st.get("pulledSha")) and os.path.isdir(self._worktree(slug))

    def _status(self, slug, remote_sha, manifest, error, st, sync=None):
        pulled = self._pulled(slug, st)
        job = st.get("lastJob") or {}
        if remote_sha is None:
            return "gone"
        # Merged comes before Invalid: once every commit is on main, nothing on the branch can be lost,
        # whether or not it carries a review.json.
        if merged(sync):
            return "merged"
        if error:
            return "invalid"
        if pulled and remote_sha != st.get("pulledSha"):
            return "updated"
        if not pulled:
            return "new"
        if job.get("state") == "interrupted":
            return "interrupted"
        if job.get("kind") == "pull" and job.get("state") == "failed":
            return "build-failed"
        if job.get("kind") == "tests" and job.get("state") == "failed":
            return "tests-failed"
        if st.get("approved"):
            return "approved"
        if st.get("playtested"):
            return "playtested"
        acc = (st.get("results") or {}).get("acceptance")
        if acc and acc.get("passed") and acc.get("sha") == st.get("pulledSha"):
            return "tests-passed"
        if st.get("builtSha") == st.get("pulledSha"):
            return "built"
        return "not-built"

    def _entry(self, slug, remote_sha):
        st = self.state.branch(slug)
        if remote_sha:
            manifest, error, host = self.features.manifest(slug, remote_sha)
        else:
            manifest, error, host = None, None, {"passed": None, "tests": [], "errors": []}
        sync = self.git.ahead_behind(slug) if remote_sha else None
        return {
            "slug": slug,
            "title": manifest["title"] if manifest else slug,
            "sha": remote_sha,
            "status": self._status(slug, remote_sha, manifest, error, st, sync),
            "error": error,
            "host": host["passed"],
            "publisher": manifest["publisher"] if manifest else None,
            "sync": sync,
            "pulledSha": st.get("pulledSha"),
            "gameRunning": self.games.running(slug),
        }

    def _home(self):
        return {"cloneReady": self.git.ready(), "reviewHome": self.config.review_home,
                "cloneDir": self.config.clone_dir, "remoteUrl": self.config.remote_url()}

    def branches(self):
        job = self.runner.busy_with()
        if not self.git.ready():
            return {"branches": [], "lastChecked": self.last_checked, "fetchError": None,
                    "job": job.snapshot(since=10 ** 9) if job else None,
                    "godotFound": self.config.resolve_godot() is not None, **self._home()}
        remote = self.git.remote_branches()
        slugs = set(remote) | {s for s in self.state.slugs()
                               if self.remote and s != MAIN_COPY and self._pulled(s, self.state.branch(s))}
        rows = [self._entry(s, remote.get(s)) for s in sorted(slugs) if mf.valid_slug(s) or s in remote]
        return {"branches": rows, "lastChecked": self.last_checked, "fetchError": self.fetch_error, "fetchNote": self.fetch_note,
                "job": job.snapshot(since=10 ** 9) if job else None,
                "godotFound": self.config.resolve_godot() is not None, **self._home()}

    # One row per feature, wherever its work is (features.py)

    def builds(self):
        """What branches() gives, plus rows: each feature once, with its one status."""
        result = self.branches()
        result.update({"rows": [], "localErrors": []})
        if result["cloneReady"]:
            result["rows"], result["localErrors"] = self.features.rows(result["branches"])
            if self.work:
                self._done(result["rows"])
            for row in result["rows"]:
                row["looksGood"] = self._looks_good(row)
            self._built = (time.monotonic(), result["rows"])
        result["work"] = self.work.summary() if self.work else None
        return result

    def roadmap(self, builds=None):
        """Every epic with its features in order, planned ones too, with the same statuses as builds()."""
        builds = builds or self.builds()
        plan = self.features.roadmap(builds["rows"]) if builds["cloneReady"] else {"epics": [], "other": [], "error": None}
        return {"cloneReady": builds["cloneReady"], **plan}

    def _merged_feature(self, slug):
        self._check_slug(slug)
        feature = self.features.merged().get(slug)
        if feature is None:
            raise ApiError(404, "no such feature on main")
        return feature

    def merged_detail(self, slug):
        feature = self._merged_feature(slug)
        sha = self.git.main_sha()
        manifest, _, host = self.features.manifest(slug, sha)
        copy = self.state.branch(MAIN_COPY)
        st = self.state.branch(slug)
        last = self.runner.last.get(slug)
        return {**feature, "sha": sha, "manifest": manifest, "hostResults": host,
                "docs": [{"name": n, "url": self._doc_url(slug, n)} for n in feature["docs"]],
                "built": self._main_ready(sha), "folder": self._worktree(MAIN_COPY) if copy.get("pulledSha") else None,
                "gameRunning": self.games.running(MAIN_COPY), "result": st.get("mainResult"),
                "lastJob": st.get("lastJob"), "lastLog": last.snapshot()["lines"][-200:] if last else []}

    def _doc_url(self, slug, name):
        """The page in this checkout, where its links to other docs work, or main's copy if this one is missing or different."""
        rel = f"docs/features/{slug}/{name}"
        try:
            with open(os.path.join(self.config.root, *rel.split("/")), "rb") as f:
                here = f.read().replace(b"\r\n", b"\n")
        except OSError:
            here = None
        same = here is not None and here == (self.git.show(self.git.main_sha(), rel) or b"").replace(b"\r\n", b"\n")
        return f"/{rel}" if same and not self.url_prefix else f"{self.url_prefix}/main-files/{slug}/{name}"

    def main_file(self, slug, relpath):
        """A file from a merged feature's folder on main."""
        self._merged_feature(slug)
        return self._show_file(slug, self.git.main_sha(), relpath)

    def _main_ready(self, sha):
        copy = self.state.branch(MAIN_COPY)
        return copy.get("builtSha") == sha and os.path.isdir(self._worktree(MAIN_COPY))

    def _main_steps(self, sha, godot):
        """Job steps that bring the dashboard's copy of main to a commit and build it. None are needed if it is ready."""
        if self._main_ready(sha):
            return []
        if self.games.running(MAIN_COPY):
            raise ApiError(409, "game running: close the game first")

        def update():
            self.state.update(MAIN_COPY, builtSha=None)
            self.git.checkout_main(self._worktree(MAIN_COPY), sha)
            self.state.update(MAIN_COPY, pulledSha=sha)
            return f"Main is at {sha[:8]} in {self._worktree(MAIN_COPY)}"

        values = self._values(MAIN_COPY, godot)
        build = self.config.command("build", values)
        return [update, *(self.config.command("prepare", values) or []), *([build] if build else []),
                lambda: self.state.update(MAIN_COPY, builtSha=sha) and None]

    def run_merged(self, slug):
        """Runs a merged feature's acceptance tests on the latest main, building it first if needed."""
        manifest, sha, godot = self._merged_action(slug)
        names = manifest["acceptanceTests"]
        if not names:
            raise ApiError(409, "this feature's review.json names no integ tests")
        cmd = self.config.command("tests.named", self._values(MAIN_COPY, godot, tests=",".join(names)))
        if not cmd:
            raise ApiError(409, "no command configured for named tests")
        path = self._worktree(MAIN_COPY)

        started = []

        def clear_old():
            started.append(True)
            clear_results(path, names)

        def done(job):
            result = {"passed": job.state == "passed", "state": job.state, "sha": sha, "at": job.finished,
                      "tests": collect_results(path, names, list(job.lines))}
            # When main could not be updated or built, no test ran, so the last result stands.
            self._record_job(slug, job, sha, **({"mainResult": result} if started else {}))

        return self._start(slug, "main-tests", [*self._main_steps(sha, godot), clear_old, cmd], done, godot, sha,
                           MAIN_COPY).snapshot()

    def play_merged(self, slug):
        """Plays a merged feature's demo slice on the latest main, building it first if needed."""
        manifest, sha, godot = self._merged_action(slug)
        demo = manifest["demoSlice"]
        if not demo:
            raise ApiError(409, "this feature's review.json has no demo slice")
        if self.games.running(MAIN_COPY):
            raise ApiError(409, "the game is already running")
        cmd = self.config.command("playDemo", self._values(MAIN_COPY, godot, room=demo["room"], entry=demo["entry"]))
        if not cmd:
            raise ApiError(409, "no play command configured")

        def launch():
            log = os.path.join(self.config.state_dir, "logs", f"{MAIN_COPY}-game.log")
            self.games.start(MAIN_COPY, cmd, self._worktree(MAIN_COPY), self._env(godot), log)
            return "Started the demo slice"

        return self._start(slug, "main-play", [*self._main_steps(sha, godot), launch],
                           lambda job: self._record_job(slug, job, sha), godot, sha, MAIN_COPY).snapshot()

    def _merged_action(self, slug):
        self._need_remote()
        self._merged_feature(slug)
        sha = self.git.main_sha()
        manifest, error, _ = self.features.manifest(slug, sha)
        if error:
            raise ApiError(409, f"nothing to run: {error}")
        return manifest, sha, self._godot()

    def _local_feature(self, slug):
        self._check_slug(slug)
        feature = self.features.on_this_pc()[0].get(slug)
        if feature is None:
            raise ApiError(404, "no local work on this feature")
        return feature

    def local_detail(self, slug):
        feature = self._local_feature(slug)
        sha = self.git.remote_branches().get(slug)
        review = self._entry(slug, sha) if sha or self._pulled(slug, self.state.branch(slug)) else None
        taken = bool(review) and self.features.different_work(review, feature)
        summary = self.features.local_summary(feature, None if taken else review, taken)
        if not taken and slug in self.features.merged():
            summary["mergedBefore"] = True
        if taken:
            summary["taken"] = ready.taken(self.config.prefix + slug)
        row = self._ready_row(slug)
        if row:
            summary["ready"] = self._ready_detail(row, feature)
        if not (self.remote and self._pulled(slug, self.state.branch(slug))):
            summary.update(self._folder_view(slug, (feature, self._published(slug) if sha else None)))
        return {**summary,
                **{k: feature[k] for k in ("updated", "progressError", "progressIgnored", "pages", "alsoIn")},
                "commits": self.local.commits(feature),
                "files": feature["uncommitted"][:FILES_SHOWN]}

    def local_file(self, slug, relpath):
        """A file from the feature's folder in the user's own copy of the repo."""
        feature = self._local_feature(slug)
        safe = mf.safe_relative_path(relpath)
        if safe is None:
            raise ApiError(403, "path not allowed")
        try:
            data = self.local.read(slug, safe, feature["place"])
        except OSError as e:
            raise ApiError(503, f"the file can't be read right now: {e.strerror}")
        if data is None:
            raise ApiError(404, "no such file in the feature's folder")
        return safe, data

    def _remote_feature(self, name):
        if not self.git.ready():
            raise ApiError(409, "set up the review clone first")
        feature = self.features.remote().get(name)
        if feature is None:
            raise ApiError(404, "no such unmerged feature branch")
        return feature

    def remote_detail(self, name):
        """An unpublished feature branch on GitHub. View only."""
        feature = self._remote_feature(name)
        why = None
        if any(r["remote"] and r["remote"]["slug"] == name and not r["local"] and not self._waits_published(r)
               and r["shown"] and r["shown"]["stage"] == "ready-for-review" for r in self._rows()):
            why = (f"It is only on GitHub as {feature['branch']} and not published, so there is no folder here to run it "
                   "from and no review branch to pull.")
        return {"why": why,
                **{k: feature[k] for k in ("slug", "branch", "sha", "lastCommit", "pages", "progressError", "progressIgnored")},
                "ahead": len(feature["aheadCommits"]), "commits": self.git.commits(feature["sha"])}

    def remote_file(self, slug, relpath):
        """A file from the feature's folder on its unpublished branch."""
        self._check_slug(slug)
        return self._show_file(slug, self._remote_feature(slug)["sha"], relpath)

    def detail(self, slug):
        self._check_slug(slug)
        remote = self.git.remote_branches()
        sha = remote.get(slug)
        st = self.state.branch(slug)
        if sha is None and not self._pulled(slug, st):
            raise ApiError(404, "no such review branch")
        entry = self._entry(slug, sha)
        manifest, error, host = self.features.manifest(slug, sha) if sha else (None, None, {"passed": None, "tests": [], "errors": []})
        path = self._worktree(slug)
        pulled = self._pulled(slug, st)
        notes = None
        if pulled:
            notes_path = os.path.join(path, "docs", "features", slug, "playtest-notes.md")
            if os.path.isfile(notes_path):
                with open(notes_path, encoding="utf-8", errors="replace") as f:
                    notes = f.read()[-20000:]
        last = self.runner.last.get(slug)
        progress, progress_error = self.features.progress(slug, sha)[:2] if sha else (None, None)
        entry.update({
            "manifest": manifest,
            "progress": progress,
            "progressError": progress_error,
            "hostResults": host,
            "commits": self.git.commits(self.git.remote_ref(slug)) if sha else [],
            "pulled": pulled,
            "worktree": path if pulled else None,
            "here": self._here(slug, sha),
            "hereResults": self._folder_results(slug),
            "uncommitted": self.git.uncommitted(path) if pulled else [],
            "localCommits": self.git.local_commits(path, slug) if pulled and sha else [],
            "results": st.get("results") or {},
            "tests": saved_tests(st.get("tests")),
            "playtested": bool(st.get("playtested")),
            "approved": bool(st.get("approved")),
            "builtSha": st.get("builtSha"),
            "lastJob": {"kind": last.kind, "state": last.state} if last and last.kind.startswith("here-") else st.get("lastJob"),
            "lastLog": last.snapshot()["lines"][-200:] if last else [],
            "notes": notes,
            "notesError": st.get("notesError"),
        })
        if not pulled:
            entry.update(self._folder_view(slug))
        return entry

    def file(self, slug, relpath):
        """A file from docs/features/<slug>/ on the fetched branch, read with git show."""
        self._check_slug(slug)
        if mf.safe_relative_path(relpath) is None:
            raise ApiError(403, "path not allowed")
        sha = self.git.remote_branches().get(slug)
        if sha is None:
            raise ApiError(404, "no such review branch")
        return self._show_file(slug, sha, relpath)

    def _show_file(self, slug, sha, relpath):
        safe = mf.safe_relative_path(relpath)
        if safe is None:
            raise ApiError(403, "path not allowed")
        data = self.git.show(sha, f"docs/features/{slug}/{safe}")
        if data is None:
            raise ApiError(404, "no such file at that commit")
        return safe, data

    # Actions

    def _check_slug(self, slug):
        if not mf.valid_slug(slug):
            raise ApiError(400, "not a valid branch name")
        if not self.git.ready():
            raise ApiError(409, "set up the review clone first")

    def setup(self):
        """Makes the review clone, the dashboard's own copy of the repo, as a job."""
        self._need_remote()
        if self.git.ready():
            raise ApiError(409, "the review clone is already set up")
        if not self.config.remote_url():
            raise ApiError(409, "no remote URL: set remoteUrl in tools/review.config.json")
        os.makedirs(self.config.review_home, exist_ok=True)

        def clone():
            message = self.git.clone()
            self.refresh()
            return message

        try:
            job = self.runner.start("setup", "setup", [clone], self.config.review_home, job_env({}),
                                    os.path.join(self.config.state_dir, "logs"), lambda j: self.changed())
        except Busy as b:
            raise ApiError(409, "busy", job=b.job_id)
        return job.snapshot()

    def _remote_manifest(self, slug):
        sha = self.git.remote_branches().get(slug)
        if sha is None:
            raise ApiError(404, "no such review branch")
        manifest, error, _ = self.features.manifest(slug, sha)
        if error:
            raise ApiError(409, f"the branch's review.json is invalid: {error}")
        return sha, manifest

    def _require_pulled(self, slug):
        st = self.state.branch(slug)
        if not self._pulled(slug, st):
            raise ApiError(409, "pull the branch first")
        return st

    def _require_clean(self, path):
        files = self.git.uncommitted(path)
        if files:
            raise ApiError(409, "uncommitted changes", files=files[:50])

    def _godot(self):
        """Godot's path, or "" for a project that doesn't use it."""
        godot = self.config.resolve_godot()
        if godot is None and self.config.needs_godot():
            raise ApiError(409, "Godot was not found. Set GODOT_BIN, or GODOT_BIN in .runsettings.")
        return godot or ""

    def _values(self, slug, godot, path=None, **extra):
        return {"godot": godot, "worktree": path or self._worktree(slug), **extra}

    def _start(self, slug, kind, steps, on_done, godot, sha, folder=None, path=None):
        def mark_running():
            if path:
                return  # lastJob sets the pulled copy's status, and this runs in another folder
            self.state.update(slug, lastJob={"kind": kind, "state": "running", "sha": sha})
        try:
            def done(job):
                on_done(job)
                self.changed()

            return self.runner.start(slug, kind, [mark_running, *steps], path or self._worktree(folder or slug),
                                     self._env(godot), os.path.join(self.config.state_dir, "logs"), done)
        except Busy as b:
            raise ApiError(409, "busy", job=b.job_id)

    @staticmethod
    def _env(godot):
        return job_env({"GODOT_BIN": godot} if godot else {})

    def _record_job(self, slug, job, sha, **changes):
        self.state.update(slug, lastJob={"id": job.id, "kind": job.kind, "state": job.state, "sha": sha,
                                         "at": job.finished, "log": job.log_path}, **changes)

    def pull(self, slug):
        self._need_remote()
        self._check_slug(slug)
        with self._lock(slug):
            return self._pull(slug)

    def _pull(self, slug):
        sha, manifest = self._remote_manifest(slug)
        if self.games.running(slug):
            raise ApiError(409, "game running: close the game first")
        if self.runner.busy_with():
            raise ApiError(409, "busy", job=self.runner.busy_with().id)
        godot = self._godot()
        path = self._worktree(slug)
        st = self.state.branch(slug)
        exists = os.path.isdir(path)
        if exists:
            self._require_clean(path)
        else:
            elsewhere = self.git.checked_out_elsewhere(slug, path)
            if elsewhere:
                raise ApiError(409, f"{self.config.prefix}{slug} is checked out in another folder: {elsewhere}")

        def update():
            if os.path.isdir(path):
                kept = self.git.update_worktree(path, slug, st.get("pulledSha"))
                message = f"Updated {path} to {sha[:8]}" + (f", kept {kept} local commit(s)" if kept else "")
            else:
                self.git.add_worktree(slug, path)
                message = f"Created {path} at {sha[:8]}"
            self.state.update(slug, pulledSha=sha, builtSha=None)
            return message

        values = self._values(slug, godot)
        steps = [update]
        steps += self.config.command("prepare", values) or []
        build = self.config.command("build", values)
        if build:
            steps.append(build)
        list_cmd = self.config.command("listTests", values)
        if list_cmd:
            marker = "> " + " ".join(list_cmd)

            def read_tests():
                lines = list(self.runner.current.lines)
                start = max((i for i, line in enumerate(lines) if line == marker), default=len(lines))
                tests = parse_test_list("\n".join(lines[start + 1:]))
                self.state.update(slug, tests=tests)
                return f"Found {len(tests)} tests"

            steps += [list_cmd, read_tests]

        def done(job):
            self._record_job(slug, job, sha, builtSha=sha if job.state == "passed" else None)

        return self._start(slug, "pull", steps, done, godot, sha).snapshot()

    def run_tests(self, slug, suite, tests=None):
        self._need_remote()
        self._check_slug(slug)
        st = self._require_pulled(slug)
        _, manifest = self._remote_manifest(slug)
        godot = self._godot()
        if suite == "acceptance":
            names = manifest["acceptanceTests"]
            if not names:
                raise ApiError(409, "the branch's review.json names no acceptance tests")
            cmd = self.config.command("tests.named", self._values(slug, godot, tests=",".join(names)))
        elif suite == "named":
            known = {t["name"] for t in saved_tests(st.get("tests"))}
            names = tests or []
            if not names or not all(mf.valid_test_name(n) and n in known for n in names):
                raise ApiError(400, "pick tests from the branch's list")
            cmd = self.config.command("tests.named", self._values(slug, godot, tests=",".join(names)))
        elif suite in ("quick", "full"):
            names = []
            cmd = self.config.command(f"tests.{suite}", self._values(slug, godot))
        else:
            raise ApiError(400, "unknown suite")
        if not cmd:
            raise ApiError(409, f"no command configured for {suite}")
        sha = st.get("pulledSha")
        path = self._worktree(slug)

        def done(job):
            results = dict(self.state.branch(slug).get("results") or {})
            results[suite] = {"passed": job.state == "passed", "state": job.state, "sha": sha, "at": job.finished,
                              "tests": collect_results(path, names, list(job.lines)), "log": job.log_path, "folder": path}
            self._record_job(slug, job, sha, results=results)

        return self._start(slug, "tests", [cmd], done, godot, sha).snapshot()

    def play(self, slug, mode):
        self._need_remote()
        self._check_slug(slug)
        with self._lock(slug):
            return self._play(slug, mode)

    def _play(self, slug, mode):
        st = self._require_pulled(slug)
        _, manifest = self._remote_manifest(slug)
        godot = self._godot()
        busy = self.runner.busy_with(slug)
        if busy and busy.kind in ("pull", "here-play"):
            raise ApiError(409, "busy", job=busy.id)
        if st.get("builtSha") != st.get("pulledSha"):
            raise ApiError(409, "build the branch first")
        if self.games.running(slug):
            raise ApiError(409, "the game is already running")
        if mode == "demo":
            demo = manifest["demoSlice"]
            if not demo:
                raise ApiError(409, "the branch's review.json has no demo slice")
            cmd = self.config.command("playDemo", self._values(slug, godot, room=demo["room"], entry=demo["entry"]))
        elif mode == "start":
            cmd = self.config.command("play", self._values(slug, godot))
        else:
            raise ApiError(400, "unknown play mode")
        if not cmd:
            raise ApiError(409, "no play command configured")
        log = os.path.join(self.config.state_dir, "logs", f"{slug}-game.log")
        self.games.start(slug, cmd, self._worktree(slug), self._env(godot), log)
        return {"started": True, "command": cmd}

    # Work that says ready for review and is not published, tried from its own folder on this PC

    def _published(self, slug):
        """The commit of the review branch that is waiting for the user, or None."""
        sha = self.git.remote_branches().get(slug)
        return sha if sha and not merged(self.git.ahead_behind(slug)) else None

    @staticmethod
    def _waits_published(row):
        review = row["review"]
        return bool(review and review["sha"] and review["status"] != "merged")

    def _rows(self):
        """The rows the list was last built from, or new ones if that was a while ago. For views, never for a press."""
        if self._built and time.monotonic() - self._built[0] < self.rows_seconds:
            return self._built[1]
        return self.builds()["rows"]

    def _ready_row(self, slug, press=False):
        """The row of this PC's work on a feature, when it says ready for review and nothing published waits. Else None.

        press: looks at how things are now, before anything runs.
        """
        if press and self._published(slug):
            return None
        rows = self.builds()["rows"] if press else self._rows()
        if any(r["slug"] == slug and self._waits_published(r) for r in rows):
            return None
        return next((r for r in rows if r["local"] and r["slug"] == slug
                     and r["shown"] and r["shown"]["stage"] == "ready-for-review"), None)

    def _ready_here(self, row, feature):
        """(here, why): what can be run from the folder, as _here gives it, and why something or everything can't be."""
        slug, own = feature["slug"], self.config.project_name
        if feature["project"]:
            return None, f"This is {feature['project']}'s work, and this dashboard only tests and plays {own}'s."
        branch = self.config.local_prefix + slug
        place = next((p for p in feature["places"] if p["open"] and p["branch"] == branch), None)
        if place is None:
            return None, ready.not_open(branch)
        if row["group"] != "ready":
            return None, f"GitHub has newer work on {branch} than this folder, so update the folder to test or play it."
        try:
            raw = self.local.read(slug, "review.json", place)
            manifest, problem, note = ready.review_file(slug, None if raw is None else raw.decode("utf-8-sig", "replace"),
                                                        not self.config.needs_godot())
        except OSError as e:
            return None, f"The folder's review.json can't be used: {e}"
        if problem:
            return None, problem
        return {"folder": place["folder"], "uncommitted": len(place["uncommitted"]), "newer": 0,
                "acceptanceTests": manifest["acceptanceTests"], "demoSlice": manifest["demoSlice"],
                "acceptancePage": manifest["acceptancePage"]}, note

    def _ready_detail(self, row, feature):
        slug = feature["slug"]
        here, why = self._ready_here(row, feature)
        page = (here and here["acceptancePage"]) or ("acceptance.html" in feature["pages"] and f"{FEATURES}/{slug}/acceptance.html")
        rel = mf.feature_path(slug, page) if page else None
        try:
            if rel and self.local.read(slug, rel, feature["place"]) is None:
                rel = None
        except OSError:
            pass  # being saved
        last = self.runner.last.get(slug)
        ran_here = last and last.kind.startswith("here-")
        return {"slug": slug, "sha": feature["sha"], "here": here, "why": why, "published": False,
                "noPage": None if rel else ready.no_page(slug, page or None),
                "uncommitted": ready.uncommitted(slug, feature["uncommitted"]) if here else None,
                "acceptancePage": f"{self.url_prefix}/local-files/{slug}/{rel}" if rel else None,
                "hereResults": self._folder_results(slug),
                "gameRunning": self.games.running(slug),
                "lastJob": {"kind": last.kind, "state": last.state} if ran_here else None,
                "lastLog": last.snapshot()["lines"][-200:] if ran_here else []}

    # The feature's own folder on this PC, when it holds the published commit or work on top of it

    def _here(self, slug, sha):
        """What can be tested and played in the feature's own folder, or None. The folder on its row comes first.

        That needs the feature's branch open there, at the published commit or one that contains it.
        Uncommitted files are fine, and are counted. The tests and demo slice are the folder's own, when its
        review.json can be read, so that new tests are included.
        """
        feature = self.features.on_this_pc()[0].get(slug) if sha else None
        if feature and feature["project"]:
            feature = None  # never another project's folder
        for place in feature["places"] if feature else ():
            if not place["open"] or not place["branch"]:
                continue
            folder = place["folder"]
            try:
                newer = self.local.newer(folder, place["sha"], sha)
            except GitError:
                continue
            if newer is None:
                continue
            manifest = self.features.manifest(slug, sha)[0]
            try:
                raw = self.local.read(slug, "review.json", place)
                if raw is not None:
                    manifest = mf.parse(raw.decode("utf-8-sig", "replace"), slug, not self.config.needs_godot())
            except (OSError, mf.ManifestError):
                pass  # being saved, or broken: the published one stands
            return {"folder": folder, "uncommitted": len(place["uncommitted"]), "newer": newer,
                    "acceptanceTests": manifest["acceptanceTests"] if manifest else [],
                    "demoSlice": manifest["demoSlice"] if manifest else None}
        return None

    def _here_action(self, slug):
        """(here, sha, godot, a snapshot of the folder as it is now, the steps that import and build it).

        sha is what the folder must hold: the published commit, or with nothing published, the folder's own HEAD.
        here["published"] is the published commit or None.
        """
        row = self._ready_row(slug, press=True)
        if row:
            here, why = self._ready_here(row, self._local_feature(slug))
            sha, gone = None, f"the folder no longer has {self.config.local_prefix + slug} open: look again"
            if here is None:
                raise ApiError(409, why)
        else:
            sha, _ = self._remote_manifest(slug)
            here = self._here(slug, sha)
            gone = "no folder on this PC has the published commit: pull the branch instead"
            if here is None:
                raise ApiError(409, gone)
        folder = here["folder"]
        published = sha
        try:
            before = self.local.snapshot(folder)
            sha = sha or before["head"]
            # The scan behind _here can be a few seconds old.
            newer = self.local.newer(folder, before["head"], sha)
        except (GitError, OSError) as e:
            raise ApiError(409, f"the folder can't be read: {e}")
        if newer is None or before["branch"] != self.config.local_prefix + slug:
            raise ApiError(409, gone)
        here = {**here, "published": published, "newer": newer, "uncommitted": len(before["files"])}
        if self.games.running(slug):
            raise ApiError(409, "game running: close the game first")
        godot = self._godot()
        values = self._values(slug, godot, folder)
        build = self.config.command("build", values)
        # Import and build finish in seconds when nothing changed, and are the only sure sign that it is built.
        return here, sha, godot, before, [*(self.config.command("prepare", values) or []), *([build] if build else [])]

    def run_here(self, slug, suite):
        self._check_slug(slug)
        with self._lock(slug):
            here, sha, godot, before, steps = self._here_action(slug)
            folder = here["folder"]
            names = here["acceptanceTests"] if suite == "acceptance" else []
            if suite not in ("acceptance", "quick", "full"):
                raise ApiError(400, "unknown suite")
            if suite == "acceptance" and not names:
                raise ApiError(409, "the feature's review.json names no acceptance tests")
            cmd = self.config.command("tests.named" if names else f"tests.{suite}",
                                      self._values(slug, godot, folder, tests=",".join(names)))
            if not cmd:
                raise ApiError(409, f"no command configured for {suite}")
            started = []

            def check():
                why = self.local.differs(folder, before)
                if why:
                    raise ApiError(409, why)

            def clear_old():
                started.append(True)
                clear_results(folder, names)

            def done(job):
                if started:  # when the check or the build failed, no test ran, so the last result stands
                    results = dict(self.state.branch(slug).get("hereResults") or {})
                    # sha is what was tested, and published the version it was run for, if any. Anything more than that
                    # version is counted, so the result is never taken for a test of exactly what was published.
                    results[suite] = {"passed": job.state == "passed", "state": job.state, "sha": before["head"],
                                      "published": here["published"], "newer": here["newer"], "uncommitted": here["uncommitted"],
                                      "at": job.finished, "tests": collect_results(folder, names, list(job.lines)),
                                      "folder": folder, "version": self._version(slug, before, folder),
                                      "changed": self.local.differs(folder, before)}  # an agent worked there during the run
                    self.state.update(slug, hereResults=results)

            return self._start(slug, "here-tests", [*steps, check, clear_old, cmd], done, godot, sha, path=folder).snapshot()

    def play_here(self, slug, mode):
        self._check_slug(slug)
        with self._lock(slug):
            here, sha, godot, before, steps = self._here_action(slug)
            folder, demo = here["folder"], here["demoSlice"]
            if mode not in ("demo", "start"):
                raise ApiError(400, "unknown play mode")
            if mode == "demo" and not demo:
                raise ApiError(409, "the feature's review.json has no demo slice")
            extra = {"room": demo["room"], "entry": demo["entry"]} if mode == "demo" else {}
            cmd = self.config.command("playDemo" if mode == "demo" else "play", self._values(slug, godot, folder, **extra))
            if not cmd:
                raise ApiError(409, "no play command configured")

            def launch():
                # Files saved meanwhile are fine to play. A switch to another branch, or back to older work, is not.
                now = self.local.snapshot(folder)
                if now["branch"] != before["branch"] or self.local.newer(folder, now["head"], sha) is None:
                    raise ApiError(409, "the folder no longer holds the published commit" if here["published"]
                                   else "the folder is no longer on the branch and commit it had at the press")
                if self.games.running(slug):
                    raise ApiError(409, "the game is already running")
                log = os.path.join(self.config.state_dir, "logs", f"{slug}-game.log")
                self.games.start(slug, cmd, folder, self._env(godot), log)
                return "Started the game"

            return self._start(slug, "here-play", [*steps, launch], lambda job: None, godot, sha, path=folder).snapshot()

    def mark(self, slug, playtested, approved):
        self._check_slug(slug)
        with self._lock(slug):
            if not (self.remote and self._pulled(slug, self.state.branch(slug))):
                return self._folder_mark(slug, playtested, approved)
            playtested = bool(playtested) or bool(approved)
            return self._marked(self.state.update(slug, playtested=playtested, approved=bool(approved)))

    def take_back(self, slug):
        """Takes back the folder's "Looks good" and nothing else: a pulled copy's own marks stay as they are."""
        self._check_slug(slug)
        with self._lock(slug):
            entry = self.state.branch(slug)
            pulled = bool(self.remote and self._pulled(slug, entry))
            if not pulled:
                folder, why = self._notes_place(slug, press=True)
                if not folder:
                    raise ApiError(409, why)
            kept = entry.get("folderMark")
            if kept:
                entry = self.state.update(slug, folderMark={**kept, "approved": False})
            if pulled:
                return {"playtested": False, "approved": False, **self._marked(entry)}
            return {"playtested": self._folder_marks(slug)[1], "approved": False, "folder": folder}

    @staticmethod
    def _marked(entry):
        """The branch's entry as the mark answer always gave it: nothing the dashboard keeps for the folder."""
        out = {k: v for k, v in entry.items() if k not in ("folderMark", "folderNotes", "lastNote")}
        if out.get("hereResults"):
            out["hereResults"] = {suite: {k: v for k, v in r.items() if k != "version"} for suite, r in out["hereResults"].items()}
        return out

    def commit(self, slug, message):
        self._need_remote()
        self._check_slug(slug)
        with self._lock(slug):
            return self._commit(slug, message)

    def _commit(self, slug, message):
        self._require_pulled(slug)
        message = (message or "").strip()
        if not message or len(message) > 500:
            raise ApiError(400, "write a commit message of up to 500 characters")
        path = self._worktree(slug)
        if not self.git.uncommitted(path):
            raise ApiError(409, "nothing to commit")
        if self.runner.busy_with(slug):
            raise ApiError(409, "busy", job=self.runner.busy_with(slug).id)
        self.git.commit_all(path, message)
        return {"committed": True}

    def throw_away(self, slug, confirm):
        self._need_remote()
        self._check_slug(slug)
        with self._lock(slug):
            return self._throw_away(slug, confirm)

    def _throw_away(self, slug, confirm):
        self._require_pulled(slug)
        if confirm is not True:
            raise ApiError(400, "confirm to throw away uncommitted changes")
        if self.runner.busy_with(slug) or self.games.running(slug):
            raise ApiError(409, "busy: wait for the job or close the game")
        self.git.throw_away(self._worktree(slug))
        return {"thrownAway": True}

    def notes(self, slug, text, retry=False):
        self._check_slug(slug)
        with self._lock(slug):
            if not (self.remote and self._pulled(slug, self.state.branch(slug))):
                return self._folder_notes(slug, text)
            return self._notes(slug, text, retry)

    def _notes(self, slug, text, retry):
        st = self._require_pulled(slug)
        if self.git.remote_branches().get(slug) is None:
            raise ApiError(409, "the branch is gone from the remote")
        path = self._worktree(slug)
        if self.runner.busy_with(slug):
            raise ApiError(409, "busy", job=self.runner.busy_with(slug).id)
        self._require_clean(path)
        old_head = self.git.head(path)
        if not retry:
            text = (text or "").strip()
            if not text or len(text) > MAX_NOTE:
                raise ApiError(400, f"write a note of up to {MAX_NOTE} characters")
            rel = f"docs/features/{slug}/playtest-notes.md"
            full = os.path.join(path, *rel.split("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            new_file = not os.path.isfile(full)
            with open(full, "a", encoding="utf-8", newline="\n") as f:
                if new_file:
                    f.write(f"# Playtest notes: {slug}\n")
                f.write(f"\n## {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n{text}\n")
            self.git.commit_file(path, rel, f"Playtest notes: {slug}")
        ok, err = self.git.push(path, slug)
        if not ok and self.git.rebase_onto_remote(path, slug):
            ok, err = self.git.push(path, slug)
        if not ok:
            self.state.update(slug, notesError=err or "push rejected")
            return {"sent": False, "error": err or "push rejected"}
        new_head = self.git.head(path)
        changes = {"pulledSha": new_head, "notesError": None}
        # Results carry forward only when nothing but the notes file changed since that build or run.
        notes_file = f"docs/features/{slug}/playtest-notes.md"

        def notes_only(sha):
            files = self.git.changed_files(path, sha, new_head) if sha else None
            return files is not None and all(f == notes_file for f in files if f)

        if notes_only(st.get("builtSha")):
            changes["builtSha"] = new_head
        else:
            changes["builtSha"] = None
        results = dict(st.get("results") or {})
        for result in results.values():
            if notes_only(result.get("sha")):
                result["sha"] = new_head
        changes["results"] = results
        self.state.update(slug, **changes)
        return {"sent": True}

    def discard(self, slug, force=False):
        self._need_remote()
        self._check_slug(slug)
        with self._lock(slug):
            return self._discard(slug, force)

    def _discard(self, slug, force):
        path = self._worktree(slug)
        if self.games.running(slug):
            raise ApiError(409, "game running: close the game first")
        if self.runner.busy_with(slug):
            raise ApiError(409, "busy", job=self.runner.busy_with(slug).id)
        if os.path.isdir(path):
            self._require_clean(path)
            unsent = self.git.unpushed(path)
        else:
            unsent = []
        unsent = unsent or self.git.unpushed_branch(slug)
        if unsent and force is not True:
            raise ApiError(409, "unsent commits", commits=unsent)
        self.git.remove_worktree(slug, path)
        st = self.state.branch(slug)
        # None of these come from the copy being removed.
        kept = {k: st[k] for k in ("mainResult", "hereResults", "folderNotes", "lastNote", "folderMark") if st.get(k)}
        self.state.forget(slug)
        if kept:
            self.state.update(slug, **kept)
        return {"discarded": True}

    def delete_remote(self, slug, confirm):
        self._need_remote()
        self._check_slug(slug)
        if confirm != slug:
            raise ApiError(400, "type the branch name to confirm")
        if self.git.remote_branches().get(slug) is None:
            raise ApiError(404, "no such review branch")
        self.git.delete_remote(slug)
        return {"deleted": True}

    def clean_up(self, slug, confirm, seen_sha=None):
        """For a branch already merged into main: removes the local copy, then deletes the branch on the remote.

        It fetches first, so a push made since the last poll is seen, and the delete only goes through if the
        remote branch is still at the commit that was checked (and that the page showed, when it sends one).
        """
        self._need_remote()
        self._check_slug(slug)
        if confirm != slug:
            raise ApiError(400, "type the branch name to confirm")
        with self._lock(slug):
            self.refresh()
            if self.fetch_error:
                raise ApiError(502, "could not check the remote: " + self.fetch_error)
            sha = self.git.remote_branches().get(slug)
            if sha is None:
                raise ApiError(404, "no such review branch")
            if seen_sha and seen_sha != sha:
                raise ApiError(409, "the branch has moved since the page showed it; look again before cleaning up")
            if not merged(self.git.ahead_behind(slug)):
                raise ApiError(409, "the branch has commits that are not on main yet")
            self._discard(slug, False)
            self.git.delete_remote(slug, sha)
        return {"cleanedUp": True}

    def cancel(self):
        job = self.runner.busy_with()
        if not job:
            raise ApiError(409, "no job is running")
        job.cancel()
        return {"cancelled": job.id}

    def job(self, since=0):
        job = self.runner.current
        return job.snapshot(since) if job else None


def merged(sync):
    """A review branch whose every commit is already on main. Squash merges are not detected."""
    return bool(sync) and sync.get("ahead") == 0


def parse_test_list(text):
    """Reads `tools/Integ -- list` into [{name, kind, suites, description}], in the order listed."""
    tests, started = [], False
    for line in text.splitlines():
        if line.strip() == "Integ tests:":
            started = True
            continue
        match = TEST_ROW.match(line) if started else None
        if not match or not mf.valid_test_name(match.group(1)):
            continue
        kind = match.group(2)
        rest = line[match.end():]
        tags_at = KIND_WIDTH - len(kind) + 1
        suites = rest[tags_at:tags_at + TAGS_WIDTH].split()
        description = rest[tags_at + TAGS_WIDTH:].strip()
        if not all(SUITE_TAG.match(t) for t in suites):
            # Column widths changed: fall back to leading tag-like words.
            words = rest.split()
            suites = []
            while words and SUITE_TAG.match(words[0]) and (words[0] in ("quick", "full", "legacy") or "-" in words[0]):
                suites.append(words.pop(0))
            description = " ".join(words)
        tests.append({"name": match.group(1), "kind": kind, "suites": suites[:6], "description": description[:300]})
    return tests


def saved_tests(saved):
    """Saved test lists from before this format hold plain names. Both come back as rows."""
    rows = []
    for item in saved or []:
        if isinstance(item, str) and mf.valid_test_name(item):
            rows.append({"name": item, "kind": "", "suites": [], "description": ""})
        elif isinstance(item, dict) and mf.valid_test_name(item.get("name")):
            rows.append({"name": item["name"], "kind": str(item.get("kind", ""))[:20],
                         "suites": [t for t in item.get("suites", []) if isinstance(t, str) and SUITE_TAG.match(t)][:6],
                         "description": str(item.get("description", ""))[:300]})
    return rows


def clear_results(folder, names):
    """A result left by an earlier run must not count for a test that never ran."""
    for name in names:
        try:
            os.remove(os.path.join(folder, "TestResults", "playtests", name, "result.json"))
        except FileNotFoundError:
            pass


def collect_results(worktree, names, lines):
    """One row per test: from result.json for scenarios, else from the CLI's PASS|FAIL summary line."""
    summary = {}
    for line in lines:
        match = SUMMARY_LINE.match(line)
        if match:
            summary[match.group(2)] = (match.group(1) == "PASS", match.group(3))
    rows = []
    for name in names or summary.keys():
        result_path = os.path.join(worktree, "TestResults", "playtests", name, "result.json")
        row = {"scenario": name, "passed": None, "ticks": None, "failures": []}
        try:
            with open(result_path, encoding="utf-8") as f:
                data = json.load(f)
            row["passed"] = data.get("status") == "finished" and data.get("passed") is True
            row["ticks"] = data.get("ticks") if isinstance(data.get("ticks"), int) else None
            row["failures"] = [str(x)[:500] for x in data.get("failures", [])][:20]
        except (OSError, ValueError):
            pass
        if name in summary:
            passed, detail = summary[name]
            row["passed"] = passed if row["passed"] is None else (row["passed"] and passed)
            if not passed and detail and detail not in row["failures"]:
                row["failures"].append(detail[:500])
        rows.append(row)
    return rows
