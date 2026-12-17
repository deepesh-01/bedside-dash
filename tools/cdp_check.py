"""Headless page check over Chrome DevTools Protocol. Stdlib only.

Brave's own --headless --screenshot hangs on this Mac, so this launches Brave headless with
a throwaway profile and a debugging port, loads the page, prints JS exceptions and console
output, evaluates an optional expression, saves a screenshot, and kills Brave.

    python3 tools/cdp_check.py URL OUT.png [--size 1280x800] [--wait 8] [--eval JS]

--eval takes a JS expression; its JSON-serialisable value is printed as PAGE STATE.
Default eval reports whether the page scrolls.
"""
import argparse, base64, json, os, shutil, socket, struct, subprocess, sys, tempfile, time, urllib.request

BRAVE = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
ap = argparse.ArgumentParser()
ap.add_argument("url"); ap.add_argument("out")
ap.add_argument("--size", default="1280x800")
ap.add_argument("--wait", type=float, default=8)
ap.add_argument("--eval", default="({scrollH: document.documentElement.scrollHeight, innerH: innerHeight, "
                "noScroll: document.documentElement.scrollHeight <= innerHeight})")
a = ap.parse_args()
W, H = (int(x) for x in a.size.split("x"))

def free_port():
    t = socket.socket(); t.bind(("127.0.0.1", 0)); n = t.getsockname()[1]; t.close(); return n

port = free_port()
profile = tempfile.mkdtemp(prefix="cdp-profile-")
brave = subprocess.Popen([BRAVE, "--headless=new", "--remote-debugging-port=%d" % port,
                          "--user-data-dir=" + profile, "--no-first-run", "--no-default-browser-check",
                          "--window-size=%d,%d" % (W, H), "about:blank"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(100):
        try:
            tabs = json.load(urllib.request.urlopen("http://127.0.0.1:%d/json/list" % port, timeout=1))
            if any(t["type"] == "page" for t in tabs):
                break
        except OSError:
            pass
        time.sleep(0.2)
    else:
        sys.exit("Brave debugging port never came up")
    url, out = a.url, a.out
    ws_url = [t for t in tabs if t["type"] == "page"][0]["webSocketDebuggerUrl"]
    hostport, path = ws_url[len("ws://"):].split("/", 1)
    host, p = hostport.split(":")
    s = socket.create_connection((host, int(p)))
    key = base64.b64encode(os.urandom(16)).decode()
    s.sendall(("GET /%s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (path, hostport, key)).encode())
    buf = b""
    while b"\r\n\r\n" not in buf:
        buf += s.recv(4096)
    buf = buf.split(b"\r\n\r\n", 1)[1]


    def send(obj):
        data = json.dumps(obj).encode()
        hdr = bytearray([0x81])
        n = len(data)
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126); hdr += struct.pack(">H", n)
        else:
            hdr.append(0x80 | 127); hdr += struct.pack(">Q", n)
        mask = os.urandom(4)
        s.sendall(bytes(hdr) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))


    def readn(n):
        global buf
        while len(buf) < n:
            chunk = s.recv(65536)
            if not chunk:
                raise EOFError
            buf += chunk
        r, buf = buf[:n], buf[n:]
        return r


    def recv():
        msg = b""
        while True:
            b0, b1 = readn(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", readn(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", readn(8))[0]
            msg += readn(n)
            if b0 & 0x80:
                return json.loads(msg.decode())


    events = []
    _id = [0]


    def call(method, params=None, timeout=15):
        _id[0] += 1
        send({"id": _id[0], "method": method, "params": params or {}})
        s.settimeout(timeout)
        while True:
            m = recv()
            if m.get("id") == _id[0]:
                return m
            events.append(m)


    def pump(seconds):
        end = time.time() + seconds
        while time.time() < end:
            s.settimeout(max(0.05, end - time.time()))
            try:
                events.append(recv())
            except socket.timeout:
                break


    call("Runtime.enable"); call("Log.enable"); call("Page.enable")
    call("Emulation.setDeviceMetricsOverride", {"width": W, "height": H, "deviceScaleFactor": 1, "mobile": False})
    call("Page.navigate", {"url": url})
    pump(a.wait)
    check = call("Runtime.evaluate", {"returnByValue": True, "expression": "JSON.stringify(" + a.eval + ")"})
    print("PAGE STATE:", check["result"]["result"].get("value", check["result"]["result"].get("description")))
    shot = call("Page.captureScreenshot", {"format": "png"})
    open(out, "wb").write(base64.b64decode(shot["result"]["data"]))
    errs = 0
    for e in events:
        m = e.get("method")
        if m == "Runtime.exceptionThrown":
            errs += 1; print("EXCEPTION:", json.dumps(e["params"]["exceptionDetails"])[:400])
        elif m == "Runtime.consoleAPICalled":
            print("CONSOLE", e["params"]["type"], [a.get("value", a.get("description")) for a in e["params"]["args"]])
        elif m == "Log.entryAdded":
            en = e["params"]["entry"]
            print("LOG", en["level"], en.get("source"), en.get("text"), en.get("url", ""))
    print("JS EXCEPTIONS:", errs)

finally:
    brave.kill()
    brave.wait()
    shutil.rmtree(profile, ignore_errors=True)
