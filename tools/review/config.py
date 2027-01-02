"""Loads the project's review config and fills command placeholders."""
import json
import os
import re

from .gitops import repo_top
from .manifest import valid_slug

DEFAULTS = {
    "remote": "origin",
    "mainBranch": "main",
    "branchPrefix": "review/",
    "localPrefix": "feature/",
    "localFolders": ["."],
    "projectName": "this project",
    "projectKey": None,
    "statusStaleMinutes": 30,
    "pollSeconds": 180,
    "networkTimeoutSeconds": 60,
    "remoteUrl": "",
    "godotBin": "${GODOT_BIN}",
    "prepare": [],
    "build": [],
    "listTests": [],
    "tests": {},
    "play": [],
    "playDemo": [],
    "moreRoadmaps": [],
    "claudeCommand": None,
}


class Config:
    def __init__(self, root, data):
        self.root = os.path.abspath(root)
        merged = dict(DEFAULTS)
        merged.update(data)
        self.data = merged
        self.remote = merged["remote"]
        self.main_branch = merged["mainBranch"]
        self.main_named = "mainBranch" in data  # else main or master, whichever the repo has
        self.prefix = merged["branchPrefix"]
        # Folders whose unpublished features are listed. They are only ever read (see local.py).
        self.local_prefix = merged["localPrefix"]
        self.local_folders = [os.path.normpath(os.path.join(self.root, f)) for f in merged["localFolders"]]
        self.project_name = str(merged["projectName"])
        self.named = bool(data.get("projectName"))  # else a list of several calls it after its folder
        # Its name in the work database. Without one, nothing is reported.
        self.project_key = merged["projectKey"]
        if self.project_key is not None and not valid_slug(self.project_key):
            raise ValueError("projectKey must be lower-case letters, digits and hyphens")
        # Roadmaps kept in other folders, as (file, the address put in front of its epics' pages).
        more = merged["moreRoadmaps"]
        if not isinstance(more, list) or not all(
                isinstance(m, dict) and isinstance(m.get("path"), str) and m["path"].strip()
                and isinstance(m.get("pages"), str) and re.match(r"https?://[^\s]+$", m["pages"]) for m in more):
            raise ValueError('moreRoadmaps must be a list of {"path": "a roadmap.json", "pages": "an http(s) address"}')
        self.more_roadmaps = [(os.path.normpath(os.path.join(self.root, m["path"])), m["pages"]) for m in more]
        # The program that lists Claude's sessions. None finds the desktop app's, [] turns reading off.
        command = merged["claudeCommand"]
        if command is not None and not (isinstance(command, list) and all(isinstance(a, str) and a for a in command)):
            raise ValueError('claudeCommand must be a list such as ["C:/path/claude.exe"]')
        self.claude_command = command
        # Work this much newer than its last status update is marked as possibly out of date.
        self.stale_minutes = float(merged["statusStaleMinutes"])
        self.poll_seconds = float(merged["pollSeconds"])
        self.network_timeout = float(merged["networkTimeoutSeconds"])
        # The dashboard's own home beside the main clone: its review clone, the branch folders and its state.
        # Nothing it does changes the main clone, so a session working there is never affected.
        self.review_home = os.path.normpath(os.path.join(self.root, merged.get("reviewHome") or default_home(self.root, data)))
        self.clone_dir = os.path.join(self.review_home, "repo")
        self.worktree_root = os.path.join(self.review_home, "branches")
        self.state_dir = os.path.join(self.review_home, "state")
        home, main = os.path.normcase(self.review_home), os.path.normcase(self.root)
        if home == main or home.startswith(main + os.sep):
            raise ValueError("reviewHome must be outside the main clone, for example ../ShootScroll-review")

    @classmethod
    def load(cls, root, path):
        full = path if os.path.isabs(path) else os.path.join(root, path)
        with open(full, encoding="utf-8") as f:
            return cls(root, json.load(f))

    def worktree_path(self, slug):
        path = os.path.normpath(os.path.join(self.worktree_root, slug))
        if os.path.dirname(path) != self.worktree_root:
            raise ValueError(f"worktree path escapes the worktree folder: {path}")
        return path

    def remote_url(self):
        """The URL the review clone is made from: remoteUrl in the config, else the main clone's remote URL (read only)."""
        if self.data.get("remoteUrl"):
            return self.data["remoteUrl"]
        return remote_address(self.root, self.remote)

    def resolve_godot(self):
        """GODOT_BIN from the environment, else <GODOT_BIN> in the main repo's .runsettings, as the integ CLI does."""
        configured = self.data.get("godotBin") or ""
        if configured != "${GODOT_BIN}":
            path = configured
        else:
            path = os.environ.get("GODOT_BIN", "")
            if not path:
                runsettings = os.path.join(self.root, ".runsettings")
                try:
                    with open(runsettings, encoding="utf-8") as f:
                        match = re.search(r"<GODOT_BIN>\s*(.*?)\s*</GODOT_BIN>", f.read())
                    path = match.group(1) if match else ""
                except OSError:
                    path = ""
        if not path or not os.path.isfile(path):
            return None
        return path

    def needs_godot(self):
        """Whether anything this project runs is Godot's: its commands name it, or its folder holds a Godot project."""
        commands = [self.data.get(k) for k in ("prepare", "build", "listTests", "play", "playDemo")]
        commands += list((self.data.get("tests") or {}).values())
        return "{godot}" in json.dumps(commands) or os.path.isfile(os.path.join(self.root, "project.godot"))

    def command_names(self):
        """The commands its settings give, for the page."""
        tests = [f"tests.{k}" for k, v in (self.data.get("tests") or {}).items() if v]
        return [k for k in ("prepare", "build", "listTests") if self.data.get(k)] + tests + [k for k in ("play", "playDemo") if self.data.get(k)]

    def command(self, name, values):
        """A configured command with its placeholders filled, or None when the config has none."""
        if name.startswith("tests."):
            template = self.data["tests"].get(name.split(".", 1)[1])
        else:
            template = self.data.get(name)
        if not template:
            return None
        if template and isinstance(template[0], list):
            return [fill(t, values) for t in template]
        return fill(template, values)


def default_home(root, data):
    """Beside the project's repo, named after its folder. ShootScroll keeps the folder it has always had."""
    name = "ShootScroll" if data.get("projectKey") == "shootscroll" else os.path.basename(root)
    return os.path.join(os.path.dirname(repo_top(root) or root), f"{name}-review")


def remote_address(root, remote):
    """A remote's URL as the clone's git config has it, or None. It may hold a token."""
    text = read_text(_git_config_path(root))
    if text is None:
        return None
    section = re.search(r'\[remote "' + re.escape(remote) + r'"\](.*?)(?=^\s*\[|\Z)', text, re.S | re.M)
    match = re.search(r'^\s*url\s*=\s*"?([^"\r\n]+?)"?\s*$', section.group(1), re.M) if section else None
    return match.group(1) if match else None


def _git_config_path(root):
    """A clone's git config, read as a file. Handles a folder that is itself a worktree."""
    dot_git = os.path.join(root, ".git")
    if os.path.isdir(dot_git):
        return os.path.join(dot_git, "config")
    text = read_text(dot_git)
    match = re.match(r"\s*gitdir:\s*(.+?)\s*$", text or "")
    if not match:
        return None
    gitdir = os.path.normpath(os.path.join(root, match.group(1)))
    common = read_text(os.path.join(gitdir, "commondir"))
    if common:
        gitdir = os.path.normpath(os.path.join(gitdir, common.strip()))
    return os.path.join(gitdir, "config")


def fill(template, values):
    out = []
    for arg in template:
        for key, value in values.items():
            arg = arg.replace("{" + key + "}", value)
        out.append(arg)
    return out


def read_text(path):
    if not path:
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None
