"""Git commands for the review dashboard. Every call goes through one lock, so the poller and jobs never clash on refs.

Nothing here checks out, resets, commits or cleans in the main checkout: it only fetches there and adds or removes
worktrees under the configured worktree folder.
"""
import os
import shutil
import subprocess
import threading


class GitError(RuntimeError):
    pass


# The only git commands that may run in a folder of the user's own. None of them changes anything.
READ_COMMANDS = {"for-each-ref", "status", "log", "rev-list", "show", "rev-parse", "ls-tree", "diff-tree"}
# Settings that stop git from starting other programs. An empty core.fsmonitor turns it off: before git 2.36, "false"
# would be run as a program. An empty LFS process also turns off LFS's own clean command.
NO_PROGRAMS = ["-c", "core.fsmonitor=", "-c", "log.showSignature=false", "-c", "filter.lfs.process=",
               "-c", "filter.lfs.required=false"]
MAINS = ("main", "master")


def repo_top(folder):
    """The folder at or above this one that holds .git, or None. Only looks, and runs nothing."""
    path = os.path.abspath(folder)
    while True:
        if os.path.exists(os.path.join(path, ".git")):
            return path
        up = os.path.dirname(path)
        if up == path:
            return None
        path = up


def read_git(folder, args, check=True, binary=False, top=None):
    """Runs a reading git command in the user's own folder, without the locks that could disturb work there.

    Returns its output, or None when it failed and check is off. top: the repo's folder, when folder is inside it.
    """
    if args[0] not in READ_COMMANDS and args[:2] != ["worktree", "list"]:
        raise GitError(f"git {args[0]} is not allowed in a local folder")
    env = {k: v for k, v in os.environ.items()
           if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_CEILING_DIRECTORIES"] = os.path.dirname(os.path.abspath(top or folder))
    try:
        proc = subprocess.run(["git", *NO_PROGRAMS, *args], cwd=folder, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise GitError(f"git {args[0]} did not run: {e}")
    if proc.returncode != 0:
        if check:
            raise GitError(proc.stderr.decode("utf-8", "replace").strip() or f"git {args[0]} failed")
        return None
    return proc.stdout if binary else proc.stdout.decode("utf-8", "replace")


def folder_prefix(folder):
    """The folder's place inside its repo, such as "games/one/", or "" for the repo's own folder."""
    top = repo_top(folder)
    if top is None or norm(top) == norm(folder):
        return ""
    return (read_git(folder, ["rev-parse", "--show-prefix"], check=False, top=top) or "").strip()


def find_main(folder, remote="origin"):
    """main or master, whichever the repo in this folder has, or None."""
    top = repo_top(folder)
    if top is None:
        return None
    for name in MAINS:
        for ref in (f"refs/heads/{name}", f"refs/remotes/{remote}/{name}"):
            if read_git(folder, ["rev-parse", "--verify", "--quiet", ref], check=False, top=top) is not None:
                return name
    return None


def has_commits(folder):
    return bool((read_git(folder, ["rev-list", "-n", "1", "--all"], check=False, top=repo_top(folder)) or "").strip())


class Git:
    def __init__(self, config):
        self.config = config
        self.lock = threading.RLock()
        self._reachable = {}
        self._merge_times = {}

    def _env(self):
        env = dict(os.environ)
        # Never let an inherited setting or a search up the folders point git at another repo, such as the main clone.
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"):
            env.pop(key, None)
        env["GIT_CEILING_DIRECTORIES"] = os.pathsep.join([self.config.review_home, self.config.worktree_root])
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GCM_INTERACTIVE"] = "never"
        return env

    def run(self, args, cwd=None, network=False, check=True, binary=False, write=False):
        """Runs git. Writes (refs, worktrees, commits, pushes) hold the lock; reads don't wait for it."""
        if write:
            with self.lock:
                return self._run(args, cwd, network, check, binary)
        return self._run(args, cwd, network, check, binary)

    def _run(self, args, cwd, network, check, binary):
        try:
            proc = subprocess.run(
                ["git", *args], cwd=cwd or self.config.clone_dir, env=self._env(),
                stdin=subprocess.DEVNULL, capture_output=True,
                timeout=self.config.network_timeout if network else 120)
        except subprocess.TimeoutExpired:
            raise GitError(f"git {args[0]} timed out")
        out = proc.stdout if binary else proc.stdout.decode("utf-8", "replace")
        if check and proc.returncode != 0:
            raise GitError(proc.stderr.decode("utf-8", "replace").strip() or f"git {args[0]} failed")
        return out if check else (proc.returncode, out, proc.stderr.decode("utf-8", "replace"))

    # The review clone

    def ready(self):
        if not os.path.isdir(os.path.join(self.config.clone_dir, ".git")):
            return False
        code, out, _ = self._run(["rev-parse", "--show-toplevel"], self.config.clone_dir, False, False, False)
        return code == 0 and os.path.normcase(os.path.normpath(out.strip())) == \
            os.path.normcase(os.path.normpath(self.config.clone_dir))

    def clone(self):
        url = self.config.remote_url()
        if not url:
            raise GitError("no remote URL: set remoteUrl in tools/review.config.json")
        if os.path.exists(self.config.clone_dir) and os.listdir(self.config.clone_dir):
            raise GitError(f"{self.config.clone_dir} already exists and is not empty. Move it away and set up again.")
        os.makedirs(self.config.review_home, exist_ok=True)
        # Clone next to the final folder and rename it only when the clone finished, so an interrupted clone
        # never looks like a working review clone.
        partial = self.config.clone_dir + ".partial"
        if os.path.exists(partial):
            shutil.rmtree(partial)
        with self.lock:
            try:
                proc = subprocess.run(["git", "clone", "--origin", self.config.remote, url, partial],
                                      cwd=self.config.review_home, env=self._env(), stdin=subprocess.DEVNULL,
                                      capture_output=True, timeout=max(self.config.network_timeout, 600))
            except subprocess.TimeoutExpired:
                shutil.rmtree(partial, ignore_errors=True)
                raise GitError("git clone timed out")
            if proc.returncode != 0:
                shutil.rmtree(partial, ignore_errors=True)
                raise GitError(proc.stderr.decode("utf-8", "replace").strip() or "git clone failed")
            if os.path.isdir(self.config.clone_dir):
                os.rmdir(self.config.clone_dir)
            os.replace(partial, self.config.clone_dir)
        return f"Cloned {url} into {self.config.clone_dir}"

    # Remote review branches

    def fetch(self):
        c = self.config
        self.run(["fetch", "--prune", c.remote,
                  f"+refs/heads/{c.prefix}*:refs/remotes/{c.remote}/{c.prefix}*",
                  f"+refs/heads/{c.local_prefix}*:refs/remotes/{c.remote}/{c.local_prefix}*",
                  f"+refs/heads/{c.main_branch}:refs/remotes/{c.remote}/{c.main_branch}"], network=True, write=True)

    def remote_branches(self):
        """{slug: sha} for every fetched review branch."""
        c = self.config
        base = f"refs/remotes/{c.remote}/{c.prefix}"
        out = self.run(["for-each-ref", "--format=%(refname) %(objectname)", base])
        branches = {}
        for line in out.splitlines():
            ref, _, sha = line.partition(" ")
            if ref.startswith(base):
                branches[ref[len(base):]] = sha
        return branches

    def feature_branches(self):
        """{name: (sha, commit time, subject)} for every fetched feature branch: work that may not be published yet."""
        base = f"refs/remotes/{self.config.remote}/{self.config.local_prefix}"
        out = self.run(["for-each-ref", "--format=%(refname)%00%(objectname)%00%(committerdate:unix)%00%(subject)", base])
        branches = {}
        for line in out.split("\n"):
            if line.startswith(base):
                ref, sha, at, subject = line.split("\0", 3)
                branches[ref[len(base):]] = (sha, int(at), subject)
        return branches

    def own_files(self, sha):
        """Every file changed by the commits that main lacks. Merges, such as main merged into the branch, don't count."""
        out = self.run(["log", "--no-merges", "--name-only", "--format=", "-z", sha, "--not", self.main_ref()])
        return {f.strip("\n") for f in out.split("\0")} - {""}

    def own_time(self, sha):
        """When the newest of those commits was made, or None if there are only merges."""
        out = self.run(["log", "-1", "--no-merges", "--format=%ct", sha, "--not", self.main_ref()]).strip()
        return int(out) if out else None

    def commit_time(self, sha):
        return int(self.run(["log", "-1", "--format=%ct", sha]))

    def main_ref(self):
        return f"refs/remotes/{self.config.remote}/{self.config.main_branch}"

    def reachable(self, rev):
        """Every commit that rev contains, or an empty set if the clone doesn't have it. Kept by commit, which never changes."""
        code, out, _ = self.run(["rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"], check=False)
        if code != 0:
            return frozenset()
        sha = out.strip()
        if sha not in self._reachable:
            self._reachable[sha] = frozenset(self.run(["rev-list", sha]).split())
        return self._reachable[sha]

    def main_sha(self):
        code, out, _ = self.run(["rev-parse", "--verify", "--quiet", self.main_ref()], check=False)
        return out.strip() if code == 0 else None

    def main_features(self):
        """The names of the feature folders on main."""
        code, out, _ = self.run(["ls-tree", "-d", "--name-only", self.main_ref(), "docs/features/"], check=False)
        return {line.rsplit("/", 1)[-1] for line in out.splitlines()} if code == 0 else set()

    def feature_files(self, rev):
        """{feature folder: [files directly in it]} at a commit."""
        code, out, _ = self.run(["ls-tree", "-r", "-z", "--name-only", rev, "docs/features/"], check=False)
        found = {}
        for path in out.split("\0") if code == 0 else []:
            parts = path.split("/")
            if len(parts) == 4:
                found.setdefault(parts[2], []).append(parts[3])
        return found

    def landed(self, rev, path):
        """The date, on this PC's clock, a file first reached this branch: its merge commit's date if it came with a merge."""
        code, out, _ = self.run(["log", "--first-parent", "--reverse", "--format=%cd", "--date=format-local:%Y-%m-%d", rev, "--", path], check=False)
        return out.split()[0] if code == 0 and out.strip() else None

    def merge_times(self, rev, folder):
        """When a feature reached this branch: when its page first did, then each later change to its status, in seconds."""
        if (rev, folder) not in self._merge_times:
            def times(name):
                code, out, _ = self.run(["log", "--first-parent", "--reverse", "--format=%ct", rev, "--", f"{folder}/{name}"], check=False)
                return [int(t) for t in out.split()] if code == 0 else []
            first = times("acceptance.html")[:1]
            if not first:
                return []
            self._merge_times[(rev, folder)] = first + [t for t in times("progress.json") if t > first[0]]
        return self._merge_times[(rev, folder)]

    def checkout_main(self, path, sha):
        """Puts the dashboard's own copy of main at a commit, without a branch. Refuses if files in it were changed.

        New files don't count: Godot can add some, and git itself refuses to overwrite one.
        """
        with self.lock:
            if os.path.isdir(path):
                out = self.run(["status", "--porcelain", "--untracked-files=no"], cwd=path)
                changed = [line[3:] for line in out.splitlines()]
                if changed:
                    raise GitError(f"files were changed in {path}: {', '.join(changed[:10])}. Undo or move them first.")
                self.run(["checkout", "--detach", sha], cwd=path, write=True)
            else:
                self.run(["worktree", "prune"], check=False, write=True)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                self.run(["worktree", "add", "--detach", path, sha], write=True)

    def remote_ref(self, slug):
        return f"refs/remotes/{self.config.remote}/{self.config.prefix}{slug}"

    def show(self, rev, path):
        code, out, _ = self.run(["show", f"{rev}:{path}"], check=False, binary=True)
        return out if code == 0 else None

    def commits(self, ref, limit=20):
        """The latest commits on a branch that main lacks."""
        code, out, _ = self.run(["log", f"--max-count={limit}", "--format=%h%x09%an%x09%ad%x09%s", "--date=short",
                                 ref, "--not", self.main_ref()], check=False)
        if code != 0:
            out = ""
        rows = []
        for line in out.splitlines():
            parts = line.split("\t", 3)
            if len(parts) == 4:
                rows.append({"sha": parts[0], "author": parts[1], "date": parts[2], "subject": parts[3]})
        return rows

    def ahead_behind(self, slug):
        c = self.config
        code, out, _ = self.run(["rev-list", "--left-right", "--count",
                                 f"refs/remotes/{c.remote}/{c.main_branch}...{self.remote_ref(slug)}"], check=False)
        if code != 0:
            return None
        behind, ahead = out.split()
        return {"ahead": int(ahead), "behind": int(behind)}

    # Worktrees

    def worktrees(self):
        """{normalised path: branch ref} from git worktree list."""
        out = self.run(["worktree", "list", "--porcelain"])
        result, path = {}, None
        for line in out.splitlines():
            if line.startswith("worktree "):
                path = norm(line[len("worktree "):])
                result[path] = None
            elif line.startswith("branch ") and path is not None:
                result[path] = line[len("branch "):]
        return result

    def checked_out_elsewhere(self, slug, our_path):
        ref = f"refs/heads/{self.config.prefix}{slug}"
        for path, branch in self.worktrees().items():
            if branch == ref and path != norm(our_path):
                return path
        return None

    def add_worktree(self, slug, path):
        """Adds the branch folder. An existing local review/<slug> branch is reused only if it has nothing unpushed."""
        branch = f"refs/heads/{self.config.prefix}{slug}"
        with self.lock:
            code, _, _ = self.run(["rev-parse", "--verify", "--quiet", branch], check=False)
            if code == 0:
                unpushed = self.run(["rev-list", branch, "--not", "--remotes"]).split()
                if unpushed:
                    raise GitError(f"the local branch {self.config.prefix}{slug} has {len(unpushed)} unpushed "
                                   f"commit(s). Push or delete it by hand first.")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            self.run(["worktree", "add", "-B", f"{self.config.prefix}{slug}", path, self.remote_ref(slug)], write=True)

    def head(self, path):
        return self.run(["rev-parse", "HEAD"], cwd=path).strip()

    def uncommitted(self, path):
        out = self.run(["status", "--porcelain", "--untracked-files=all"], cwd=path)
        return [line[3:] for line in out.splitlines() if line.strip()]

    def unpushed(self, path):
        """Commits in the worktree that no remote branch has. Discard would lose these."""
        out = self.run(["log", "--format=%h%x09%s", "HEAD", "--not", "--remotes"], cwd=path)
        return [dict(zip(("sha", "subject"), line.split("\t", 1))) for line in out.splitlines() if "\t" in line]

    def local_commits(self, path, slug):
        """Commits in the worktree that the remote branch does not have."""
        out = self.run(["log", "--format=%h%x09%s", "HEAD", "--not", self.remote_ref(slug)], cwd=path)
        return [dict(zip(("sha", "subject"), line.split("\t", 1))) for line in out.splitlines() if "\t" in line]

    def update_worktree(self, path, slug, pulled_sha):
        """Moves the worktree to the fetched branch, then re-applies commits made here since the last pull.

        Works after a force-push too. If a local commit no longer applies, the worktree goes back to where it was.
        """
        with self.lock:
            if self.uncommitted(path):
                raise GitError("the branch folder has uncommitted changes. Commit them or throw them away first.")
            before = self.head(path)
            remote = self.remote_ref(slug)
            if pulled_sha:
                # Commits made here: not in what was pulled, and not already on the new remote branch.
                local = self.run(["rev-list", "--reverse", "HEAD", "--not", pulled_sha, remote], cwd=path).split()
            else:
                local = self.run(["rev-list", "--reverse", "HEAD", "--not", "--remotes"], cwd=path).split()
                if local:
                    raise GitError(f"the branch folder has {len(local)} commit(s) that no remote has, and the "
                                   f"dashboard lost track of what it pulled. Nothing was changed. Push or move "
                                   f"them by hand in {path}.")
            self.run(["reset", "--hard", remote], cwd=path, write=True)
            for sha in local:
                code, _, err = self.run(["cherry-pick", "--allow-empty", sha], cwd=path, check=False, write=True)
                if code != 0:
                    self.run(["cherry-pick", "--abort"], cwd=path, check=False, write=True)
                    self.run(["reset", "--hard", before], cwd=path, write=True)
                    raise GitError(f"a local commit ({sha[:8]}) no longer applies to the updated branch. "
                                   f"Nothing was changed. Resolve it by hand in {path}. {err.strip()}")
            return len(local)

    def commit_all(self, path, message):
        self.run(["add", "-A"], cwd=path, write=True)
        self.run(["commit", "-m", message], cwd=path, write=True)

    def throw_away(self, path):
        self.run(["reset", "--hard", "HEAD"], cwd=path, write=True)
        self.run(["clean", "-fd"], cwd=path, write=True)

    def commit_file(self, path, relpath, message):
        self.run(["add", "--", relpath], cwd=path, write=True)
        self.run(["commit", "-m", message, "--", relpath], cwd=path, write=True)

    def push(self, path, slug):
        """Fast-forward push of the worktree's branch. Never forces."""
        c = self.config
        code, _, err = self.run(["push", c.remote, f"HEAD:refs/heads/{c.prefix}{slug}"], cwd=path,
                                network=True, check=False, write=True)
        return code == 0, err.strip()

    def rebase_onto_remote(self, path, slug):
        c = self.config
        self.run(["fetch", c.remote, f"+refs/heads/{c.prefix}{slug}:{self.remote_ref(slug)}"], network=True,
                 write=True)
        code, _, err = self.run(["rebase", self.remote_ref(slug)], cwd=path, check=False, write=True)
        if code != 0:
            self.run(["rebase", "--abort"], cwd=path, check=False, write=True)
            return False
        return True

    def changed_files(self, path, old, new):
        code, out, _ = self.run(["diff", "--name-only", old, new], cwd=path, check=False)
        return out.split("\n") if code == 0 and out.strip() else ([] if code == 0 else None)

    def unpushed_branch(self, slug):
        """Commits on the local review/<slug> branch that no remote has, whether or not its folder exists."""
        branch = f"refs/heads/{self.config.prefix}{slug}"
        code, _, _ = self.run(["rev-parse", "--verify", "--quiet", branch], check=False)
        if code != 0:
            return []
        out = self.run(["log", "--format=%h%x09%s", branch, "--not", "--remotes"])
        return [dict(zip(("sha", "subject"), line.split("\t", 1))) for line in out.splitlines() if "\t" in line]

    def remove_worktree(self, slug, path):
        if os.path.isdir(path):
            last = None
            for _ in range(3):
                code, _, err = self.run(["worktree", "remove", "--force", path], check=False, write=True)
                if code == 0:
                    break
                last = err
                threading.Event().wait(1)
            else:
                raise GitError(f"could not remove {path}: {last}")
        self.run(["worktree", "prune"], check=False, write=True)
        self.run(["branch", "-D", f"{self.config.prefix}{slug}"], check=False, write=True)

    def delete_remote(self, slug, expected_sha=None):
        """Deletes review/<slug> on the remote. With expected_sha, git refuses if the branch has moved since."""
        c = self.config
        ref = f"refs/heads/{c.prefix}{slug}"
        lease = [f"--force-with-lease={ref}:{expected_sha}"] if expected_sha else []
        self.run(["push", *lease, c.remote, f":{ref}"], network=True, write=True)
        self.run(["update-ref", "-d", self.remote_ref(slug)], check=False, write=True)


class FolderGit(Git):
    """Git for a project with no GitHub copy: reads the project's own repo, and can change nothing in it.

    The project's local branches stand where the review clone's fetched ones would. There are no review branches. Every
    command that is not a read is refused, whatever asked for it.
    """

    def __init__(self, config):
        super().__init__(config)
        self._prefix = None

    @property
    def prefix(self):
        if self._prefix is None:
            self._prefix = folder_prefix(self.config.root)
        return self._prefix

    def _run(self, args, cwd, network, check, binary):
        folder = cwd or self.config.root
        if network or not os.path.isdir(folder):
            raise GitError(f"git {args[0]} is not allowed in the project's own folder" if network
                           else f"{folder} is gone")
        out = read_git(folder, args, check=False, binary=binary, top=repo_top(folder))
        failed = out is None
        if check:
            if failed:
                raise GitError(f"git {args[0]} failed")
            return out
        return (1, b"" if binary else "", "") if failed else (0, out, "")

    def ready(self):
        if not os.path.isdir(self.config.root) or repo_top(self.config.root) is None:
            return False
        code, out, _ = self.run(["rev-parse", "--is-inside-work-tree"], check=False)
        return code == 0 and out.strip() == "true"

    def clone(self):
        raise GitError("this project has no GitHub copy")

    def main_ref(self):
        return f"refs/heads/{self.config.main_branch}"

    def remote_branches(self):
        return {}

    def feature_branches(self):
        return {}

    def show(self, rev, path):
        return super().show(rev, self.prefix + path)

    def own_files(self, sha):
        return {f[len(self.prefix):] for f in super().own_files(sha) if f.startswith(self.prefix)}


def norm(path):
    return os.path.normcase(os.path.normpath(path))
