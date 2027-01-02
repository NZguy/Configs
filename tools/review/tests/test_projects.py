"""Tests for several projects in one dashboard. Throwaway folders only, never the real work database.

The fixtures set AGENT_WORK_HOME to a folder of their own, and DASHBOARD_HOME is already a folder that is not there
(see __init__.py).
"""
import os
import shutil
import tempfile
import unittest

from . import test_review as base
from .test_review import git, remove_read_only, setUpModule  # noqa: F401
from review import gitops
from review.config import Config
from review.gitops import FolderGit, GitError


def write(folder, rel, text):
    full = os.path.join(folder, *rel.split("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return full


def temp(test):
    folder = tempfile.mkdtemp(prefix="projects-test-")
    test.addCleanup(shutil.rmtree, folder, onerror=remove_read_only)
    return folder


def repo(folder, branch="main", files=None, commit=True):
    """A repo of its own with no remote."""
    os.makedirs(folder, exist_ok=True)
    git(folder, "init", "-q", "-b", branch)
    for rel, text in (files or {"README.md": "game\n"}).items():
        write(folder, rel, text)
    if commit:
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", "base")
    return folder


def state_of(folder):
    """Everything a git command could have changed: refs, worktrees, HEAD, status and settings."""
    with open(os.path.join(folder, ".git", "config"), encoding="utf-8") as f:
        settings = f.read()
    return (git(folder, "for-each-ref"), git(folder, "worktree", "list", "--porcelain"),
            git(folder, "status", "--porcelain", "--untracked-files=all"), git(folder, "symbolic-ref", "HEAD"), settings)


class FolderGitTests(unittest.TestCase):
    def test_reads_the_projects_own_branches_and_refuses_everything_else(self):
        folder = repo(os.path.join(temp(self), "game"), "master",
                      {"docs/roadmap.json": "{}", "docs/features/one/acceptance.html": "<h1>One</h1>"})
        git(folder, "branch", "review/one")
        config = Config(folder, {})
        config.main_branch = gitops.find_main(folder)
        self.assertEqual(config.main_branch, "master")
        reader = FolderGit(config)
        before = state_of(folder)
        self.assertTrue(reader.ready())
        sha = git(folder, "rev-parse", "HEAD")
        self.assertEqual(reader.main_sha(), sha)
        self.assertEqual((reader.remote_branches(), reader.feature_branches()), ({}, {}))
        self.assertEqual(reader.main_features(), {"one"})
        self.assertEqual(reader.show(sha, "docs/roadmap.json"), b"{}")
        self.assertEqual(reader.uncommitted(folder), [])
        tree = os.path.join(os.path.dirname(folder), "tree")
        for refused in (lambda: reader.clone(), lambda: reader.fetch(), lambda: reader.commit_all(folder, "x"),
                        lambda: reader.throw_away(folder), lambda: reader.add_worktree("one", tree),
                        lambda: reader.checkout_main(tree, sha), lambda: reader.commit_file(folder, "README.md", "x"),
                        lambda: reader.delete_remote("one")):
            with self.assertRaises(GitError):
                refused()
        # These ask and do not check, so they are refused rather than run.
        for refused in (lambda: reader.remove_worktree("one", tree), lambda: reader.push(folder, "one"),
                        lambda: reader.rebase_onto_remote(folder, "one")):
            with self.assertRaises(GitError):
                refused()
        self.assertEqual(state_of(folder), before)
        self.assertFalse(os.path.exists(tree))

    def test_which_branch_is_main(self):
        top = temp(self)
        self.assertEqual(gitops.find_main(repo(os.path.join(top, "a"), "main")), "main")
        self.assertEqual(gitops.find_main(repo(os.path.join(top, "b"), "master")), "master")
        other = repo(os.path.join(top, "c"), "trunk")
        self.assertIsNone(gitops.find_main(other))
        self.assertTrue(gitops.has_commits(other))
        self.assertIsNone(gitops.find_main(top))  # no repo at all

    def test_a_repo_with_no_commit(self):
        folder = repo(os.path.join(temp(self), "new"), commit=False)
        config = Config(folder, {})
        reader = FolderGit(config)
        self.assertTrue(reader.ready())
        self.assertFalse(gitops.has_commits(folder))
        self.assertIsNone(reader.main_sha())
        self.assertEqual(reader.main_features(), set())

    def test_a_project_that_is_a_subfolder_of_its_repo(self):
        top = repo(os.path.join(temp(self), "many"), files={"games/one/docs/features/a/acceptance.html": "<h1>A</h1>",
                                                           "docs/features/b/acceptance.html": "<h1>B</h1>"})
        folder = os.path.join(top, "games", "one")
        reader = FolderGit(Config(folder, {}))
        self.assertTrue(reader.ready())
        self.assertEqual(reader.main_features(), {"a"})
        self.assertEqual(reader.show(reader.main_sha(), "docs/features/a/acceptance.html"), b"<h1>A</h1>")
        self.assertEqual(reader.own_files(reader.main_sha()), set())


if __name__ == "__main__":
    unittest.main()
