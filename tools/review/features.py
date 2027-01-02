"""Finds every feature on this PC, on GitHub and on main, and joins them into one row each, with one status.

The Builds and Roadmap pages and the list in tools/feature.py all use this, so they can't disagree. Reads only.
The rules for which stage to show are in status.py.
"""
import html
import os
import re

from . import manifest as mf
from . import status as st
from .config import remote_address
from .local import FEATURES, repo_key

HEADING = re.compile(r"<h1[^>]*>(.*?)</h1>", re.I | re.S)
DOC_ORDER = ["acceptance.html", "design.html", "brief.md"]
ROADMAP = "docs/roadmap.json"
NO_HOST = {"passed": None, "tests": [], "errors": []}


CODE_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OWN_PAGES = "http://127.0.0.1:8000/dashboard/"


def dashboard_home():
    """The dashboard's own repo, whose roadmap and records every project's dashboard shows. DASHBOARD_HOME is for tests."""
    return os.environ.get("DASHBOARD_HOME") or CODE_ROOT


def is_dashboard_roadmap(path):
    """Whether the file is the dashboard's own roadmap, or the same file in another copy of its repo."""
    home = dashboard_home()
    try:
        if os.path.samefile(path, os.path.join(home, *ROADMAP.split("/"))):
            return True
    except OSError:
        pass
    folder = os.path.dirname(os.path.dirname(os.path.abspath(path)))
    if os.path.normcase(os.path.join(folder, *ROADMAP.split("/"))) != os.path.normcase(os.path.abspath(path)):
        return False
    key = repo_key(remote_address(home, "origin"))
    return key is not None and repo_key(remote_address(folder, "origin")) == key


def with_own_roadmap(root, more, pages=OWN_PAGES):
    """The config's other roadmaps with the dashboard's own first, once. root: the project's folder."""
    own = os.path.join(dashboard_home(), *ROADMAP.split("/"))
    if not os.path.isfile(own):
        return list(more)
    others = [(path, address) for path, address in more if not is_dashboard_roadmap(path)]
    if is_dashboard_roadmap(os.path.join(root, *ROADMAP.split("/"))):
        return others  # the project is the dashboard itself
    return [(own, pages), *others]


def dashboard_records(root):
    """{slug: {progress, acceptance, published, planned}} for the records in the dashboard's own repo.

    Empty when the project is the dashboard itself. planned: the slug is on the dashboard's roadmap.
    """
    home = dashboard_home()
    base = os.path.join(home, *FEATURES.split("/"))
    if not os.path.isdir(base) or is_dashboard_roadmap(os.path.join(root, *ROADMAP.split("/"))):
        return {}

    def read(path):
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                return f.read()
        except OSError:
            return None
    epics = st.parse_roadmap(read(os.path.join(home, *ROADMAP.split("/"))) or "")[0]
    planned = {f["slug"] for e in epics for f in e["features"]}
    found = {}
    for slug in os.listdir(base):
        if not mf.valid_slug(slug):
            continue
        folder = os.path.join(base, slug)
        text = read(os.path.join(folder, "progress.json"))
        found[slug] = {"progress": st.parse_progress(text, slug)[0] if text is not None else None,
                       "acceptance": os.path.isfile(os.path.join(folder, "acceptance.html")),
                       "published": os.path.isfile(os.path.join(folder, "review.json")), "planned": slug in planned}
    return found


def already_recorded(record, slug, feature):
    """Whether local "work" is only an older branch's copy of a record that has moved to the dashboard's repo."""
    if not record or feature.get("project"):
        return False
    folder = f"{FEATURES}/{slug}/"
    if any(p["ahead"] or any(n.startswith(folder) for n in p["uncommitted"]) for p in feature["places"]):
        return False

    def updated(progress):
        return (progress and st.seconds(progress["updated"])) or 0
    return all(updated(copy) <= updated(record["progress"]) for copy in feature["copies"])


def join_roadmaps(epics, error, more):
    """(epics, error, complete): the project's own epics, then those of each roadmap in another folder, as it is now.

    epics, error: what the project's own file gave. more: the config's more_roadmaps. complete: every file could be
    read, so a feature that is not here has left the plan.
    """
    joined, problems, complete = list(epics), [error] if error else [], not error
    ids, slugs = {e["id"] for e in joined}, {f["slug"] for e in joined for f in e["features"]}
    for path, pages in more:
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                found, broken = st.parse_roadmap(f.read(), path)
        except OSError:
            found, broken = [], f"{path} could not be read."
        if broken:
            problems.append(broken)
            complete = False
        for epic in found:
            if epic["id"] in ids:
                problems.append(f'{path}: the epic "{epic["id"]}" is already on a roadmap, so this one is left out.')
                continue
            ids.add(epic["id"])
            twice = [f["slug"] for f in epic["features"] if f["slug"] in slugs]
            problems += [f'{path}: the feature "{slug}" is already on a roadmap, so this one is left out.' for slug in twice]
            features = [f for f in epic["features"] if f["slug"] not in slugs]
            slugs.update(f["slug"] for f in features)
            joined.append({**epic, "page": epic["page"] and pages + epic["page"], "features": features})
    return joined, " ".join(problems) or None, complete


class Features:
    def __init__(self, config, git, local):
        self.config = config
        self.git = git
        self.local = local
        # The dashboard's own roadmap and records go with one project only, the one the server was started for.
        self.own = True
        self.own_roadmap = True  # not when the dashboard's repo is listed too: its roadmap is there
        self._manifests = {}  # these three are kept by commit, which never changes
        self._progress = {}
        self._remote = {}
        self._main = (None, {})
        self._roadmap = (None, [], None)
        # Set by whoever has the work database. files gets every copy of every status file, as (slug, progress), and
        # blocks gives {slug: why, or None}, which goes before what a file says.
        self.files = lambda copies: None
        self.blocks = dict
        self.pages = OWN_PAGES  # where the server shows the dashboard's own documents
        # Set by whoever pulls review branches: the slugs with a copy here, which may have no branch any more.
        self.kept = set

    # Files at a commit

    def manifest(self, slug, sha):
        """(review.json, its error, the host's results) at a commit."""
        key = (slug, sha)
        if key not in self._manifests:
            raw = self.git.show(sha, f"{FEATURES}/{slug}/review.json")
            try:
                if raw is None:
                    raise mf.ManifestError(f"{FEATURES}/{slug}/review.json is missing")
                parsed = mf.parse(raw.decode("utf-8-sig", "replace"), slug, not self.config.needs_godot())
                host = dict(NO_HOST)
                if parsed["host"]["results"]:
                    host_raw = self.git.show(sha, parsed["host"]["results"])
                    if host_raw is not None:
                        host = mf.summarize_host_results(host_raw.decode("utf-8", "replace"))
                self._manifests[key] = (parsed, None, host)
            except mf.ManifestError as e:
                self._manifests[key] = (None, str(e), dict(NO_HOST))
        return self._manifests[key]

    def progress(self, slug, sha):
        """(progress, error, ignored fields) at a commit. All empty if there is no file."""
        key = (slug, sha)
        if key not in self._progress:
            raw = self.git.show(sha, f"{FEATURES}/{slug}/progress.json")
            self._progress[key] = (None, None, []) if raw is None else st.parse_progress(raw.decode("utf-8-sig", "replace"), slug)
        return self._progress[key]

    # Main

    def on_main(self):
        """{slug: {slug, title, merged, docs, progress, acceptance, published}} for every feature with a record on main."""
        sha = self.git.main_sha()
        if self._main[0] == sha:
            return self._main[1]
        found = {}
        for slug, names in (self.git.feature_files(sha) if sha else {}).items():
            if not mf.valid_slug(slug) or not {"acceptance.html", "progress.json"} & set(names):
                continue
            page = f"{FEATURES}/{slug}/acceptance.html"
            accepted = "acceptance.html" in names
            docs = [n for n in names if n.endswith((".html", ".md"))]
            docs.sort(key=lambda n: (DOC_ORDER.index(n) if n in DOC_ORDER else len(DOC_ORDER), n))
            manifest = self.manifest(slug, sha)[0] if accepted else None
            progress = self.progress(slug, sha)[0]
            title = (manifest or {}).get("title") or (progress or {}).get("title")
            found[slug] = {"slug": slug, "title": title or (page_title(self.git.show(sha, page), slug) if accepted else None),
                           "merged": self.git.landed(sha, page) if accepted else None, "docs": docs,
                           "progress": progress, "acceptance": accepted, "published": "review.json" in names}
        self._main = (sha, found)
        return found

    def merged(self):
        """The features on main that have an acceptance page, with what their row and panel show."""
        return {slug: {k: f[k] for k in ("slug", "title", "merged", "docs")} for slug, f in self.on_main().items() if f["acceptance"]}

    # GitHub: feature branches that aren't published yet

    def remote(self):
        """{branch name: feature} for every feature branch on the remote with commits that main lacks."""
        main = self.git.main_sha()
        in_main = self.git.reachable(main) if main else frozenset()
        found = {}
        for name, (sha, at, subject) in self.git.feature_branches().items():
            if sha in in_main:
                continue
            key = (name, sha, main)
            if key not in self._remote:
                self._remote[key] = self._remote_feature(name, sha, at, subject, in_main)
            found[name] = self._remote[key]
        self._remote = {k: v for k, v in self._remote.items() if k[2] == main}
        return found

    def _remote_feature(self, name, sha, at, subject, in_main):
        valid = mf.valid_slug(name)
        progress, error, ignored = self.progress(name, sha) if valid else (None, "the branch name can't be a feature's folder name", [])
        names = self.git.feature_files(sha).get(name, []) if valid else []
        files = self.git.own_files(sha)
        return {"slug": name, "branch": self.config.local_prefix + name, "sha": sha, "progress": progress,
                "progressError": error, "progressIgnored": ignored, "lastCommit": {"at": at, "subject": subject},
                "aheadCommits": [c for c in self.git.reachable(sha) if c not in in_main],
                "pages": [n for n in DOC_ORDER if n in names],
                "code": outside_docs(files), "acceptance": "acceptance.html" in names, "worked": self.git.own_time(sha),
                "only_progress": files == {f"{FEATURES}/{name}/progress.json"}}

    # This PC

    def on_this_pc(self):
        main = self.git.main_sha()
        in_main = self.git.reachable(main) if main else frozenset()

        def taken():
            """The names this project uses beyond main and its folders here, so another project's can't be taken for them."""
            unmerged = {name for name, (sha, _, _) in self.git.feature_branches().items() if sha not in in_main}
            return frozenset(self.git.remote_branches()) | unmerged | self.kept()
        return self.local.scan(in_main, self.git.main_features(), main, taken)

    # One row per feature

    def rows(self, branches):
        """([row], [errors]). branches: the review branches, as {slug, title, sha, status, pulledSha}.

        A row is {id, project, review, local, remote, main, shown, group, title, waiting}: the feature's review branch, its
        work on this PC and on GitHub, what main holds, the one status to show, and for work that waits for the user, the
        commit that an alert is for.
        """
        local, errors = self.on_this_pc()
        remote, on_main, merged = self.remote(), self.on_main(), self.merged()
        records = self.records()
        local = {slug: f for slug, f in local.items() if slug in on_main or not already_recorded(records.get(slug), slug, f)}
        rows = {b["slug"]: new_row(b["slug"], b["slug"], review=b) for b in branches}
        self.files([(slug, p) for slug, f in local.items() for p in f["copies"]]
                   + [(name, f["progress"]) for name, f in remote.items()]
                   + [(b["slug"], self.progress(b["slug"], b["sha"])[0]) for b in branches if b["sha"]]
                   + [(slug, f["progress"]) for slug, f in on_main.items()])
        blocks = self.blocks()
        copies = {}  # row id -> {"local": feature, "remote": feature}
        for slug, feature in local.items():
            taken = slug in rows and self.different_work(rows[slug]["review"], feature)
            row_id = f"local:{slug}" if taken else slug
            row = rows.setdefault(row_id, new_row(row_id, slug))
            row["local"] = self.local_summary(feature, row["review"], taken)
            copies.setdefault(row_id, {})["local"] = feature
        for name, feature in remote.items():
            row_id = self._remote_row(name, feature, rows, copies)
            row = rows.setdefault(row_id, new_row(row_id, name))
            row["remote"] = self._remote_summary(feature, row["review"], copies.get(row_id, {}).get("local"))
            copies.setdefault(row_id, {})["remote"] = feature
        for slug in merged:
            rows.setdefault(slug, new_row(slug, slug))
        for row_id, row in rows.items():
            row["main"] = merged.get(row_id)
            row["project"] = copies.get(row_id, {}).get("local", {}).get("project") or self.config.project_name
            if row["local"] and row["main"]:
                row["local"]["mergedBefore"] = True
            self._set_status(row, copies.get(row_id, {}), on_main.get(row_id), blocks)
        # In progress: work with no commit yet first, then the newest commit. The others keep their order.
        active = [r for r in rows.values() if r["group"] == "in-progress"]
        active.sort(key=lambda r: ((r["local"] or r["remote"] or {}).get("lastCommit") or {"at": float("inf")})["at"], reverse=True)
        return [r for r in rows.values() if r["group"] != "in-progress"] + active, errors

    def _remote_row(self, name, feature, rows, copies):
        """The row a branch on GitHub belongs to. The same name with no commit in common is different work."""
        ahead = set(feature["aheadCommits"])
        row = rows.get(name)
        review = row and row["review"]
        if review and review["sha"] and review["status"] != "merged" and self.git.reachable(review["sha"]).isdisjoint(ahead):
            other = copies.get(f"local:{name}", {}).get("local")
            return f"local:{name}" if other and not ahead.isdisjoint(other["aheadCommits"]) else f"remote:{name}"
        here = copies.get(name, {}).get("local")
        if here and here["aheadCommits"] and ahead.isdisjoint(here["aheadCommits"]):
            return f"remote:{name}"
        return name

    def _set_status(self, row, copies, main, blocks):
        def with_block(copy):
            if not copy or not copy["progress"] or row["slug"] not in blocks:
                return copy
            return {**copy, "progress": {**copy["progress"], "blocked": blocks[row["slug"]]}}
        review = row["review"]
        published = None
        if review and review["sha"] and review["status"] != "merged":
            published = {"progress": self.progress(row["slug"], review["sha"])[0], "at": self.git.commit_time(review["sha"])}
        work = self._newest(copies, review["sha"] if published else None)
        shown = st.shown(with_block(work), with_block(published), with_block(main), False, self.config.stale_minutes)
        on_main = bool(review) and self.review_on_main(review)
        if on_main and not work and (shown is None or shown["stage"] == "ready-for-review"):
            shown = st.shown(None, None, {"progress": None, "acceptance": True, "published": True}, False, 0)  # merged without a page
        row["shown"] = shown
        local = copies.get("local")
        # The newest work is in a folder here with its branch open, so it can be tried whether or not it is published.
        here = (bool(work) and work is local and local["open"] and bool(local["branch"]) and not local["project"]
                and not row["local"]["slugTaken"])
        if shown is None:
            row["group"] = "ready"  # a pulled copy whose branch is gone
        else:
            row["group"] = st.group(shown["stage"], shown["kind"], bool(published), bool(work or published), here)
        # The same commit once it is published, so that doesn't raise a second alert.
        row["waiting"] = None
        if shown and row["group"] == "ready":
            row["waiting"] = review["sha"] if published else local["sha"]
        main_title = row["main"] and row["main"]["title"]
        own = shown and shown["title"]
        row["title"] = ((main_title if row["group"] in ("done", st.SMALL_CHANGE) else None) or own
                        or (review and review["title"] != row["slug"] and review["title"]) or main_title
                        or self.planned_title(row["slug"]) or spoken(row["slug"]))

    def _newest(self, copies, published_sha):
        """The newest copy with work that isn't published, or None."""
        published = self.git.reachable(published_sha) if published_sha else frozenset()

        def unpublished(feature):
            return feature and (not published_sha or feature.get("uncommitted") or not published.issuperset(feature["aheadCommits"]))
        here = copies.get("local") if unpublished(copies.get("local")) else None
        there = copies.get("remote") if unpublished(copies.get("remote")) else None
        if here and there and published_sha:
            # What the agent said last counts, wherever it was said.
            return max(here, there, key=lambda f: st.seconds((f["progress"] or {}).get("updated")) or 0)
        if here and there:
            behind = not here["uncommitted"] and set(here["aheadCommits"]) < set(there["aheadCommits"])
            return there if behind else here
        return here or there

    def different_work(self, review, feature):
        """The same slug on an unmerged review branch, with no commit in common beyond main."""
        if not review["sha"] or review["status"] == "merged" or not feature["aheadCommits"]:
            return False
        return self.git.reachable(review["sha"]).isdisjoint(feature["aheadCommits"])

    def review_on_main(self, review):
        if review["sha"]:
            return review["status"] == "merged"
        main = self.git.main_sha()
        return bool(main) and review["pulledSha"] in self.git.reachable(main)

    def local_summary(self, feature, review, taken):
        published = self.git.reachable(review["sha"]) if review and review["sha"] else frozenset()
        keys = ("slug", "session", "branch", "folder", "open", "lastCommit")
        return {**{k: feature[k] for k in keys},
                "ahead": len(feature["aheadCommits"]),
                "newer": sum(c not in published for c in feature["aheadCommits"]) if published else 0,
                "uncommitted": len(feature["uncommitted"]),
                "slugTaken": taken,
                "mergedBefore": bool(review) and self.review_on_main(review)}

    def _remote_summary(self, feature, review, here):
        published = self.git.reachable(review["sha"]) if review and review["sha"] else frozenset()
        known = set(here["aheadCommits"]) if here else set()
        return {"slug": feature["slug"], "branch": feature["branch"], "sha": feature["sha"], "lastCommit": feature["lastCommit"],
                "session": (feature["progress"] or {}).get("session"),
                "newer": sum(c not in published for c in feature["aheadCommits"]) if published else 0,
                "notHere": sum(c not in known for c in feature["aheadCommits"]) if here else 0}

    # The roadmap: planned work from main, with the same rows

    def plan(self):
        """(epics, error): main's roadmap file, then the roadmaps in other folders."""
        return self.joined_plan()[:2]

    def joined_plan(self):
        """(epics, error, complete), as join_roadmaps gives."""
        sha = self.git.main_sha()
        if self._roadmap[0] != sha or sha is None:
            raw = self.git.show(sha, ROADMAP) if sha else None
            epics, error = ([], self.no_roadmap()) if raw is None else st.parse_roadmap(raw.decode("utf-8-sig", "replace"))
            self._roadmap = (sha, epics, error)
        return join_roadmaps(*self._roadmap[1:], self.more_roadmaps())

    def more_roadmaps(self):
        if not (self.own and self.own_roadmap):
            return list(self.config.more_roadmaps)
        return with_own_roadmap(self.config.root, self.config.more_roadmaps, self.pages)

    def records(self):
        return dashboard_records(self.config.root) if self.own else {}

    def planned_title(self, slug):
        return next((f["title"] for e in self.plan()[0] for f in e["features"] if f["slug"] == slug), None)

    @staticmethod
    def _planned(main, slug, blocks, planned):
        """The status of a feature with no row: what main's file says, or planned."""
        shown = st.shown(None, None, main, planned, 0)
        return {**shown, "blocked": blocks[slug]} if slug in blocks and shown["stage"] not in ("planned", "done") else shown

    def no_roadmap(self):
        return f"{ROADMAP} is not on {self.config.main_branch} yet."

    def roadmap(self, rows):
        """{epics, other, error}: every epic's features in order, and work that is on no epic."""
        epics, error = self.plan()
        by_id, on_main, blocks = {r["id"]: r for r in rows}, self.on_main(), self.blocks()
        listed, result = set(), []
        records = self.records()
        for epic in epics:
            features, next_up = [], None
            for f in epic["features"]:
                listed.add(f["slug"])
                row = by_id.get(f["slug"])
                shown = row["shown"] if row else None
                record = records.get(f["slug"])
                record = record if record and record["planned"] and f["slug"] not in on_main else None
                if shown is None:
                    shown = self._planned(on_main.get(f["slug"]) or record, f["slug"], blocks, True)
                entry = roadmap_entry(f["slug"], shown, row, (row and row["title"]) or shown["title"] or f["title"], f["summary"])
                if shown["stage"] == "planned" and next_up is None:
                    next_up = entry["next_up"] = True
                if shown["stage"] in ("planned", "parked"):
                    entry["prompt"] = st.start_prompt(f, epic, self.config.project_name)
                if record and record["acceptance"]:
                    entry["record"] = f"/dashboard/{FEATURES}/{f['slug']}/acceptance.html"
                features.append(entry)
            result.append({"id": epic["id"], "title": epic["title"], "page": epic["page"], "features": features,
                           "done": sum(e["shown"]["stage"] == "done" for e in features)})
        other = [roadmap_entry(r["slug"], r["shown"], r, r["title"], None) for r in rows
                 if r["id"] not in listed and r["shown"] and r["shown"]["kind"] != st.SMALL_CHANGE
                 and (r["shown"]["stage"] != "done" or r["main"])]
        for slug, f in on_main.items():
            if slug not in listed and slug not in by_id and f["progress"] and f["progress"]["kind"] != st.SMALL_CHANGE:
                other.append(roadmap_entry(slug, self._planned(f, slug, blocks, False), None, f["title"] or spoken(slug), None))
        return {"epics": result, "other": other, "error": error}


def new_row(row_id, slug, review=None):
    return {"id": row_id, "slug": slug, "review": review, "local": None, "remote": None, "main": None}


def roadmap_entry(slug, shown, row, title, summary):
    return {"slug": slug, "title": title, "summary": summary, "shown": shown, "row": row["id"] if row else None,
            "where": where(row), "merged": row["main"]["merged"] if row and row["main"] else None, "next_up": False, "prompt": None}


def where(row):
    """Where the work is: "local", "remote" or None, for a mark on the row."""
    if not row or row["group"] in ("done", st.SMALL_CHANGE):
        return None
    return "local" if row["local"] else "remote" if row["remote"] else None


def outside_docs(files):
    return any(not f.startswith("docs/") for f in files)


def spoken(slug):
    return re.sub(r"[-_/]+", " ", slug).strip().capitalize() or slug


def page_title(raw, slug):
    """The heading of an acceptance page, for features merged before review.json existed."""
    match = HEADING.search((raw or b"").decode("utf-8", "replace"))
    text = html.unescape(re.sub(r"<[^>]+>", "", match.group(1))).strip() if match else ""
    return re.sub(r"\s*[:-]\s*acceptance$", "", text, flags=re.I)[:200] or slug
