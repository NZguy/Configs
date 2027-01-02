"""Serve the repository root for the HTML docs, plus the Builds dashboard.

Every page gets the menu that switches between Docs and Builds (tools/review/pages.py). Markdown opens as
readable text (the stock http.server would download it), and /docs/ opens the searchable index at docs/index.html. The review routes live in tools/review/.
--root is the folder it reads. The index and Builds page come from the folder this file is in, which can be another copy.
Addresses under /dashboard/ give this repo's own docs/ and README.md (DASHBOARD_HOME names another copy), whatever --root is, and nothing else of it.
Addresses under /projects/<key>/ give the same two of a listed project's folder.
Started by tools/docs-server.ps1; run it directly with --root <repo> if needed.
"""
import argparse
import functools
import json
import os
import posixpath
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from review import api as review_api  # noqa: E402
from review import documents  # noqa: E402
from review import pages  # noqa: E402
from review.features import dashboard_home  # noqa: E402
from review.projects import Projects  # noqa: E402
from work import client  # noqa: E402

NORMAL_PORT = 8000  # only this one uses the real work database

CODE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWN_FILES = ('docs/index.html', 'docs/review/builds.js', 'docs/review/roadmap.js', 'docs/review/sessions.js',
             'docs/review/projects.js', 'docs/review/filter.js', 'docs/review/home.js', 'docs/review/board.js', 'docs/review/builds.css')


def document(top, parts):
    """The file for an address under a folder's docs/ or its README.md, or a name that can't exist when it may not be
    read. Only those two can be read this way: /dashboard/ and another project's /projects/<key>/."""
    nothing = os.path.join(CODE_ROOT, 'docs', '?')
    allowed = parts[:1] == ['docs'] or parts == ['README.md']
    if not allowed or any(not p or p.startswith('.') or '\\' in p or ':' in p or '\0' in p for p in parts):
        return nothing
    path = os.path.join(top, *parts)
    # A folder's index page is served in its place, so it must stay inside too.
    pages_in = [os.path.join(path, n) for n in ('index.html', 'index.htm')] if os.path.isdir(path) else []
    return path if all(documents.inside(p, os.path.join(top, parts[0])) for p in [path, *pages_in]) else nothing


class DocsHandler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        '.md': 'text/plain; charset=utf-8',
        '.json': 'application/json; charset=utf-8',
        '.js': 'text/javascript; charset=utf-8',
    }

    # http.server fills this in with %, so other percent signs are doubled.
    error_message_format = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Error %(code)d</title>'
                            '<style>body{margin:0;background:#10191d;color:#e8f0ed;font:16px/1.6 system-ui,sans-serif}'
                            'p{padding:20px 40px}</style></head><body>' + pages.menu('').decode('utf-8').replace('%', '%%')
                            + '<p>Error %(code)d: %(message)s</p></body></html>')

    def __init__(self, *args, review=None, port=8000, **kwargs):
        self.review = review
        self.port = port
        super().__init__(*args, **kwargs)

    def _allowed(self):
        if not review_api.host_ok(self, self.port):
            self.send_error(403, 'Wrong Host header')
            return False
        path = urlsplit(self.path).path
        if review_api.is_private_static(path) or self._inside_private_folder(path):
            self.send_error(404)
            return False
        return True

    def translate_path(self, path):
        """The page's own files go with the server's code, so the two always match."""
        name = unquote(urlsplit(path).path).lstrip('/')
        parts = posixpath.normpath('/' + name).lstrip('/').split('/')
        if parts[0] == 'dashboard':
            return document(dashboard_home(), parts[1:])
        if parts[0] == 'projects' and len(parts) > 2:
            folder = self.review and self.review.folder_of(parts[1])
            if folder or parts[2] in ('docs', 'README.md'):
                return document(folder or CODE_ROOT, parts[2:] if folder else [])
        if name in OWN_FILES:
            return os.path.join(CODE_ROOT, *name.split('/'))
        return super().translate_path(path)

    def _inside_private_folder(self, path):
        private = os.path.normcase(os.path.join(os.path.abspath(self.directory), 'TestResults', 'review'))
        target = os.path.normcase(os.path.abspath(self.translate_path(path)))
        try:
            return os.path.commonpath([private, target]) == private
        except ValueError:
            return False

    def do_GET(self):
        if not self._allowed():
            return
        if self.review is not None and review_api.handle_get(self, self.review, self.port):
            return
        if self.review is None and urlsplit(self.path).path == review_api.API + 'docs':
            own = documents.listing(self.directory, '', skip=('docs/index.html',))  # no Git and no settings: no projects
            return review_api.send_json(self, 200, {'docs': own})
        if self._to_index():
            return
        if urlsplit(self.path).path in ('/docs', '/docs/'):
            self.path = '/docs/index.html'
        if not self._send_page():
            super().do_GET()

    def do_HEAD(self):
        if not self._allowed():
            return
        if self._to_index():
            return
        if urlsplit(self.path).path in ('/docs', '/docs/'):
            self.path = '/docs/index.html'
        if not self._send_page(body=False):
            super().do_HEAD()

    def _to_index(self):
        """There is one docs index, so its address under /dashboard/ leads to it."""
        if urlsplit(self.path).path not in ('/dashboard/docs', '/dashboard/docs/', '/dashboard/docs/index.html'):
            return False
        self.send_response(302)
        self.send_header('Location', '/docs/')
        self.send_header('Content-Length', '0')
        self.end_headers()
        return True

    def _send_page(self, body=True):
        """Sends an HTML or Markdown file, or a folder's list, with the menu. False leaves the request to http.server."""
        where = unquote(urlsplit(self.path).path).lstrip('/')
        path = self.translate_path(self.path)
        if where == 'docs/index.html':
            return False  # it has the menu itself
        try:
            if os.path.isdir(path):
                if not self.path.endswith('/') or os.path.isfile(os.path.join(path, 'index.html')):
                    return False
                ctype, data = pages.with_menu(where + 'index.html', pages.folder_page(where or '/', path), self.headers)
            else:
                if where.endswith('/') or not where.lower().endswith(('.html', '.htm', '.md')):
                    return False
                with open(path, 'rb') as f:
                    page = pages.with_menu(where, f.read(), self.headers)
                if page is None:
                    return False
                ctype, data = page
        except OSError:
            return False  # http.server gives the error
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        # Always fresh: a copy cached before the menu existed would have none.
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Vary', 'Accept, Sec-Fetch-Dest')
        self.end_headers()
        if body:
            self.wfile.write(data)
        return True

    def do_POST(self):
        if not self._allowed():
            return
        if self.review is None:
            self.send_error(503, 'Builds is not set up')
            return
        review_api.handle_post(self, self.review, self.port)


class Server(ThreadingHTTPServer):
    # On Windows, reusing the address would let a second server share the port, and the work database with it.
    allow_reuse_address = os.name != 'nt'


def work_home(port):
    """The folder of the work database, or None. A trial on another port needs AGENT_WORK_HOME, so it can't touch the real one."""
    return os.environ.get('AGENT_WORK_HOME') or (client.normal_home() if port == NORMAL_PORT else None)


def make_server(root, port, review_config, poll=True):
    """(the server, the first project's service or None). The server's .projects holds every project."""
    config_path = review_config if os.path.isabs(review_config) else os.path.join(root, review_config)
    # Taken before anything is opened, so a second server on the port touches nothing.
    httpd = Server(('127.0.0.1', port), None)
    projects = review = None
    home = work_home(port)
    has_settings = os.path.isfile(config_path)
    if has_settings or os.path.exists(os.path.join(root, '.git')):
        projects = Projects(root, config_path if has_settings else None, home, f'http://127.0.0.1:{port}/dashboard/')
        review = projects.first.service
        if home and review.work and review.work.store:
            client.write_file(os.path.join(home, 'server.json'), json.dumps({'port': port}).encode('utf-8'))
        if poll:
            projects.start()
        else:
            projects.fresh = True
    httpd.projects = projects
    httpd.RequestHandlerClass = functools.partial(DocsHandler, directory=root, review=projects, port=port)
    return httpd, review


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=NORMAL_PORT)
    parser.add_argument('--root', required=True)
    parser.add_argument('--review-config', default='tools/review.config.json',
                        help='Builds config, relative to --root')
    args = parser.parse_args()
    httpd, _ = make_server(os.path.abspath(args.root), args.port, args.review_config)
    with httpd:
        httpd.serve_forever()


if __name__ == '__main__':
    main()
