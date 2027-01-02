"""The documents of each project: every .html and .md under its docs/, and its README.md.

Read when asked, so a new file shows without a restart. A file reached through a link that leads out is left out.
"""
import html
import os
import re
from urllib.parse import quote

HTML_TITLE = re.compile(r"<title>\s*(.*?)\s*</title>", re.I | re.S)
MD_TITLE = re.compile(r"^#[ \t]+(.+?)[ \t]*$", re.M)
TITLE_WITHIN = 64 * 1024  # a title is near the top


def inside(path, top):
    """Whether the path, with every link followed, is top or under it."""
    top, real = os.path.normcase(os.path.realpath(top)), os.path.normcase(os.path.realpath(path))
    return real == top or real.startswith(top + os.sep)


def title_of(path):
    name, kind = os.path.splitext(os.path.basename(path))
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read(TITLE_WITHIN)
    except OSError:
        return name
    found = (HTML_TITLE if kind.lower() == ".html" else MD_TITLE).search(text)
    return (html.unescape(found.group(1)) if kind.lower() == ".html" else found.group(1)) if found else name


def paths(folder):
    """The documents of a folder, as "docs/..." and "README.md"."""
    docs = os.path.join(folder, "docs")
    found = []
    for where, folders, names in os.walk(docs):
        folders[:] = sorted(f for f in folders if not f.startswith(".") and inside(os.path.join(where, f), docs))
        for name in sorted(names):
            path = os.path.join(where, name)
            if not name.startswith(".") and name.lower().endswith((".html", ".md")) and inside(path, docs):
                found.append(os.path.relpath(path, folder).replace(os.sep, "/"))
    readme = os.path.join(folder, "README.md")
    if os.path.isfile(readme) and inside(readme, folder):
        found.append("README.md")
    return found


def listing(folder, key, prefix="", address="/", skip=()):
    """[{key, path, title, url}]. prefix: in front of each path. address: what each file's address starts with."""
    return [{"key": key, "path": prefix + rel, "title": title_of(os.path.join(folder, *rel.split("/"))),
             "url": address + quote(rel)} for rel in paths(folder) if rel not in skip]
