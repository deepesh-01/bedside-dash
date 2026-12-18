#!/usr/bin/env python3
"""bedside-dash server.

A browser can't speak UDP, and WiZ bulbs are controlled by JSON over UDP on
port 38899. So this is a tiny bridge: it serves the dashboard page from web/
and relays each click to the bulb as a UDP packet. It also takes phone
notifications over the LAN (POST /api/notify, token required) and keeps the
last 50 in memory for the page. Standard library only, no installs.

    python3 server.py                  # dashboard on http://127.0.0.1:8099
    python3 server.py --port 9000
    python3 server.py --show-token     # print the ingest token
    python3 server.py --no-caffeinate  # let the Mac sleep

Only POST /api/notify answers LAN clients. Everything else is loopback only
(see docs/decisions/ADR-003-lan-exposure-model.md).
"""
import argparse
import hmac
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

WIZ_PORT = 38899
UDP_TIMEOUT = 1.5

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
TOKEN_PATH = os.path.expanduser("~/.config/bedside-dash/token")

# Only these file types are ever served from web/.
STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}
# A plain file name: no slashes, no backslashes, no leading dot, no '%'.
SAFE_NAME = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9_.-]*$")

# Access rules: who counts as "this Mac".
LOCAL_IPS = ("127.0.0.1", "::1", "::ffff:127.0.0.1")
LOCAL_HOSTS = ("127.0.0.1", "localhost")

# Ingest limits.
MAX_BODY = 16 * 1024

# LAN connection limits. Only the phone should ever connect from the LAN, and
# it sends one small POST, so these are tight. Loopback is never counted, so a
# LAN flood can't starve the dashboard or the bulb.
LAN_MAX_CONNS = 12          # concurrent LAN connections; extras are closed at once
LAN_DEADLINE = 10.0         # seconds for a whole LAN exchange, start to finish
LAN_DRAIN = MAX_BODY + 4096  # most unread body we swallow for a LAN client
LOCAL_DRAIN = 1024 * 1024
FIELD_LIMITS = (("app", 64), ("title", 200), ("body", 1000))


def udp_send(ip, payload, expect_reply=True):
    """Send one JSON command to a bulb, return its reply dict (or {})."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(UDP_TIMEOUT)
    try:
        s.sendto(json.dumps(payload).encode(), (ip, WIZ_PORT))
        if not expect_reply:
            return {}
        data, _ = s.recvfrom(4096)
        return json.loads(data.decode())
    except (socket.timeout, OSError, ValueError):
        return {}
    finally:
        s.close()


def discover(timeout=2.0):
    """Broadcast getPilot and collect every bulb that answers."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.settimeout(timeout)
    msg = json.dumps({"method": "getPilot", "params": {}}).encode()
    found = {}
    try:
        s.sendto(msg, ("255.255.255.255", WIZ_PORT))
        end = time.time() + timeout
        while time.time() < end:
            try:
                data, addr = s.recvfrom(4096)
            except socket.timeout:
                break
            ip = addr[0]
            try:
                reply = json.loads(data.decode())
            except ValueError:
                continue
            res = reply.get("result", {})
            # Ask for the friendly name / module too.
            cfg = udp_send(ip, {"method": "getSystemConfig", "params": {}})
            cres = cfg.get("result", {})
            found[ip] = {
                "ip": ip,
                "mac": res.get("mac") or cres.get("mac", ""),
                "module": cres.get("moduleName", ""),
                "state": res.get("state"),
                "dimming": res.get("dimming"),
                "temp": res.get("temp"),
                "rgb": [res.get("r"), res.get("g"), res.get("b")],
                "sceneId": res.get("sceneId"),
            }
    finally:
        s.close()
    return list(found.values())


def static_file(web_dir, name):
    """Return (path, content_type) for a servable file in web_dir, else None.

    name is the raw, still percent-encoded segment after /web/. Anything with a
    '%' is refused before decoding, so encoded '..' or '/' can never sneak past.
    """
    if "%" in name or ".." in name or not SAFE_NAME.match(name):
        return None
    ext = os.path.splitext(name)[1].lower()
    ctype = STATIC_TYPES.get(ext)
    if not ctype:
        return None
    root = os.path.realpath(web_dir)
    path = os.path.realpath(os.path.join(root, name))
    # Belt and braces: the resolved file must sit directly in web_dir.
    if os.path.dirname(path) != root or not os.path.isfile(path):
        return None
    return path, ctype


def host_name(host_header):
    """Hostname part of a Host header, lowercased, or None if malformed.

    Handles 'name', 'name:port', '[v6]' and '[v6]:port'.
    """
    if not host_header:
        return None
    h = host_header.strip().lower()
    if h.startswith("["):
        close = h.find("]")
        if close < 0:
            return None
        name, rest = h[1:close], h[close + 1:]
        if ":" not in name:
            return None  # brackets are only for IPv6 literals
    else:
        # A bare IPv6 literal (more than one ':') is not a valid Host.
        if h.count(":") > 1:
            return None
        name, sep, port = h.partition(":")
        rest = sep + port
    if rest and not (rest[0] == ":" and rest[1:].isdigit()):
        return None
    return name or None


def is_local(client_ip, host_header):
    """True only for a loopback client that also named a loopback Host.

    The Host check stops DNS rebinding: a web page on evil.com that resolves
    to 127.0.0.1 still sends 'Host: evil.com'.
    """
    if client_ip not in LOCAL_IPS:
        return False
    return host_name(host_header) in LOCAL_HOSTS


def load_token():
    """Return (token, created). BEDSIDE_TOKEN wins, else the 0600 token file.

    The file is created on first run so the phone config survives restarts.
    """
    env = os.environ.get("BEDSIDE_TOKEN", "").strip()
    if env:
        return env, False
    try:
        with open(TOKEN_PATH) as f:
            tok = f.read().strip()
        if tok:
            return tok, False
    except FileNotFoundError:
        pass
    cfg_dir = os.path.dirname(TOKEN_PATH)
    os.makedirs(cfg_dir, mode=0o700, exist_ok=True)
    os.chmod(cfg_dir, 0o700)  # makedirs leaves an existing, wider dir alone
    tok = secrets.token_urlsafe(24)
    fd = os.open(TOKEN_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)  # in case an empty file already existed wider
        os.write(fd, (tok + "\n").encode())
    finally:
        os.close(fd)
    return tok, True


class NotificationStore:
    """The last `cap` notifications, newest first, in memory only.

    seq goes up on every add, dismiss and clear so the page can skip
    re-rendering when nothing changed. phone_seen is when the phone last
    posted with a good token; it does not touch seq, so a heartbeat never
    forces a re-render. One lock guards everything because handler threads
    run concurrently.
    """

    def __init__(self, cap=50, dedupe_seconds=10, clock=time.time):
        self.cap = cap
        self.dedupe_seconds = dedupe_seconds
        self.clock = clock  # injectable so tests need not sleep
        self._lock = threading.Lock()
        self._items = []   # newest first
        self._recent = {}  # (app, title, body) -> ts it was last stored
        self._next_id = 1
        self._seq = 0
        self._phone_seen = None  # epoch float, or None until the phone posts

    def add(self, app, title, body):
        """Store one item and return its id, or None if it is a duplicate."""
        with self._lock:
            now = self.clock()
            # Forget dedupe keys older than the window so the dict stays small.
            for k in [k for k, t in self._recent.items()
                      if now - t >= self.dedupe_seconds]:
                del self._recent[k]
            key = (app, title, body)
            if key in self._recent:
                return None
            self._recent[key] = now
            nid = self._next_id
            self._next_id += 1
            self._items.insert(0, {"id": nid, "app": app, "title": title,
                                   "body": body, "ts": now})
            del self._items[self.cap:]
            self._seq += 1
            return nid

    def touch(self):
        """Record that the phone just reached us. Leaves seq alone."""
        with self._lock:
            self._phone_seen = self.clock()

    def list(self):
        """Snapshot of seq and items for the GET /api/notifications reply."""
        with self._lock:
            return {"seq": self._seq,
                    "items": [dict(it) for it in self._items]}

    def dismiss(self, nid):
        with self._lock:
            self._items = [it for it in self._items if it["id"] != nid]
            self._seq += 1

    def clear(self, app=None, upto=None):
        """Clear everything, or only one app's group.

        upto limits the clear to ids <= upto, so an item that arrived after
        the page's last poll is not wiped by a clear the user never saw it in.
        """
        with self._lock:
            self._items = [it for it in self._items
                           if not ((app is None or it["app"] == app) and
                                   (upto is None or it["id"] <= upto))]
            self._seq += 1

    @property
    def seq(self):
        with self._lock:
            return self._seq

    @property
    def phone_seen(self):
        with self._lock:
            return self._phone_seen


def normalize(req):
    """Pull app/title/body out of a notify body: strings, truncated."""
    out = []
    for name, limit in FIELD_LIMITS:
        v = req.get(name)
        if v is None:
            v = ""
        elif not isinstance(v, str):
            v = str(v)
        out.append(v[:limit])
    return out


class BadRequest(Exception):
    """Raised while reading a request; carries the status and a fixed message."""

    def __init__(self, code, msg):
        Exception.__init__(self, msg)
        self.code = code
        self.msg = msg


class Handler(BaseHTTPRequestHandler):
    # A stalled client must not pin a thread forever.
    timeout = 15

    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        if ctype == "application/json":
            # Feed replies hold private text: keep them out of the browser's
            # disk cache.
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj))

    def _not_found(self):
        self._json(404, {"error": "not found"})

    def _serve_static(self, name):
        hit = static_file(self.server.web_dir, name)
        if not hit:
            self._not_found()
            return
        path, ctype = hit
        with open(path, "rb") as f:
            body = f.read()
        self._send(200, body, ctype)

    def _read_raw(self):
        """Read the body bytes after the length checks, or raise BadRequest."""
        n = self._body_left
        if n < 0:
            raise BadRequest(400, "bad length")
        if n > MAX_BODY:
            raise BadRequest(413, "too large")
        data = self.rfile.read(n)
        self._body_left = 0
        return data

    def _is_text(self):
        ctype = self.headers.get("Content-Type") or ""
        return ctype.strip().lower().startswith("text/plain")

    def _read_text(self):
        """Parse a text/plain notify body as lines: app, title, then body.

        MacroDroid pastes notification text in unescaped, so a quote or a
        line break would break JSON. The body keeps its own line breaks.
        """
        text = self._read_raw().decode("utf-8", "replace")
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        parts = text.split("\n", 2)
        parts += [""] * (3 - len(parts))
        return {"app": parts[0], "title": parts[1], "body": parts[2]}

    def _read_json(self):
        """Read and parse the body as a JSON object, or raise BadRequest.

        Messages are fixed strings: nothing from the body is ever echoed.
        """
        data = self._read_raw()
        try:
            req = json.loads(data.decode())
        except (ValueError, RecursionError):
            # RecursionError: deeply nested arrays blow the parser's stack.
            raise BadRequest(400, "bad json")
        if not isinstance(req, dict):
            raise BadRequest(400, "bad json")
        return req

    def _drain(self):
        """Swallow any body we did not read before the socket closes.

        Closing with unread data makes the kernel send a reset, and the client
        can lose our 401/403/413 reply. Capped so nobody can stall us long.
        """
        cap = LOCAL_DRAIN if self.client_address[0] in LOCAL_IPS else LAN_DRAIN
        left = min(self._body_left, cap)
        self._body_left = 0
        try:
            while left > 0:
                chunk = self.rfile.read(min(left, 65536))
                if not chunk:
                    break
                left -= len(chunk)
        except OSError:
            pass

    def _token_ok(self):
        want = self.server.token
        if not want:
            return False
        got = self.headers.get("X-Bedside-Token")
        if got is None:
            got = parse_qs(urlsplit(self.path).query).get("token", [None])[0]
        if not got:
            return False
        return hmac.compare_digest(got.encode("utf-8", "replace"),
                                   want.encode("utf-8"))

    def _route(self, method, path):
        """Loopback route for (method, path), or None if there is none."""
        if method == "GET":
            if path == "/" or path.startswith("/index"):
                return lambda: self._serve_static("index.html")
            if path.startswith("/web/"):
                return lambda: self._serve_static(path[len("/web/"):])
            if path.startswith("/api/discover"):
                return lambda: self._json(200, discover())
            if path == "/api/notifications":
                return self._feed
        elif method == "POST":
            if path == "/api/cmd":
                return self._cmd
            if path == "/api/notifications/dismiss":
                return self._dismiss
            if path == "/api/notifications/clear":
                return self._clear
        return None

    def _dispatch(self):
        """Every HTTP method lands here, so the access guard can't be skipped."""
        self.close_connection = True
        try:
            self._body_left = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._body_left = -1
        try:
            path = urlsplit(self.path).path
            if self.command == "POST" and path == "/api/notify":
                self._notify()
                return
            route = self._route(self.command, path)
            if route is None:
                self._not_found()
            elif not is_local(self.client_address[0], self.headers.get("Host")):
                self._json(403, {"error": "forbidden"})
            else:
                route()
        except BadRequest as e:
            self._json(e.code, {"error": e.msg})
        except Exception:
            # Never let a traceback (which could quote item text) reach stderr.
            try:
                self._json(500, {"error": "server error"})
            except Exception:
                pass
        finally:
            if self._body_left > 0:
                self._drain()

    def __getattr__(self, name):
        # BaseHTTPRequestHandler looks up do_<METHOD> and answers 501 if it is
        # missing. Routing every method (HEAD, PUT, OPTIONS, made-up ones)
        # through _dispatch means LAN clients get the guard's 404 instead.
        if name.startswith("do_"):
            return self._dispatch
        raise AttributeError(name)

    def _feed(self):
        store = self.server.store
        reply = store.list()
        reply["phone_seen"] = store.phone_seen
        self._json(200, reply)

    def _notify(self):
        if not self._token_ok():
            raise BadRequest(401, "unauthorized")
        text = self._is_text()
        if text and (self.headers.get("Content-Length") is None or
                     "Transfer-Encoding" in self.headers):
            # A chunked text body would otherwise read as empty and pass as an
            # ignored item. Refuse it unread; _drain must not touch it either.
            self._body_left = 0
            raise BadRequest(411, "length required")
        req = self._read_text() if text else self._read_json()
        # Past the token and the parse, this is the phone: duplicates, empties
        # and pings all count as signs of life.
        self.server.store.touch()
        # Heartbeat. Only a JSON true counts, so "true" or 1 stays an item,
        # and a text body is never a ping.
        if not text and req.get("ping") is True:
            self._json(200, {"ok": True, "ping": True})
            return
        app, title, body = normalize(req)
        # Android 16 posts empty group summaries; they carry nothing to show.
        if not title.strip() and not body.strip():
            self._json(200, {"ok": True, "ignored": True})
            return
        nid = self.server.store.add(app, title, body)
        if nid is None:
            self._json(200, {"ok": True, "duplicate": True})
        else:
            self._json(200, {"ok": True, "id": nid})

    def _dismiss(self):
        nid = self._read_json().get("id")
        if not isinstance(nid, int) or isinstance(nid, bool):
            raise BadRequest(400, "bad id")
        self.server.store.dismiss(nid)
        self._json(200, {"ok": True})

    def _clear(self):
        req = self._read_json()
        app = req.get("app")
        if app is not None and not isinstance(app, str):
            raise BadRequest(400, "bad app")
        upto = req.get("upto")
        # bool is an int subclass, so true would otherwise pass as 1.
        if upto is not None and (not isinstance(upto, int) or
                                 isinstance(upto, bool) or upto < 0):
            raise BadRequest(400, "bad upto")
        self.server.store.clear(app, upto)
        self._json(200, {"ok": True})

    def _cmd(self):
        req = self._read_json()
        ip = req.get("ip")
        if not isinstance(ip, str) or not ip:
            self._json(400, {"error": "no ip"})
            return
        method = req.get("method", "setPilot")
        payload = {"method": method, "params": req.get("params", {})}
        # Music mode fires ~8 packets/sec; waiting 1.5s for each reply would
        # jam the queue, so fast commands are sent without waiting.
        fast = bool(req.get("fast"))
        reply = udp_send(ip, payload, expect_reply=not fast)
        self._json(200, reply)

    def log_message(self, *a):
        pass  # quiet: request lines and errors must never reach the terminal


def cut_off(sock):
    """Deadline hit: shut the socket so any blocked read returns at once."""
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass  # already closed


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, *args, **kwargs):
        ThreadingHTTPServer.__init__(self, *args, **kwargs)
        self._lan_lock = threading.Lock()
        self._lan_active = 0

    def _lan_release(self):
        with self._lan_lock:
            self._lan_active -= 1

    def process_request(self, request, client_address):
        # LAN connections share a few slots. Past that, close the socket here,
        # before a thread exists, so a flood can't use up the threads and fds
        # the loopback dashboard needs.
        if client_address[0] in LOCAL_IPS:
            ThreadingHTTPServer.process_request(self, request, client_address)
            return
        with self._lan_lock:
            full = self._lan_active >= LAN_MAX_CONNS
            if not full:
                self._lan_active += 1
        if full:
            self.shutdown_request(request)
            return
        try:
            ThreadingHTTPServer.process_request(self, request, client_address)
        except BaseException:
            self._lan_release()  # the thread never started, so give the slot back
            raise

    def process_request_thread(self, request, client_address):
        if client_address[0] in LOCAL_IPS:
            ThreadingHTTPServer.process_request_thread(
                self, request, client_address)
            return
        # A per-read timeout alone lets a client drip one byte every few
        # seconds forever, so a LAN exchange also gets a hard wall-clock limit.
        timer = threading.Timer(LAN_DEADLINE, cut_off, (request,))
        timer.daemon = True
        try:
            try:
                timer.start()
            except RuntimeError:
                # No thread for the cutoff: refuse rather than run unguarded.
                self.shutdown_request(request)
                return
            ThreadingHTTPServer.process_request_thread(
                self, request, client_address)
        finally:
            timer.cancel()
            self._lan_release()

    def handle_error(self, request, client_address):
        # The default prints a traceback to stderr, which could carry
        # notification text. Drop it.
        pass


def make_server(bind, port, token, web_dir):
    """Build the server without starting it, printing, or touching ~/.config."""
    srv = Server((bind, port), Handler)
    srv.token = token
    srv.web_dir = web_dir
    srv.store = NotificationStore(cap=50, dedupe_seconds=10)
    return srv


def lan_ip():
    """The Mac's WiFi/Ethernet address, for the ingest URL hint."""
    for iface in ("en0", "en1"):
        try:
            out = subprocess.run(["ipconfig", "getifaddr", iface],
                                 capture_output=True, text=True, timeout=2)
        except (OSError, subprocess.SubprocessError):
            continue
        ip = out.stdout.strip()
        if ip:
            return ip
    return None


def start_caffeinate():
    """Keep the display and system awake until this process exits.

    -w ties caffeinate to our pid, so it goes away even if we are killed.
    """
    try:
        return subprocess.Popen(
            ["caffeinate", "-d", "-i", "-w", str(os.getpid())],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
    except OSError:
        print("caffeinate not found; the Mac may sleep")
        return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8099)
    p.add_argument("--bind", default="0.0.0.0",
                   help="address to listen on (default 0.0.0.0 so the phone can post)")
    p.add_argument("--show-token", action="store_true",
                   help="print the ingest token at startup")
    p.add_argument("--no-caffeinate", action="store_true",
                   help="do not keep the Mac awake")
    a = p.parse_args()

    token, created = load_token()
    srv = make_server(a.bind, a.port, token, WEB_DIR)
    caf = None if a.no_caffeinate else start_caffeinate()

    if a.bind in ("0.0.0.0", "", "::"):
        ingest_host = lan_ip() or "<mac-lan-ip>"
    else:
        ingest_host = a.bind
    print(f"bedside-dash dashboard: http://127.0.0.1:{a.port}")
    print(f"phone ingest URL:       http://{ingest_host}:{a.port}/api/notify")
    if created:
        print(f"new ingest token (saved to {TOKEN_PATH}): {token}")
    elif a.show_token:
        print(f"ingest token: {token}")
    if caf:
        print("caffeinate on: the Mac stays awake while this runs")
    # Flush so the URLs show up even when run.sh redirects stdout to a file.
    print("Ctrl-C to stop", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        srv.server_close()
        if caf:
            caf.terminate()


if __name__ == "__main__":
    main()
