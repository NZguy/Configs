"""Puts shared/status-note.md into each agent tool's own instructions file. Run by install.ps1 and install.sh.

    python tools/install_note.py <instructions file>...

Only the part between its two marker lines is ever replaced. Everything else in the file stays as it is.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START = "<!-- Configs status note: start. Written by the installer in Configs; edit shared/status-note.md there -->"
END = "<!-- Configs status note: end -->"
BLOCK = re.compile(r"<!-- Configs status note: start.*?<!-- Configs status note: end -->", re.S)


def note():
    with open(os.path.join(ROOT, "shared", "status-note.md"), encoding="utf-8") as f:
        text = f.read().strip().replace("{configs}", ROOT.replace("\\", "/"))
    return f"{START}\n{text}\n{END}"


def install(path):
    """Returns whether the file changed."""
    old = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig", newline="") as f:
            old = f.read()
    newline = "\r\n" if "\r\n" in old else "\n"
    block = note().replace("\n", newline)
    if BLOCK.search(old):
        new = BLOCK.sub(lambda _: block, old, count=1)
    elif "Configs status note: start" in old:
        raise ValueError(f"{path} has the note's first marker and not its last, so it was left alone.")
    else:
        new = (old.rstrip() + newline * 2 if old.strip() else "") + block + newline
    if new == old:
        return False
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    return True


if __name__ == "__main__":
    failed = False
    for target in sys.argv[1:]:
        try:
            print(("Wrote the status note to " if install(target) else "Status note already current in ") + target)
        except (OSError, ValueError) as e:
            print(f"Status note not written: {e}", file=sys.stderr)
            failed = True
    sys.exit(failed)
