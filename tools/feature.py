"""Shows or sets a feature's status, or lists every feature. The only thing that writes progress.json.

Setting a status also tells the dashboard. Showing and listing change and report nothing.

    python <Configs>/tools/feature.py                                  list every feature
    python <Configs>/tools/feature.py <slug>                           show one feature
    python <Configs>/tools/feature.py <slug> <stage> --session "..."   set the stage
    python <Configs>/tools/feature.py <slug> --gate 3 --next "..."     change the rest

It works on the project of the git folder you are in (--root for another). Needs only Python and git, not the docs
server. On Linux, use python3. See docs/dashboard.md.
"""
import argparse
import difflib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from review import ready  # noqa: E402
from review import status as st  # noqa: E402
from review.config import Config  # noqa: E402
from review.features import ROADMAP, Features, join_roadmaps, with_own_roadmap  # noqa: E402
from review.gitops import Git, GitError, find_main  # noqa: E402
from review.local import FEATURES, LocalFeatures, LocalGit  # noqa: E402
from review.manifest import valid_slug  # noqa: E402
from work import client  # noqa: E402

ORDER = ("schema", "slug", "title", "kind", "stage", "gatesPassed", "next", "blocked", "reason", "session", "updated", "history")
LATER = "Saved for later: the dashboard is off. It is stored when the dashboard starts."
UPDATES_SHOWN = 5


class Refused(Exception):
    """The command was wrong. Nothing was saved."""


def default_root():
    """The top of the git folder the command is run in, else the current folder."""
    try:
        done = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, encoding="utf-8")
    except OSError:
        return os.getcwd()
    top = done.stdout.strip() if done.returncode == 0 else ""
    if not top:
        return os.getcwd()
    # A project that is a subfolder of a repo, in whichever worktree this is.
    entry = client.listed(os.getcwd())
    inside = entry and entry.get("inside")
    folder = os.path.join(top, *inside.strip("/").split("/")) if inside else None
    here = os.path.normcase(os.path.realpath(os.getcwd())) + os.sep
    if folder and here.startswith(os.path.normcase(os.path.realpath(folder)) + os.sep):
        return os.path.normpath(folder)
    return os.path.normpath(top)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refused(message)


def parser():
    p = Parser(description="Shows or sets a feature's status, or lists every feature.", allow_abbrev=False)
    p.add_argument("slug", nargs="?", help="the feature's folder name. With nothing else, shows it and changes nothing. "
                                           "Leave out to list every feature")
    p.add_argument("stage", nargs="?", help=", ".join(st.WRITTEN))
    p.add_argument("--gate", type=int, help="how many delivery gates have passed, 0 to 5")
    p.add_argument("--next", help="the next step, up to 200 characters")
    p.add_argument("--session", help="this session's name. Needed when the stage changes")
    p.add_argument("--blocked", metavar="WHY", help="mark it blocked. Setting a stage clears the mark")
    p.add_argument("--reason", metavar="WHY", help="needed with parked and dropped")
    p.add_argument("--title", help="its name. Needed for a feature that isn't on the roadmap")
    p.add_argument("--small-change", action="store_true", help="a change that belongs to no feature")
    p.add_argument("--root", help="the project's folder. Default: the git folder you are in, else the current one")
    return p


# Setting a status


def read(root, rel):
    try:
        with open(os.path.join(root, *rel.split("/")), encoding="utf-8-sig") as f:
            return f.read()
    except FileNotFoundError:
        return None


def more_roadmaps(root):
    """(the config's roadmaps in other folders, why they are not known or None)."""
    try:
        return Config.load(root, os.path.join(root, "tools", "review.config.json")).more_roadmaps, None
    except FileNotFoundError:
        return [], None
    except ValueError as e:
        return [], f"tools/review.config.json can't be used: {e}"


def find_feature(root, slug, title=None, inside=None):
    """Its title on the roadmap, if it is there. Refuses a name with no folder and no place on the roadmap, unless it gets a title.

    inside: the project's name, from a command that can't start a feature.
    """
    if not valid_slug(slug):
        raise Refused(f'"{slug}" can\'t be a feature\'s name. Use lower-case letters, digits and hyphens.')
    base = os.path.join(root, *FEATURES.split("/"))
    folders = {n for n in os.listdir(base) if os.path.isdir(os.path.join(base, n))} if os.path.isdir(base) else set()
    text = read(root, ROADMAP)
    epics, error = st.parse_roadmap(text) if text is not None else ([], None)
    if error:
        raise Refused(error)
    more, unknown = more_roadmaps(root)
    epics, problem, _ = join_roadmaps(epics, None, with_own_roadmap(root, more) if client.dashboards_own(root) else more)
    planned = {f["slug"]: f["title"] for e in epics for f in e["features"]}
    if slug not in folders and slug not in planned and not title:
        close = difflib.get_close_matches(slug, sorted(folders | set(planned)), 1)
        hint = f' Did you mean "{close[0]}"?' if close else ""
        if unknown or problem:
            hint += f"\n{unknown or problem}"
        if inside:
            raise Refused(f'no feature "{slug}" in {inside}.{hint}')
        raise Refused(f'no feature "{slug}".{hint}\nTo start one that isn\'t on the roadmap, add --title "Its name".')
    return planned.get(slug)


def review_json(root, slug):
    """(manifest, problem, note) for the folder's review.json, as Builds reads it."""
    try:
        with open(os.path.join(root, *FEATURES.split("/"), slug, "review.json"), encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    except OSError:
        text = ""  # there, but it can't be read
    try:
        config = Config.load(root, os.path.join(root, "tools", "review.config.json"))
    except (FileNotFoundError, ValueError):
        config = Config(root, {})
    return ready.review_file(slug, text, not config.needs_godot())


def changed(data, before, args, now, reports):
    """The new contents of progress.json. data: the old contents. before: how they are read.

    reports: the dashboard is told, so a new block goes there and not in the file.
    """
    stage = args.stage or (before and before["stage"])
    if not stage:
        raise Refused(f"it has no status yet. Give its stage: {', '.join(st.WRITTEN)}.")
    if stage in ("done", "merged", "planned"):
        raise Refused(f"{stage} is never set. It is worked out from git and the roadmap.")
    if stage not in st.WRITTEN:
        raise Refused(f'"{stage}" is not a stage. Use one of: {", ".join(st.WRITTEN)}.')
    moved = not before or before["stage"] != stage
    if moved and not args.session:
        raise Refused('add --session "this session\'s name", because the stage changes.')
    if args.gate is not None and (stage != "building" or not 0 <= args.gate <= 5):
        raise Refused("--gate is the number of gates passed, 0 to 5, and only goes with building.")
    if (stage in st.STOPPED) != bool(args.reason) and (moved or args.reason):
        raise Refused(f"{stage} needs --reason." if stage in st.STOPPED else "--reason only goes with parked and dropped.")
    if args.blocked and stage in st.STOPPED:
        raise Refused(f"{stage} work can't be blocked.")
    if stage == "ready-for-review":
        for name in ("acceptance.html", "review.json"):
            if not os.path.isfile(os.path.join(args.root, *FEATURES.split("/"), args.slug, name)):
                raise Refused(f"{FEATURES}/{args.slug}/{name} is missing. Write it first (docs/dashboard.md in Configs).")
        problem = review_json(args.root, args.slug)[1]
        if problem:
            raise Refused(problem)

    data = {**data, "schema": 1, "slug": args.slug, "stage": stage, "updated": now}
    if moved:
        # What was said about the last stage no longer holds.
        data.update(next=None, reason=None, gatesPassed={"ready-for-review": 5, "building": 1 if before and before["stage"] == "ready-for-review" else 0}.get(stage, 0))
    was_blocked = before and before["blocked"]
    data["blocked"] = (None if reports else args.blocked) or (None if args.stage or args.blocked else was_blocked)
    for key, value in (("gatesPassed", args.gate), ("next", args.next), ("session", args.session), ("reason", args.reason),
                       ("title", args.title), ("kind", st.SMALL_CHANGE if args.small_change else None)):
        if value is not None:
            data[key] = value
    in_file = data["blocked"] != was_blocked and not (reports and args.blocked)
    if (moved or in_file or args.blocked) and not data.get("session"):
        raise Refused('add --session "this session\'s name", because the file names none yet.')
    if args.blocked and not st.text_up_to(st.MAX_TEXT)(args.blocked):
        raise Refused(f"blocked must be text of up to {st.MAX_TEXT} characters")
    if moved or in_file:
        event = {"stage": stage, "at": now, "session": data.get("session")}
        if data["blocked"]:
            event["blocked"] = data["blocked"]
        data["history"] = [*((before or {}).get("history") or []), event][-st.MAX_HISTORY:]
    kept = {k: data[k] for k in ORDER if data.get(k) is not None}
    return {**kept, **{k: v for k, v in data.items() if k not in ORDER}}


def as_text(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def set_status(args):
    planned_title = find_feature(args.root, args.slug, args.title)
    reports = client.reports(args.root)
    rel = f"{FEATURES}/{args.slug}/progress.json"
    old, data, before = read(args.root, rel), {}, None
    if old is not None:
        before, error, _ = st.parse_progress(old, args.slug)
        if error:
            raise Refused(f"{rel} can't be read: {error}. Fix or delete it first.")
        data = json.loads(old)
    data = changed(data, before, args, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), reports)
    text = as_text(data)
    while len(text.encode("utf-8")) > st.MAX_PROGRESS and data.get("history"):
        data["history"].pop(0)  # the oldest goes first, so a long history can't stop an update
        text = as_text(data)
    after, error, ignored = st.parse_progress(text, args.slug)
    if error or ignored:
        limits = {"title": f"up to {st.MAX_TITLE} characters", "session": "letters, digits, spaces and . _ : -, up to 80",
                  "history": "a valid session name"}
        raise Refused(error or "; ".join(f"{k} must be {limits.get(k, f'text of up to {st.MAX_TEXT} characters')}" for k in ignored))
    client.write_file(os.path.join(args.root, *rel.split("/")), text.encode("utf-8"))

    def said(progress, blocked=None):
        blocked = blocked or progress["blocked"]
        mark = f". Blocked: {blocked}" if blocked else ""
        return st.stage_text({**progress, "label": st.LABELS[progress["stage"]], "guess": False}) + mark
    title = after["title"] or planned_title or args.slug
    print(f"{title}: {said(after, args.blocked)}" + (f" (was: {said(before)})" if before else ""))
    print(f"Saved {rel}. Commit it with your work.")
    if reports:
        tell(args, after, planned_title)
    if args.stage == "ready-for-review":
        check_ready(args.root, args.slug, reports)


def name_in_use(config, root, slug, head):
    """What the review branch of this name means for the folder, going by the branches git has here.

    None: nothing is in the way. "taken": it holds other work. "unsure": it has work this folder lacks.
    """
    git = LocalGit()

    def tips(*refs):
        return git.lines(root, ["for-each-ref", "--format=%(objectname)", *refs])

    def history(*commits):
        return set(git.run(root, ["rev-list", *commits]).split())
    review = tips(f"refs/remotes/{config.remote}/{config.prefix}{slug}")
    if not review:
        return None
    ours = history(head)
    if review[0] in ours:
        return None
    mains = tips(f"refs/remotes/{config.remote}/{config.main_branch}", f"refs/heads/{config.main_branch}")
    if not mains:
        return "unsure"
    finished = history(*mains)
    if review[0] in finished:
        return None
    ours -= finished
    return "taken" if ours and history(review[0]).isdisjoint(ours) else "unsure"


def check_ready(root, slug, reports):
    """Says now what Builds would say about trying this. It only warns: the status is already saved."""
    note = review_json(root, slug)[2]
    warnings, unsure = [], False
    try:
        try:
            config = Config.load(root, os.path.join(root, "tools", "review.config.json"))
        except (FileNotFoundError, ValueError):
            config = Config(root, {})
        folder = LocalFeatures(config).snapshot(root)
    except (GitError, OSError):
        folder = None  # not a git folder, so there is nothing to say about its branch
    if folder:
        branch = config.local_prefix + slug
        if folder["branch"] != branch:
            warnings.append(ready.not_open(branch, "This folder doesn't have"))
        else:
            try:
                name = name_in_use(config, root, slug, folder["head"])
            except GitError:
                name = "unsure"  # such as a branch with no commit yet
            unsure = name == "unsure"
            if name == "taken":
                warnings.append(ready.taken(config.prefix + slug))
            warnings += filter(None, [ready.uncommitted(slug, folder["files"])])
    for text in warnings:
        print(f"Warning: {text}")
    if note:
        print(f"Note: {note}")
    if folder and not warnings and not unsure:
        print("It can be tested and played from this folder on Builds." if reports else
              f"This computer runs no dashboard, so the user can try it once it is pushed to review/{slug}.")


def tell(args, after, planned_title):
    """Reports the status to the dashboard, as it is after the command."""
    said = {"blocked": args.blocked} if args.blocked else {"blocked": ""} if args.stage else {}
    try:
        sent = client.report(args.root, args.slug, "stage", after["updated"], after["session"], stage=after["stage"], gates=min(after["gatesPassed"] or 0, 5),
                             next=after["next"], reason=after["reason"], title=after["title"] or planned_title,
                             small_change=after["kind"] == st.SMALL_CHANGE, **said)
    except client.Wrong as e:
        print(f"The dashboard refused the report: {e}" + (" The block is not kept anywhere." if args.blocked else ""), file=sys.stderr)
        return
    print("Reported to the dashboard." if sent else LATER)
    if args.blocked:
        print("Blocks are kept there, not in progress.json.")


# Listing and showing. Both only read.


class HereGit(Git):
    """Reads the branches git has in this folder, where the dashboard would use its own clone."""

    def main_ref(self):
        ref = super().main_ref()
        found = self.run(["rev-parse", "--verify", "--quiet", ref], check=False)[0] == 0
        return ref if found else f"refs/heads/{self.config.main_branch}"


def gather(root):
    """What the list shows: ([(group title, entries)], the plan's error, unreadable folders, blocks).

    blocks is None when this folder reports and the dashboard doesn't answer.
    """
    settings = os.path.join(root, "tools", "review.config.json")
    config = Config.load(root, settings) if os.path.isfile(settings) else Config(root, {})
    if not config.main_named:
        config.main_branch = find_main(root, config.remote) or config.main_branch
    config.clone_dir = root
    git = HereGit(config)
    main = git.main_sha()
    in_main = git.reachable(main) if main else frozenset()
    features = Features(config, git, LocalFeatures(config))
    features.own = client.dashboards_own(root)
    blocks = client.blocks(root) if client.reports(root) else {}
    features.blocks = lambda: blocks or {}
    branches = [{"slug": slug, "sha": sha, "status": "merged" if sha in in_main else "new", "pulledSha": None,
                 "title": (features.manifest(slug, sha)[0] or {}).get("title") or slug}
                for slug, sha in sorted(git.remote_branches().items()) if valid_slug(slug)]
    rows, errors = features.rows(branches)
    plan = features.roadmap(rows)
    small = [{"slug": r["slug"], "title": r["title"], "shown": r["shown"], "where": None, "next_up": False,
              "merged": r["main"] and r["main"]["merged"]} for r in rows if r["shown"] and r["shown"]["kind"] == st.SMALL_CHANGE]
    groups = [(e["title"], e["features"]) for e in plan["epics"]] + [("Other work", plan["other"]), ("Small changes", small)]
    return groups, plan["error"], errors, blocks


def list_all(root):
    groups, plan_error, errors, blocks = gather(root)
    width = max((len(e["slug"]) for _, entries in groups for e in entries), default=0)
    for title, entries in groups:
        if entries:
            print(title)
            for e in entries:
                print("  " + line(e, width))
    if plan_error:
        print(plan_error)
    for e in errors:
        print(e.get("message") or f"Could not read {e['folder']}: {e['error']}")
    if blocks is None:
        print("The dashboard is off, so blocks reported on this PC are not shown.")
    print("This folder and the branches git has here. Run git fetch first for the latest.")


def words(entry):
    """(its title with what goes beside it, what was said about it, marks)."""
    s = entry["shown"]
    title = entry["title"]
    if s["stage"] == "done" and entry["merged"]:
        title += f", {entry['merged']}"
    if s["stage"] == "building" and s["gatesPassed"] is not None:
        title += f", gate {min(s['gatesPassed'] + 1, st.GATES)} of {st.GATES}"
    if entry["next_up"]:
        title += " (next)"
    said = [f"{label}: {value.rstrip('.')}" for label, value in (("Blocked", s["blocked"]), ("Why", s["reason"]), ("Next", s["next"])) if value]
    marks = [mark for mark, on in (("The stage is a guess, because it has no status", s["guess"]),
                                   ("Status may be out of date", s["stale"]), ("On GitHub", entry["where"] == "remote")) if on]
    return title, said, marks


def line(entry, width):
    title, said, marks = words(entry)
    return f"{entry['shown']['label']:<17} {entry['slug']:<{width}}  {'. '.join([title, *said, *marks])}"


def show(root, slug):
    groups, plan_error, errors, blocks = gather(root)
    found = [e for _, entries in groups for e in entries if e["slug"] == slug]
    if not found:
        find_feature(root, slug, inside=client.project(root)["name"])  # refuses a name nothing knows
        print(f"{slug}: no status yet.")
    on = client.reports(root)
    updates = client.updates(root, slug) if on and blocks is not None else None
    unanswered = updates is None
    for e in found:
        title, said, marks = words(e)
        print(f"{e['shown']['label']:<17} {slug}  {'. '.join([title, *marks])}")
        for text in said:
            print(text)
    if not updates:  # no dashboard, or it has not heard of this feature
        history = found[0]["shown"]["history"] if found else []
        updates = [{"created_at": h["at"], "session": h["session"], "stage": h["stage"], "blocked_reason": h.get("blocked")}
                      for h in reversed(history)]
    for u in updates[:UPDATES_SHOWN]:
        print_update(u)
    for e in errors:
        print(e.get("message") or f"Could not read {e['folder']}: {e['error']}")
    if plan_error:
        print(plan_error)
    if on and unanswered:
        print("The dashboard is off, so notes and blocks on this PC are not shown.")


def print_update(update):
    what = st.LABELS.get(update["stage"], "note")
    print("  " + "  ".join(v for v in (update["created_at"], update["session"], what) if v))
    for label, value in (("", update.get("message")), ("Blocked: ", update.get("blocked_reason"))):
        if value:
            print("    " + label + value.replace("\n", "\n    "))
    for picture in update.get("pictures") or []:
        caption = f"  {picture['caption']}" if picture["caption"] else ""
        print(f"    Picture: {os.path.join(client.home(), 'pictures', picture['file'])}{caption}")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        args = parser().parse_args(argv)
        args.root = os.path.abspath(args.root or default_root())
        if not args.slug:
            list_all(args.root)
        elif all(v is None or v is False for k, v in vars(args).items() if k not in ("slug", "root")):
            show(args.root, args.slug)
        else:
            set_status(args)
        return 0
    except Refused as e:
        print(f"Not saved: {e}", file=sys.stderr)
    except (GitError, OSError) as e:
        print(f"Failed: {e}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
