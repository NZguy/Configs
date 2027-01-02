"""What stops or limits trying ready-for-review work from its folder.

Builds and tools/feature.py both say these sentences, so they can't disagree. Nothing here runs git or touches a file.
"""
from . import manifest as mf


def review_file(slug, text, free_room=False):
    """(review.json, problem, note) from the folder's text, or None when there is no file.

    A problem leaves nothing to run. A note is for information only: a change may have nothing of its own to run.
    """
    if text is None:
        return None, f"There is no docs/features/{slug}/review.json in the folder, so nothing says what to test or play.", None
    try:
        manifest = mf.parse(text, slug, free_room)
    except mf.ManifestError as e:
        return None, f"The folder's review.json can't be used: {e}", None
    tests, demo = manifest["acceptanceTests"], manifest["demoSlice"]
    note = None
    if not tests and not demo:
        note = "review.json names no acceptance test or demo slice, which is fine for a change with nothing to run."
    elif not tests:
        note = "review.json names no acceptance test, so there is none to run."
    elif not demo:
        note = "review.json names no demo slice, so there is no demo to play."
    return manifest, None, note


def no_page(slug, page=None):
    return f"There is no {page or f'docs/features/{slug}/acceptance.html'}, so there is no acceptance page to read."


def taken(branch):
    """branch: the review branch, which holds other work under this feature's name."""
    return f"{branch} is other work that already has this name, so rename this feature to test, play or publish it."


def not_open(branch, where="No folder on this PC has"):
    return f"{where} {branch} open, so there is nothing to run."


def uncommitted(slug, files):
    """The sentence about files that are not committed, or None. The status file doesn't count: the command just wrote it."""
    count = sum(f != f"docs/features/{slug}/progress.json" for f in files)
    if not count:
        return None
    return f"{count} file{' is' if count == 1 else 's are'} not committed yet, and ready for review means committed."
