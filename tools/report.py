"""Tells the dashboard what happened on a feature: a note, with up to 4 pictures. Nothing has to be committed.

    python <Configs>/tools/report.py enemy-hearing --note "Guards now turn towards footsteps" --picture shot.png --caption "Guard turning"

It works on the project of the git folder you are in (--root for another). Stage changes and blocks are reported by
tools/feature.py. Needs only Python. On Linux, use python3. See docs/dashboard.md.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import feature as status  # noqa: E402
from review import status as st  # noqa: E402
from work import client  # noqa: E402
from work.store import MAX_NOTE, MAX_PICTURES, utc_now  # noqa: E402


def parser():
    p = status.Parser(description="Tells the dashboard what happened on a feature.", allow_abbrev=False)
    p.add_argument("slug", help="the feature's folder name")
    p.add_argument("--note", required=True, help=f"what happened, up to {MAX_NOTE} characters")
    p.add_argument("--picture", action="append", default=[], help=f"a PNG, JPG or WebP file. Up to {MAX_PICTURES}")
    p.add_argument("--caption", action="append", default=[], help="what the picture shows, in the same order as the pictures")
    p.add_argument("--session", help="this session's name. Without it, the one in the feature's status file")
    p.add_argument("--root", help="the project's folder. Default: the git folder you are in, else the current one")
    return p


def send(args):
    project = client.project(args.root)
    if not project["key"]:
        raise status.Refused("this project doesn't report. Its tools/review.config.json has no projectKey.")
    planned = status.find_feature(args.root, args.slug, inside=project["name"])
    if not os.path.isdir(client.home()):
        raise status.Refused("this computer has no dashboard. Notes only work on the PC that runs it.")
    if not args.note.strip() or len(args.note) > MAX_NOTE:
        raise status.Refused(f"--note must be up to {MAX_NOTE} characters.")
    if len(args.picture) > MAX_PICTURES:
        raise status.Refused(f"up to {MAX_PICTURES} pictures.")
    if len(args.caption) > len(args.picture):
        raise status.Refused("there are more captions than pictures.")
    if any(not st.text_up_to(st.MAX_TEXT)(c) for c in args.caption):
        raise status.Refused(f"--caption must be up to {st.MAX_TEXT} characters.")
    text = status.read(args.root, f"{status.FEATURES}/{args.slug}/progress.json")
    progress = (text and st.parse_progress(text, args.slug)[0]) or {}
    session = args.session or progress.get("session")
    if session and not st.is_session(session):
        raise status.Refused("--session must be letters, digits, spaces and . _ : -, up to 80.")
    captions = args.caption + [None] * len(args.picture)
    pictures = [{k: v for k, v in client.picture(path, caption).items() if v} for path, caption in zip(args.picture, captions)]
    title = progress.get("title") or planned or args.slug.replace("-", " ").capitalize()
    sent = client.report(args.root, args.slug, "note", utc_now(), session, message=args.note, title=title, pictures=pictures or None)
    print(f"Reported on {title}: note" + (f", {len(pictures)} picture{'s' if len(pictures) > 1 else ''}" if pictures else "") if sent
          else status.LATER)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        args = parser().parse_args(argv)
        args.root = os.path.abspath(args.root or status.default_root())
        send(args)
        return 0
    except (status.Refused, client.Wrong) as e:
        print(f"Not saved: {e}", file=sys.stderr)
    except OSError as e:
        print(f"Failed: {e}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
