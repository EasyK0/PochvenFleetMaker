"""Local web server: serves the interface and a small JSON API on 127.0.0.1 only."""
import hashlib
import html
import json
import os
import socket
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .esi import EsiError

PORT = 8766
REDIRECT = f"http://localhost:{PORT}/callback"
HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
UI = Path(__file__).parent / "ui"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/i18n.js": ("i18n.js", "text/javascript"), "/style.css": ("style.css", "text/css")}
DONE_PAGE = "<!doctype html><meta charset=utf-8><title>PochvenFleetMaker</title><body style='background:#100b0b;" \
            "color:#f1e8df;font:18px Segoe UI,sans-serif;text-align:center;padding-top:20vh'>{}</body>"


class App:
    def __init__(self, desk, hotkeys):
        self.desk = desk
        self.hotkeys = hotkeys
        self.logins = {}  # state -> PKCE verifier
        self.last_seen = time.time()

    def post(self, path, body):
        desk, d = self.desk, self.desk.d
        if path == "/api/refresh":
            desk.refresh()
        elif path == "/api/invite":
            ids = [int(i) for i in body.get("ids", [])]
            names = [n.strip() for n in body.get("names", []) if n.strip()]
            found = desk.resolve(names, fresh=True)
            with desk.lock:
                for n in names:
                    if n not in found.values():
                        desk.say("lookup_failed", name=n)
            desk.invite(ids + list(found))
        elif path == "/api/kick":
            desk.kick([int(i) for i in body["ids"]])
        elif path == "/api/action":
            desk.action(body["name"])
        elif path == "/api/group":
            with desk.lock:
                if body.get("ids"):
                    d["groups"][body["name"].strip()[:40]] = [int(i) for i in body["ids"]]
                else:
                    d["groups"].pop(body["name"], None)
                    if d["settings"]["hotkey_group"] == body["name"]:
                        d["settings"]["hotkey_group"] = ""
                desk.store.save()
        elif path == "/api/folder":
            if body.get("do") == "move":
                desk.move_to_folder(int(body["id"]), body.get("from", ""), body.get("to", ""))
            else:
                desk.set_folder(body["name"], body.get("ids"), body.get("old", ""))
        elif path == "/api/layout":
            name = body["name"].strip()[:40]
            if body.get("do") == "save":
                desk.save_layout(name)
            elif body.get("do") == "set":
                desk.set_layout(name, body["squads"], body["pilots"])
                if body.get("old") and body["old"] != name:  # renamed in the designer
                    with desk.lock:
                        d["layouts"].pop(body["old"], None)
                        if d["settings"]["layout"] == body["old"]:
                            d["settings"]["layout"] = name
                        desk.store.save()
            elif body.get("do") == "apply":
                desk.apply_layout(name)
            else:
                with desk.lock:
                    d["layouts"].pop(name, None)
                    if d["settings"]["layout"] == name:
                        d["settings"]["layout"] = ""
                    desk.store.save()
        elif path == "/api/find":
            found = desk.resolve([n.strip() for n in body["names"] if n.strip()], fresh=True)
            return {**self.state(), "found": [{"id": i, "name": desk.name(i)} for i in found]}
        elif path == "/api/settings":
            with desk.lock:
                if "onboarded" in body:
                    d["settings"]["onboarded"] = bool(body["onboarded"])
                for key in ("lang", "client_id", "boss_position", "hotkey_group", "layout"):
                    if key in body:
                        d["settings"][key] = str(body[key]).strip()
                if "hotkeys" in body:
                    d["settings"]["hotkeys"].update({k: str(v) for k, v in body["hotkeys"].items()
                                                     if k in d["settings"]["hotkeys"]})
                    self.hotkeys.set(d["settings"]["hotkeys"])
                desk.store.save()
        elif path == "/api/login":
            url, state, verifier = desk.esi.login_url(desk.client_id(), REDIRECT)
            self.logins[state] = verifier
            webbrowser.open(url)
        elif path == "/api/logout":
            desk.remove_login(int(body["id"]))
        elif path == "/api/history_clear":
            with desk.lock:
                d["history"].clear()
                desk.store.save()
        elif path == "/api/quit":
            threading.Timer(0.2, os._exit, [0]).start()
        else:
            return None
        return self.state()

    def state(self):
        self.last_seen = time.time()
        return {**self.desk.state(), "hotkeys_failed": self.hotkeys.failed}

    def callback(self, query):
        verifier = self.logins.pop(query.get("state", [""])[0], None)
        if not verifier or "code" not in query:
            return "Login failed. Close this tab and try again."
        try:
            self.desk.add_login(self.desk.esi.exchange(self.desk.client_id(), query["code"][0], verifier))
        except EsiError as e:
            return f"Login failed: {e.message}"
        return "Logged in. You can close this tab."


def make_server(app):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, body, kind="application/json"):
            if kind == "application/json":
                version = hashlib.md5(body).hexdigest()[:12]
                if self.command == "GET" and f"v={version}" == urllib.parse.urlparse(self.path).query:
                    status, body = 204, b""  # the page already has exactly this state
            self.send_response(status)
            if kind == "application/json":
                self.send_header("X-State", version)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") not in HOSTS:
                return self.send(403, b"{}")
            url = urllib.parse.urlparse(self.path)
            if url.path in FILES:
                name, kind = FILES[url.path]
                self.send(200, (UI / name).read_bytes(), kind)
            elif url.path == "/api/state":
                self.send(200, json.dumps(app.state()).encode())
            elif url.path == "/callback":
                text = app.callback(urllib.parse.parse_qs(url.query))
                self.send(200, DONE_PAGE.format(html.escape(text)).encode(), "text/html")
            else:
                self.send(404, b"{}")

        def do_POST(self):
            # The custom header cannot be sent by another website without a CORS check we never grant.
            if self.headers.get("Host") not in HOSTS or self.headers.get("X-FleetMaker") != "1":
                return self.send(403, b"{}")
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                result = app.post(self.path, body)
            except (ValueError, KeyError, TypeError, AttributeError):
                return self.send(400, b"{}")
            self.send(200 if result else 404, json.dumps(result or {}).encode())

    return Server(("127.0.0.1", PORT), Handler)


class Server(ThreadingHTTPServer):
    """Owns the port alone. On Windows a reused address lets a second copy of the app bind the same
    port, so the "already running" check in __main__ would never fire."""
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows only
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()
