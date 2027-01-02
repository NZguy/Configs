"""Adds the docs menu to every page the server opens, so Docs, Builds and Roadmap are always one click away.

The files stay as they are: the menu is added to the response. It sits in a shadow root, so a page's styles and the
menu's can't affect each other, and it has no script, so it also works on sandboxed pages.
"""
import html
import os
import re
from urllib.parse import quote

BODY = re.compile(rb"<body\b[^>]*>", re.I)

MENU = """<style>html{scroll-padding-top:60px}body>.page>nav{top:72px!important}@media print{#docs-menu{display:none}}</style>
<div id="docs-menu"><template shadowrootmode="open"><style>
:host{all:initial;display:block;height:52px}
.bar{position:fixed;inset:0 0 auto 0;z-index:2147483647;box-sizing:border-box;height:52px;display:flex;align-items:center;gap:12px;padding:0 16px;background:#10191d;border-bottom:1px solid #2a3d43;font:16px/1.6 system-ui,sans-serif;color:#9fb3ad}
button{font-size:22px;line-height:1;padding:5px 10px;background:#1d3033;color:#e8f0ed;border:1px solid #82cdb4;border-radius:4px;cursor:pointer}
nav{position:fixed;inset:50px auto auto 16px;margin:0;padding:5px;min-width:190px;background:#16242a;border:1px solid #82cdb4;border-radius:6px}
a{display:block;padding:8px 13px;border-radius:4px;color:#a4e7d2;text-decoration:none}
a:hover,a:focus-visible{background:#1d3033}
.where{font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
</style><div class="bar"><button type="button" popovertarget="menu" aria-label="Menu" title="Switch view">&#9776;</button>
<nav id="menu" popover><a href="/docs/#home">Home</a><a href="/docs/#builds">Builds</a><a href="/docs/#board">Board</a><a href="/docs/#roadmap">Roadmap</a><a href="/docs/#docs">Docs</a><a href="/docs/#sessions">Sessions</a><a href="/docs/#projects">Projects</a></nav>
<span class="where">WHERE</span></div></template></div>
"""

TEXT_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>TITLE</title><style>body{margin:0;background:#10191d;color:#e8f0ed}pre{max-width:110ch;margin:0 auto;padding:20px 24px 60px;font:15px/1.6 ui-monospace,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere}</style></head>
<body><pre>
TEXT</pre></body></html>"""


def menu(where):
    return MENU.replace("WHERE", html.escape(where)).encode("utf-8")


def embedded(headers):
    """True for a page shown inside another one, which has its own menu."""
    return headers.get("Sec-Fetch-Dest", "") in ("iframe", "frame", "embed", "object")


def with_menu(name, data, headers):
    """(content type, bytes) for a file that opens as a page, or None to serve it as it is."""
    kind = os.path.splitext(name)[1].lower()
    if kind == ".md" and "text/html" in headers.get("Accept", ""):
        # A browser opening the file. Anything else, such as an agent, still gets the plain text.
        title = html.escape(name.rsplit("/", 1)[-1])
        text = html.escape(data.decode("utf-8-sig", "replace"))
        data = TEXT_PAGE.replace("TITLE", title).replace("TEXT", text).encode("utf-8")
    elif kind not in (".html", ".htm"):
        return None
    if not embedded(headers):
        found = BODY.search(data)
        at = found.end() if found else len(data)
        data = data[:at] + menu(name) + data[at:]
    return "text/html; charset=utf-8", data


def folder_page(where, path):
    """A folder's files, for an address without a page."""
    rows = []
    for name in sorted(os.listdir(path), key=str.lower):
        shown = name + ("/" if os.path.isdir(os.path.join(path, name)) else "")
        rows.append(f'<li><a href="{html.escape(quote(shown), quote=True)}">{html.escape(shown)}</a></li>')
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(where)}</title>'
            '<style>body{margin:0;background:#10191d;color:#e8f0ed;font:16px/1.8 system-ui,sans-serif}'
            'ul{padding:12px 40px}a{color:#a4e7d2}</style></head><body><ul>' + "".join(rows) + "</ul></body></html>").encode("utf-8")
