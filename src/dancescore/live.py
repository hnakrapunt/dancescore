"""Local, in-memory player. Only the command line can grant filesystem access."""

import json
import webbrowser
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from threading import Lock

from .library import DanceError, load_yaml
from .preview import open_selection, render


def revision(path):
    try:
        stat = path.stat()
        return stat.st_mtime_ns, stat.st_size, stat.st_ino
    except OSError:
        return None


def server(path=None):
    watched = {}
    version = 0
    current = {}
    lock = Lock()

    def read(source):
        watched[source] = revision(source)
        return load_yaml(source)

    def refresh():
        nonlocal current, version
        with lock:
            if path and (not watched or any(revision(p) != v for p, v in watched.items())):
                watched.clear()
                current = render(path, read)
                version += 1
            return version, current

    class Handler(BaseHTTPRequestHandler):
        def allowed(self):
            host = f"127.0.0.1:{self.server.server_port}"
            return self.headers.get("Host") == host and self.headers.get("Origin") in (
                None,
                f"http://{host}",
            )

        def reply(self, body, mime="application/json", status=200):
            payload = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "SAMEORIGIN")
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            if not self.allowed():
                return self.send_error(403)
            if self.path.partition("?")[0] == "/":
                html = files("dancescore").joinpath("templates/live.html").read_text()
                if path:
                    try:
                        document = load_yaml(path)
                        title = document.get("title") if isinstance(document, dict) else None
                    except (DanceError, RecursionError):
                        title = None
                    html = html.replace("<!-- initial title -->", escape(str(title or path.name)))
                return self.reply(html, "text/html")
            if self.path == "/live":
                number, result = refresh()
                if self.headers.get("X-Dance-Version") == str(number):
                    return self.reply("", status=204)
                return self.reply(json.dumps({"version": number, **result}))
            self.send_error(404)

        def do_POST(self):
            if (
                not self.allowed()
                or self.path != "/open"
                or self.headers.get_content_type() != "application/json"
            ):
                return self.send_error(403)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 8_000_000:
                    raise DanceError("Select up to 8 MB of YAML.")
                selected = json.loads(self.rfile.read(size))
                result = open_selection(selected)
            except (ValueError, RecursionError) as exc:
                result = {"error": str(exc)}
            self.reply(json.dumps(result))

        def log_message(self, *_):
            pass

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)


def play(path, no_browser):
    if path and not path.is_file():
        raise DanceError(f"Cannot open {path}")
    with server(path.absolute() if path else None) as http:
        url = f"http://127.0.0.1:{http.server_port}/"
        print(f"DanceScore  {url}  (Ctrl-C to stop)", flush=True)
        if not no_browser:
            webbrowser.open(url)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
