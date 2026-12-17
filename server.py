#!/usr/bin/env python3
"""bedside-dash server.

A browser can't speak UDP, and WiZ bulbs are controlled by JSON over UDP on
port 38899. So this is a tiny bridge: it serves the dashboard page from web/
on localhost and relays each click to the bulb as a UDP packet. Standard
library only, no installs.

    python3 server.py            # serves http://127.0.0.1:8099
    python3 server.py --port 9000
"""
import argparse
import json
import os
import re
import socket
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

WIZ_PORT = 38899
UDP_TIMEOUT = 1.5

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")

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


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _not_found(self):
        self._send(404, json.dumps({"error": "not found"}))

    def _serve_static(self, name):
        hit = static_file(self.server.web_dir, name)
        if not hit:
            self._not_found()
            return
        path, ctype = hit
        with open(path, "rb") as f:
            body = f.read()
        self._send(200, body, ctype)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/" or path.startswith("/index"):
            self._serve_static("index.html")
        elif path.startswith("/web/"):
            self._serve_static(path[len("/web/"):])
        elif self.path.startswith("/api/discover"):
            self._send(200, json.dumps(discover()))
        else:
            self._not_found()

    def do_POST(self):
        if self.path != "/api/cmd":
            self._not_found()
            return
        n = int(self.headers.get("Content-Length", 0))
        try:
            req = json.loads(self.rfile.read(n).decode())
        except ValueError:
            self._send(400, json.dumps({"error": "bad json"}))
            return
        ip = req.get("ip")
        if not ip:
            self._send(400, json.dumps({"error": "no ip"}))
            return
        method = req.get("method", "setPilot")
        payload = {"method": method, "params": req.get("params", {})}
        # Music mode fires ~8 packets/sec; waiting 1.5s for each reply would
        # jam the queue, so fast commands are sent without waiting.
        fast = bool(req.get("fast"))
        reply = udp_send(ip, payload, expect_reply=not fast)
        self._send(200, json.dumps(reply))

    def log_message(self, *a):
        pass  # quiet


def make_server(bind, port, token, web_dir):
    """Build the server without starting it or printing anything.

    token is accepted for the contract; the ingest route that uses it is T-002.
    """
    srv = ThreadingHTTPServer((bind, port), Handler)
    srv.token = token
    srv.web_dir = web_dir
    return srv


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8099)
    a = p.parse_args()
    srv = make_server("127.0.0.1", a.port, None, WEB_DIR)
    print(f"bedside-dash on http://127.0.0.1:{a.port}  (Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")


if __name__ == "__main__":
    main()
