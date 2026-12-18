"""Tests for server.py, written against the "Interface contract" in
docs/02-architecture.md (task T-003).

Run from the project root:

    python3 -m unittest discover -s tests -v

Every server is built with server.make_server(...) on port 0 and torn down in
cleanup. Nothing here touches ~/.config/bedside-dash; anything written goes to a
temp dir. All notification content is made up.
"""
import contextlib
import hmac
import http.client
import io
import json
import os
import select
import socket
import sys
import tempfile
import threading
import time
import unittest
import uuid
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import server  # noqa: E402

TOKEN = "testtoken"
REAL_WEB_DIR = os.path.join(ROOT, "web")
NO_HOST = object()  # sentinel: send no Host header at all
_DEFAULT = object()

_TMP = None
_TOKEN_PATCH = None


def setUpModule():
    # Belt and braces: if anything ever called load_token(), it would write to
    # a temp dir, never to ~/.config/bedside-dash.
    global _TMP, _TOKEN_PATCH
    _TMP = tempfile.TemporaryDirectory(prefix="bedside-test-")
    _TOKEN_PATCH = mock.patch.object(
        server, "TOKEN_PATH", os.path.join(_TMP.name, "cfg", "token"))
    _TOKEN_PATCH.start()


def tearDownModule():
    _TOKEN_PATCH.stop()
    _TMP.cleanup()


def lan_ipv4():
    """This machine's non-loopback IPv4 address, or None.

    UDP connect() sends no packet; it only asks the kernel which source address
    it would use for that route.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # TEST-NET-1, never actually contacted
        ip = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    if not ip or ip.startswith("127.") or ip.startswith("0."):
        return None
    return ip


@contextlib.contextmanager
def capture_all_output(tmpdir):
    """Capture everything written to stdout/stderr, at the Python level
    (sys.stdout / sys.stderr swapped out) and at the file-descriptor level
    (fds 1 and 2 pointed at temp files). Yields a dict filled on exit with
    'stdout' and 'stderr' strings.
    """
    result = {}
    py_out, py_err = io.StringIO(), io.StringIO()
    for s in (sys.stdout, sys.stderr, sys.__stdout__, sys.__stderr__):
        try:
            s.flush()
        except Exception:
            pass
    saved = {fd: os.dup(fd) for fd in (1, 2)}
    files = {fd: tempfile.TemporaryFile(dir=tmpdir) for fd in (1, 2)}
    for fd, f in files.items():
        os.dup2(f.fileno(), fd)
    try:
        with contextlib.redirect_stdout(py_out), \
                contextlib.redirect_stderr(py_err), \
                mock.patch.object(sys, "__stderr__", py_err), \
                mock.patch.object(sys, "__stdout__", py_out):
            yield result
    finally:
        for s in (sys.stdout, sys.stderr):
            try:
                s.flush()
            except Exception:
                pass
        for fd in (1, 2):
            os.dup2(saved[fd], fd)
            os.close(saved[fd])
        raw = {}
        for fd, f in files.items():
            f.seek(0)
            raw[fd] = f.read().decode("utf-8", "replace")
            f.close()
        result["stdout"] = py_out.getvalue() + raw[1]
        result["stderr"] = py_err.getvalue() + raw[2]


class ServerTestBase(unittest.TestCase):
    """Starts a fresh server per test so the store is always empty."""

    bind = "127.0.0.1"
    web_dir = REAL_WEB_DIR
    connect_addr = "127.0.0.1"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="bedside-test-")
        self.addCleanup(self.tmp.cleanup)
        self.srv = self.start_server(self.bind, self.web_dir)

    def start_server(self, bind, web_dir):
        srv = server.make_server(bind, 0, TOKEN, web_dir)
        t = threading.Thread(target=srv.serve_forever,
                             kwargs={"poll_interval": 0.05}, daemon=True)
        t.start()

        def stop():
            srv.shutdown()
            srv.server_close()
            t.join(5)
        self.addCleanup(stop)
        return srv

    @property
    def port(self):
        return self.srv.server_address[1]

    def request(self, method, path, body=None, headers=None, host=_DEFAULT,
                addr=None, port=None):
        """Send one request with full control over the Host header.

        host=_DEFAULT sends "127.0.0.1:<port>"; host=NO_HOST sends none.
        Returns (status, headers dict lowercased, body bytes).
        """
        addr = addr or self.connect_addr
        port = port or self.port
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        conn = http.client.HTTPConnection(addr, port, timeout=10)
        try:
            conn.putrequest(method, path, skip_host=True,
                            skip_accept_encoding=True)
            if host is _DEFAULT:
                conn.putheader("Host", "127.0.0.1:%d" % port)
            elif host is not NO_HOST:
                conn.putheader("Host", host)
            for k, v in (headers or {}).items():
                conn.putheader(k, v)
            if body is not None:
                conn.putheader("Content-Length", str(len(body)))
            elif method in ("POST", "PUT", "PATCH"):
                conn.putheader("Content-Length", "0")
            conn.endheaders(body)
            resp = conn.getresponse()
            data = resp.read()
            hdrs = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, hdrs, data
        finally:
            conn.close()

    def raw(self, data, addr=None, port=None):
        """Send raw bytes, half-close, and return whatever comes back."""
        s = socket.create_connection((addr or self.connect_addr,
                                      port or self.port), timeout=10)
        try:
            s.sendall(data)
            try:
                s.shutdown(socket.SHUT_WR)
            except OSError:
                pass
            chunks = []
            while True:
                try:
                    c = s.recv(65536)
                except (socket.timeout, OSError):
                    break
                if not c:
                    break
                chunks.append(c)
            return b"".join(chunks)
        finally:
            s.close()

    def notify(self, obj=None, token=TOKEN, raw_body=None, **kw):
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers["X-Bedside-Token"] = token
        body = raw_body if raw_body is not None else json.dumps(obj or {})
        return self.request("POST", "/api/notify", body=body, headers=headers,
                            **kw)

    def notify_json(self, obj, **kw):
        status, _, data = self.notify(obj, **kw)
        self.assertEqual(status, 200, data)
        return json.loads(data)

    def feed(self):
        status, _, data = self.request("GET", "/api/notifications")
        self.assertEqual(status, 200, data)
        return json.loads(data)


# ---------------------------------------------------------------------------
# is_local: pure function truth table
# ---------------------------------------------------------------------------

class IsLocalTruthTable(unittest.TestCase):

    LOCAL = [
        ("127.0.0.1", "127.0.0.1"),
        ("127.0.0.1", "127.0.0.1:8099"),
        ("127.0.0.1", "localhost"),
        ("127.0.0.1", "localhost:8099"),
        ("::1", "127.0.0.1:8099"),
        ("::1", "localhost"),
        ("::ffff:127.0.0.1", "127.0.0.1:8099"),
        ("::ffff:127.0.0.1", "localhost"),
    ]

    NOT_LOCAL = [
        # LAN / non-loopback client IPs, even with a loopback Host.
        ("192.168.1.23", "127.0.0.1:8099"),
        ("192.168.1.23", "localhost"),
        ("10.0.0.7", "127.0.0.1"),
        ("172.16.4.2", "localhost:8099"),
        ("::ffff:192.168.1.23", "127.0.0.1"),
        ("fe80::1", "localhost"),
        ("0.0.0.0", "127.0.0.1"),
        # Contract names only 127.0.0.1 and ::1 as loopback client IPs.
        ("127.0.0.2", "127.0.0.1"),
        # Loopback client, but a foreign or malformed Host (DNS rebinding).
        ("127.0.0.1", "evil.com"),
        ("127.0.0.1", "evil.com:8099"),
        ("127.0.0.1", "127.0.0.1@evil.com"),
        ("127.0.0.1", "127.0.0.1.evil.com"),
        ("127.0.0.1", "localhost.evil.com"),
        ("127.0.0.1", "evil-localhost"),
        ("::1", "evil.com"),
        # [::1] is refused: the server binds IPv4 only.
        ("127.0.0.1", "[::1]"),
        ("127.0.0.1", "[::1]:8099"),
        ("::1", "[::1]:8099"),
        # Missing Host is refused.
        ("127.0.0.1", None),
        ("127.0.0.1", ""),
        ("::1", None),
        # LAN client with a foreign Host.
        ("192.168.1.23", "evil.com"),
        ("192.168.1.23", None),
    ]

    def test_local_pairs(self):
        for ip, host in self.LOCAL:
            with self.subTest(ip=ip, host=host):
                self.assertIs(server.is_local(ip, host), True)

    def test_not_local_pairs(self):
        for ip, host in self.NOT_LOCAL:
            with self.subTest(ip=ip, host=host):
                self.assertIs(server.is_local(ip, host), False)

    def test_is_pure(self):
        # Same inputs, same answer, no state carried between calls.
        for _ in range(3):
            self.assertTrue(server.is_local("127.0.0.1", "localhost"))
            self.assertFalse(server.is_local("127.0.0.1", "evil.com"))
            self.assertFalse(server.is_local("192.168.1.23", "localhost"))


# ---------------------------------------------------------------------------
# NotificationStore, used directly
# ---------------------------------------------------------------------------

class FakeClock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class NotificationStoreTests(unittest.TestCase):

    def test_defaults_match_contract(self):
        st = server.NotificationStore()
        for i in range(60):
            st.add("App", "t%d" % i, "b")
        self.assertEqual(len(st.list()["items"]), 50)

    def test_add_returns_distinct_int_ids_and_list_shape(self):
        st = server.NotificationStore()
        a = st.add("Chat", "Hello", "first made-up body")
        b = st.add("Chat", "Hello", "second made-up body")
        self.assertIsInstance(a, int)
        self.assertIsInstance(b, int)
        self.assertNotEqual(a, b)
        snap = st.list()
        self.assertEqual(set(snap), {"seq", "items"})
        self.assertIsInstance(snap["seq"], int)
        for it in snap["items"]:
            self.assertEqual(set(it), {"id", "app", "title", "body", "ts"})
            self.assertIsInstance(it["ts"], float)

    def test_cap_of_50_drops_oldest_newest_first(self):
        st = server.NotificationStore(cap=50, dedupe_seconds=10)
        ids = [st.add("App", "n%d" % i, "body") for i in range(1, 56)]
        items = st.list()["items"]
        self.assertEqual(len(items), 50)
        self.assertEqual([it["title"] for it in items],
                         ["n%d" % i for i in range(55, 5, -1)])
        self.assertEqual([it["id"] for it in items], list(reversed(ids[5:])))
        kept = {it["id"] for it in items}
        for old in ids[:5]:
            self.assertNotIn(old, kept)

    def test_custom_cap(self):
        st = server.NotificationStore(cap=3)
        for i in range(5):
            st.add("A", "t%d" % i, "")
        self.assertEqual([it["title"] for it in st.list()["items"]],
                         ["t4", "t3", "t2"])

    def test_dedupe_within_10_seconds(self):
        clk = FakeClock()
        st = server.NotificationStore(cap=50, dedupe_seconds=10, clock=clk)
        first = st.add("Mail", "Subject", "Body text")
        self.assertIsNotNone(first)
        clk.t += 9.5
        self.assertIsNone(st.add("Mail", "Subject", "Body text"))
        self.assertEqual(len(st.list()["items"]), 1)
        # A different triple is never a duplicate.
        self.assertIsNotNone(st.add("Mail", "Subject", "Other body"))
        self.assertIsNotNone(st.add("Other", "Subject", "Body text"))
        self.assertIsNotNone(st.add("Mail", "Other", "Body text"))

    def test_dedupe_expires_after_10_seconds(self):
        clk = FakeClock()
        st = server.NotificationStore(cap=50, dedupe_seconds=10, clock=clk)
        a = st.add("Mail", "Subject", "Body text")
        clk.t += 10.5
        b = st.add("Mail", "Subject", "Body text")
        self.assertIsNotNone(b)
        self.assertNotEqual(a, b)
        self.assertEqual(len(st.list()["items"]), 2)

    def test_ts_comes_from_clock_as_float(self):
        clk = FakeClock(1_800_000_123.25)
        st = server.NotificationStore(clock=clk)
        st.add("A", "t", "b")
        self.assertEqual(st.list()["items"][0]["ts"], 1_800_000_123.25)

    def test_seq_goes_up_on_add_dismiss_clear(self):
        st = server.NotificationStore()
        s0 = st.seq
        a = st.add("A", "one", "")
        s1 = st.seq
        self.assertGreater(s1, s0)
        st.add("B", "two", "")
        s2 = st.seq
        self.assertGreater(s2, s1)
        st.dismiss(a)
        s3 = st.seq
        self.assertGreater(s3, s2)
        st.dismiss(987654)  # unknown id
        s4 = st.seq
        self.assertGreater(s4, s3)
        st.clear("B")
        s5 = st.seq
        self.assertGreater(s5, s4)
        st.clear()
        s6 = st.seq
        self.assertGreater(s6, s5)
        self.assertEqual(st.list()["seq"], s6)

    def test_dismiss_known_and_unknown(self):
        st = server.NotificationStore()
        a = st.add("A", "one", "")
        b = st.add("A", "two", "")
        st.dismiss(a)
        self.assertEqual([it["id"] for it in st.list()["items"]], [b])
        st.dismiss(424242)  # must not raise
        self.assertEqual([it["id"] for it in st.list()["items"]], [b])

    def test_clear_all_and_by_app(self):
        st = server.NotificationStore()
        st.add("Chat", "c1", "")
        st.add("Mail", "m1", "")
        st.add("Chat", "c2", "")
        st.clear("Chat")
        self.assertEqual([it["title"] for it in st.list()["items"]], ["m1"])
        st.clear("NoSuchApp")
        self.assertEqual([it["title"] for it in st.list()["items"]], ["m1"])
        st.clear()
        self.assertEqual(st.list()["items"], [])

    def test_thread_safe_concurrent_adds(self):
        st = server.NotificationStore(cap=50)
        seq0 = st.seq
        start = threading.Barrier(8)

        def worker(n):
            start.wait()
            for i in range(100):
                st.add("T%d" % n, "t%d" % i, "")

        ts = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(30)
        snap = st.list()
        self.assertEqual(len(snap["items"]), 50)
        self.assertEqual(len({it["id"] for it in snap["items"]}), 50)
        # The contract only says seq goes up on every add, so 800 adds must
        # raise it by at least 800; the exact value is not promised.
        self.assertGreaterEqual(snap["seq"] - seq0, 800)


# ---------------------------------------------------------------------------
# make_server
# ---------------------------------------------------------------------------

class MakeServerTests(unittest.TestCase):

    def test_make_server_prints_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            with capture_all_output(d) as out:
                srv = server.make_server("127.0.0.1", 0, TOKEN, REAL_WEB_DIR)
                srv.server_close()
        self.assertEqual(out["stdout"], "")
        self.assertEqual(out["stderr"], "")


# ---------------------------------------------------------------------------
# POST /api/notify: token, sizes, parsing, truncation, dedupe, ignore
# ---------------------------------------------------------------------------

class NotifyAuthTests(ServerTestBase):

    def test_header_token_accepted(self):
        r = self.notify_json({"app": "Chat", "title": "Hi", "body": "made up"})
        self.assertEqual(set(r), {"ok", "id"})
        self.assertIs(r["ok"], True)
        self.assertIsInstance(r["id"], int)

    def test_query_token_accepted(self):
        status, _, data = self.request(
            "POST", "/api/notify?token=" + TOKEN,
            body={"app": "Chat", "title": "Query", "body": "made up"})
        self.assertEqual(status, 200, data)
        self.assertIsInstance(json.loads(data)["id"], int)

    def test_missing_token_401(self):
        status, _, _ = self.notify({"title": "x", "body": "y"}, token=None)
        self.assertEqual(status, 401)
        self.assertEqual(self.feed()["items"], [])

    def test_wrong_token_401(self):
        for bad in ("wrong", "testtoke", "testtoken2", "TESTTOKEN", " "):
            with self.subTest(token=bad):
                status, _, _ = self.notify({"title": "x", "body": "y"},
                                           token=bad)
                self.assertEqual(status, 401)
        status, _, _ = self.request("POST", "/api/notify?token=wrong",
                                    body={"title": "x", "body": "y"})
        self.assertEqual(status, 401)
        self.assertEqual(self.feed()["items"], [])

    def test_empty_token_401(self):
        status, _, _ = self.notify({"title": "x", "body": "y"}, token="")
        self.assertEqual(status, 401)
        status, _, _ = self.request("POST", "/api/notify?token=",
                                    body={"title": "x", "body": "y"})
        self.assertEqual(status, 401)

    def test_non_ascii_token_header_is_401_not_500(self):
        for bad in (b"t\xc3\xb6k\xc3\xa9n", b"\xff\xfe\xfd", b"testtoken\xe9"):
            with self.subTest(token=bad):
                status, _, data = self.notify({"title": "x", "body": "y"},
                                              token=bad)
                self.assertEqual(status, 401, data)

    def test_non_ascii_token_query_is_401_not_500(self):
        for q in ("%C3%A9", "%FF", "testtoken%E9"):
            with self.subTest(query=q):
                status, _, data = self.request(
                    "POST", "/api/notify?token=" + q,
                    body={"title": "x", "body": "y"})
                self.assertEqual(status, 401, data)

    def test_compare_digest_used_for_token(self):
        real = hmac.compare_digest
        # server does `import hmac` and calls hmac.compare_digest, so patch
        # the attribute on the module object server sees.
        self.assertIs(server.hmac, hmac)
        with mock.patch.object(server.hmac, "compare_digest",
                               wraps=real) as spy:
            status, _, _ = self.notify({"title": "ok", "body": "b"})
            self.assertEqual(status, 200)
            self.assertTrue(spy.called, "compare_digest not called on a "
                                        "correct token")
            spy.reset_mock()
            status, _, _ = self.notify({"title": "ok2", "body": "b"},
                                       token="wrongtoken")
            self.assertEqual(status, 401)
            self.assertTrue(spy.called, "compare_digest not called on a "
                                        "wrong token")
            spy.reset_mock()
            status, _, _ = self.request("POST", "/api/notify?token=" + TOKEN,
                                        body={"title": "ok3", "body": "b"})
            self.assertEqual(status, 200)
            self.assertTrue(spy.called, "compare_digest not called on a "
                                        "query-string token")

    def test_token_decides_via_compare_digest(self):
        # If compare_digest says no, a correct token must still be refused:
        # proves the decision is made by compare_digest, not by ==.
        with mock.patch.object(server.hmac, "compare_digest",
                               return_value=False):
            status, _, _ = self.notify({"title": "x", "body": "y"})
        self.assertEqual(status, 401)

    def test_notify_works_from_any_host_header(self):
        # The LAN route needs only the token; Host is irrelevant.
        for host in ("evil.com", "192.168.1.23:8099", NO_HOST):
            with self.subTest(host=host):
                status, _, data = self.notify(
                    {"app": "A", "title": "host %r" % (host,), "body": "b"},
                    host=host)
                self.assertEqual(status, 200, data)


class NotifyBodyTests(ServerTestBase):

    def test_bad_json_400(self):
        for raw in ('{"title": ', "not json", "", "{'title': 'x'}",
                    b"\xff\xfe\x00garbage"):
            with self.subTest(raw=raw):
                status, _, _ = self.notify(raw_body=raw)
                self.assertEqual(status, 400)
        self.assertEqual(self.feed()["items"], [])

    def test_413_above_16_kib(self):
        filler = "x" * (16 * 1024)
        body = json.dumps({"app": "A", "title": "big", "body": filler})
        self.assertGreater(len(body.encode()), 16 * 1024)
        status, _, _ = self.notify(raw_body=body)
        self.assertEqual(status, 413)
        self.assertEqual(self.feed()["items"], [])

    def test_413_one_byte_over(self):
        base = json.dumps({"app": "A", "title": "edge", "body": ""})
        pad = 16 * 1024 + 1 - len(base)
        body = json.dumps({"app": "A", "title": "edge", "body": "y" * pad})
        self.assertEqual(len(body.encode()), 16 * 1024 + 1)
        status, _, _ = self.notify(raw_body=body)
        self.assertEqual(status, 413)

    def test_exactly_16_kib_accepted(self):
        base = json.dumps({"app": "A", "title": "edge", "body": ""})
        pad = 16 * 1024 - len(base)
        body = json.dumps({"app": "A", "title": "edge", "body": "y" * pad})
        self.assertEqual(len(body.encode()), 16 * 1024)
        status, _, data = self.notify(raw_body=body)
        self.assertEqual(status, 200, data)

    def test_truncation_64_200_1000(self):
        self.notify_json({"app": "a" * 100, "title": "t" * 300,
                          "body": "b" * 2000})
        it = self.feed()["items"][0]
        self.assertEqual(it["app"], "a" * 64)
        self.assertEqual(it["title"], "t" * 200)
        self.assertEqual(it["body"], "b" * 1000)

    def test_truncation_counts_characters_not_bytes(self):
        self.notify_json({"app": "é" * 100, "title": "中" * 300,
                          "body": "ü" * 2000})
        it = self.feed()["items"][0]
        self.assertEqual(it["app"], "é" * 64)
        self.assertEqual(it["title"], "中" * 200)
        self.assertEqual(it["body"], "ü" * 1000)

    def test_values_at_limit_unchanged(self):
        self.notify_json({"app": "a" * 64, "title": "t" * 200,
                          "body": "b" * 1000})
        it = self.feed()["items"][0]
        self.assertEqual((len(it["app"]), len(it["title"]), len(it["body"])),
                         (64, 200, 1000))

    def test_missing_fields_become_empty_and_extra_ignored(self):
        self.notify_json({"title": "Only a title", "extra": "ignored",
                          "priority": 5})
        it = self.feed()["items"][0]
        self.assertEqual(set(it), {"id", "app", "title", "body", "ts"})
        self.assertEqual(it["app"], "")
        self.assertEqual(it["title"], "Only a title")
        self.assertEqual(it["body"], "")

    def test_empty_item_ignored(self):
        for obj in ({"app": "Sys", "title": "", "body": ""},
                    {"app": "Sys", "title": "   ", "body": "\n\t "},
                    {"app": "Sys"},
                    {}):
            with self.subTest(obj=obj):
                seq0 = self.feed()["seq"]
                r = self.notify_json(obj)
                self.assertEqual(r, {"ok": True, "ignored": True})
                f = self.feed()
                self.assertEqual(f["items"], [])
                self.assertEqual(f["seq"], seq0)

    def test_title_only_or_body_only_is_stored(self):
        self.assertIn("id", self.notify_json({"app": "A", "title": "T"}))
        self.assertIn("id", self.notify_json({"app": "A", "body": "B"}))
        self.assertEqual(len(self.feed()["items"]), 2)

    def test_duplicate_within_10s(self):
        obj = {"app": "Chat", "title": "Same", "body": "same made-up text"}
        first = self.notify_json(obj)
        self.assertIn("id", first)
        second = self.notify_json(obj)
        self.assertEqual(second, {"ok": True, "duplicate": True})
        self.assertEqual(len(self.feed()["items"]), 1)
        third = self.notify_json(dict(obj, body="different made-up text"))
        self.assertIn("id", third)
        self.assertEqual(len(self.feed()["items"]), 2)

    def test_dedupe_window_via_server_store_clock(self):
        clk = FakeClock()
        self.srv.store = server.NotificationStore(cap=50, dedupe_seconds=10,
                                                  clock=clk)
        obj = {"app": "Chat", "title": "Later", "body": "again"}
        self.assertIn("id", self.notify_json(obj))
        clk.t += 9
        self.assertEqual(self.notify_json(obj),
                         {"ok": True, "duplicate": True})
        clk.t += 2  # 11 s after the first
        self.assertIn("id", self.notify_json(obj))
        self.assertEqual(len(self.feed()["items"]), 2)


# ---------------------------------------------------------------------------
# Loopback feed routes
# ---------------------------------------------------------------------------

class FeedRouteTests(ServerTestBase):

    def test_empty_feed_shape(self):
        f = self.feed()
        # Contract (T-018): the reply also carries phone_seen, null at start.
        self.assertEqual(set(f), {"seq", "items", "phone_seen"})
        self.assertIsInstance(f["seq"], int)
        self.assertEqual(f["items"], [])
        self.assertIsNone(f["phone_seen"])

    def test_item_shape_and_ts(self):
        before = time.time()
        r = self.notify_json({"app": "Chat", "title": "Shape", "body": "b"})
        after = time.time()
        it = self.feed()["items"][0]
        self.assertEqual(set(it), {"id", "app", "title", "body", "ts"})
        self.assertEqual(it["id"], r["id"])
        self.assertIsInstance(it["ts"], float)
        self.assertGreaterEqual(it["ts"], before - 1)
        self.assertLessEqual(it["ts"], after + 1)

    def test_cap_50_newest_first_over_http(self):
        for i in range(1, 56):
            self.notify_json({"app": "Bulk", "title": "n%d" % i, "body": ""})
        items = self.feed()["items"]
        self.assertEqual(len(items), 50)
        self.assertEqual([it["title"] for it in items],
                         ["n%d" % i for i in range(55, 5, -1)])
        ids = [it["id"] for it in items]
        self.assertEqual(ids, sorted(ids, reverse=True))

    def test_seq_increments_over_http(self):
        s0 = self.feed()["seq"]
        a = self.notify_json({"app": "A", "title": "one", "body": ""})["id"]
        s1 = self.feed()["seq"]
        self.assertGreater(s1, s0)
        self.notify_json({"app": "B", "title": "two", "body": ""})
        s2 = self.feed()["seq"]
        self.assertGreater(s2, s1)
        self.assertEqual(self.request("POST", "/api/notifications/dismiss",
                                      body={"id": a})[0], 200)
        s3 = self.feed()["seq"]
        self.assertGreater(s3, s2)
        self.assertEqual(self.request("POST", "/api/notifications/dismiss",
                                      body={"id": 99999})[0], 200)
        s4 = self.feed()["seq"]
        self.assertGreater(s4, s3)
        self.assertEqual(self.request("POST", "/api/notifications/clear",
                                      body={"app": "B"})[0], 200)
        s5 = self.feed()["seq"]
        self.assertGreater(s5, s4)
        self.assertEqual(self.request("POST", "/api/notifications/clear",
                                      body={})[0], 200)
        s6 = self.feed()["seq"]
        self.assertGreater(s6, s5)
        # A read does not move seq.
        self.assertEqual(self.feed()["seq"], s6)

    def test_dismiss_known_id(self):
        a = self.notify_json({"app": "A", "title": "keep", "body": ""})["id"]
        b = self.notify_json({"app": "A", "title": "drop", "body": ""})["id"]
        status, _, data = self.request("POST", "/api/notifications/dismiss",
                                       body={"id": b})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data), {"ok": True})
        self.assertEqual([it["id"] for it in self.feed()["items"]], [a])

    def test_dismiss_unknown_id_is_not_an_error(self):
        self.notify_json({"app": "A", "title": "stay", "body": ""})
        status, _, data = self.request("POST", "/api/notifications/dismiss",
                                       body={"id": 123456})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data), {"ok": True})
        self.assertEqual(len(self.feed()["items"]), 1)

    def test_clear_all(self):
        for app in ("Chat", "Mail", "Chat"):
            self.notify_json({"app": app, "title": app + str(time.time()),
                              "body": ""})
        status, _, data = self.request("POST", "/api/notifications/clear",
                                       body={})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data), {"ok": True})
        self.assertEqual(self.feed()["items"], [])

    def test_clear_by_app(self):
        self.notify_json({"app": "Chat", "title": "c1", "body": ""})
        self.notify_json({"app": "Mail", "title": "m1", "body": ""})
        self.notify_json({"app": "Chat", "title": "c2", "body": ""})
        status, _, data = self.request("POST", "/api/notifications/clear",
                                       body={"app": "Chat"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data), {"ok": True})
        items = self.feed()["items"]
        self.assertEqual([(it["app"], it["title"]) for it in items],
                         [("Mail", "m1")])


# ---------------------------------------------------------------------------
# Access rules over HTTP from loopback
# ---------------------------------------------------------------------------

class LoopbackAccessTests(ServerTestBase):

    ROUTES = [
        ("GET", "/", None),
        ("GET", "/web/style.css", None),
        ("GET", "/api/notifications", None),
        ("POST", "/api/notifications/dismiss", {"id": 1}),
        ("POST", "/api/notifications/clear", {}),
    ]

    def test_loopback_hosts_allowed(self):
        for host in ("127.0.0.1", "127.0.0.1:%d" % self.port, "localhost",
                     "localhost:%d" % self.port):
            with self.subTest(host=host):
                status, _, _ = self.request("GET", "/api/notifications",
                                            host=host)
                self.assertEqual(status, 200)

    def test_bad_hosts_get_403_on_loopback_routes(self):
        self.notify_json({"app": "A", "title": "guarded", "body": ""})
        for host in ("evil.com", "evil.com:%d" % self.port, "[::1]",
                     "[::1]:%d" % self.port, "127.0.0.1@evil.com",
                     "localhost.evil.com", NO_HOST):
            for method, path, body in self.ROUTES:
                with self.subTest(host=host, method=method, path=path):
                    status, _, data = self.request(method, path, body=body,
                                                   host=host)
                    self.assertEqual(status, 403, data)
        # Nothing was dismissed or cleared by the refused calls.
        self.assertEqual(len(self.feed()["items"]), 1)

    def test_other_methods_have_no_side_effects(self):
        """HEAD, PUT, OPTIONS, DELETE, PATCH and a made-up method.

        On loopback the contract fixes no status for these; they must not be
        200, must not be a 5xx, and must not change the store.
        """
        self.notify_json({"app": "A", "title": "survivor", "body": "b"})
        before = self.feed()
        token_hdr = {"X-Bedside-Token": TOKEN}
        targets = [
            ("/api/notify", {"app": "A", "title": "sneak", "body": "b"},
             token_hdr),
            ("/api/notifications/clear", {}, {}),
            ("/api/notifications/dismiss", {"id": before["items"][0]["id"]},
             {}),
            ("/api/notifications", None, {}),
            ("/api/cmd", {"ip": "192.0.2.1", "params": {}}, {}),
        ]
        for method in ("HEAD", "PUT", "OPTIONS", "DELETE", "PATCH", "FOO"):
            for path, body, hdrs in targets:
                with self.subTest(method=method, path=path):
                    status, _, data = self.request(method, path, body=body,
                                                   headers=hdrs)
                    self.assertNotEqual(status, 200)
                    self.assertLess(status, 500, data)
                    self.assertNotIn(b"Traceback", data)
        after = self.feed()
        self.assertEqual(after, before)

    def test_get_on_post_routes_is_not_a_side_effect(self):
        self.notify_json({"app": "A", "title": "x", "body": ""})
        before = self.feed()
        for path in ("/api/notifications/clear", "/api/notifications/dismiss",
                     "/api/notify?token=" + TOKEN):
            with self.subTest(path=path):
                status, _, _ = self.request("GET", path)
                self.assertNotEqual(status, 200)
                self.assertLess(status, 500)
        self.assertEqual(self.feed(), before)


# ---------------------------------------------------------------------------
# Static files
# ---------------------------------------------------------------------------

class StaticTests(ServerTestBase):

    def test_root_and_assets_served(self):
        status, hdrs, data = self.request("GET", "/")
        self.assertEqual(status, 200)
        with open(os.path.join(REAL_WEB_DIR, "index.html"), "rb") as f:
            self.assertEqual(data, f.read())
        for name in sorted(os.listdir(REAL_WEB_DIR)):
            ext = os.path.splitext(name)[1]
            if ext not in (".html", ".css", ".js", ".svg", ".png", ".ico"):
                continue
            with self.subTest(name=name):
                status, _, data = self.request("GET", "/web/" + name)
                self.assertEqual(status, 200)
                with open(os.path.join(REAL_WEB_DIR, name), "rb") as f:
                    self.assertEqual(data, f.read())

    def test_traversal_to_server_py_is_404(self):
        with open(os.path.join(ROOT, "server.py"), "rb") as f:
            src_marker = b"def make_server"
            self.assertIn(src_marker, f.read())
        for path in ("/web/../server.py",
                     "/web/%2e%2e/server.py",
                     "/web/%2E%2E/server.py",
                     "/web/%2e%2e%2fserver.py",
                     "/web/..%2fserver.py",
                     "/web/..%2Fserver.py",
                     "/web/%252e%252e%252fserver.py",
                     "/web/..\\server.py",
                     "/web/....//server.py",
                     "/web//server.py",
                     "/web/./../server.py",
                     "/web/../../../../etc/passwd",
                     "/web//etc/passwd",
                     "/web/%2fetc%2fpasswd",
                     "/../server.py",
                     "/server.py"):
            with self.subTest(path=path):
                status, _, data = self.request("GET", path)
                self.assertEqual(status, 404, data[:200])
                self.assertNotIn(src_marker, data)
                self.assertNotIn(b"root:", data)


class StaticTempDirTests(ServerTestBase):
    """A temp web dir with a servable-extension file just outside it, so a
    traversal can't hide behind the .py extension filter."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="bedside-web-")
        self.addCleanup(self.tmp.cleanup)
        self.webdir = os.path.join(self.tmp.name, "web")
        os.mkdir(self.webdir)
        os.mkdir(os.path.join(self.webdir, "sub"))
        with open(os.path.join(self.webdir, "ok.js"), "w") as f:
            f.write("// ok-inside\n")
        with open(os.path.join(self.webdir, "index.html"), "w") as f:
            f.write("<p>index-inside</p>\n")
        with open(os.path.join(self.webdir, "sub", "nested.js"), "w") as f:
            f.write("// nested-inside\n")
        with open(os.path.join(self.webdir, "notes.txt"), "w") as f:
            f.write("txt-inside\n")
        with open(os.path.join(self.webdir, "app.py"), "w") as f:
            f.write("print('py-inside')\n")
        with open(os.path.join(self.tmp.name, "secret.js"), "w") as f:
            f.write("// SECRET-OUTSIDE\n")
        self.srv = self.start_server("127.0.0.1", self.webdir)

    def test_inside_file_served(self):
        status, _, data = self.request("GET", "/web/ok.js")
        self.assertEqual(status, 200)
        self.assertEqual(data, b"// ok-inside\n")

    def test_traversal_with_allowed_extension_404(self):
        for path in ("/web/../secret.js",
                     "/web/%2e%2e/secret.js",
                     "/web/%2e%2e%2fsecret.js",
                     "/web/..%2fsecret.js",
                     "/web/%2E%2E%2Fsecret.js",
                     "/web/sub/../../secret.js",
                     "/web/sub/%2e%2e/%2e%2e/secret.js"):
            with self.subTest(path=path):
                status, _, data = self.request("GET", path)
                self.assertEqual(status, 404)
                self.assertNotIn(b"SECRET-OUTSIDE", data)

    def test_subdirectory_404(self):
        for path in ("/web/sub/nested.js", "/web/sub%2fnested.js",
                     "/web/sub/"):
            with self.subTest(path=path):
                status, _, data = self.request("GET", path)
                self.assertEqual(status, 404)
                self.assertNotIn(b"nested-inside", data)

    def test_disallowed_extension_404(self):
        for path in ("/web/notes.txt", "/web/app.py", "/web/missing.js",
                     "/web/"):
            with self.subTest(path=path):
                status, _, _ = self.request("GET", path)
                self.assertEqual(status, 404)


# ---------------------------------------------------------------------------
# Nothing reaches stdout or stderr
# ---------------------------------------------------------------------------

class NoOutputTests(ServerTestBase):

    def _exercise(self, marker):
        """Fire every kind of request that carries the marker. Returns the
        statuses seen, for sanity checks after capture ends."""
        seen = {}
        valid = {"app": "App-" + marker, "title": "Title " + marker,
                 "body": "Body " + marker}
        seen["valid"] = self.notify(valid)[0]
        seen["dup"] = self.notify(valid)[0]
        seen["bad_json"] = self.notify(raw_body='{"title": "%s' % marker)[0]
        seen["bad_utf8"] = self.notify(
            raw_body=b"\xff\xfe" + marker.encode() + b"\xc3")[0]
        seen["not_object"] = self.notify(raw_body=json.dumps([marker]))[0]
        seen["deep"] = self.notify(
            raw_body="[" * 7000 + json.dumps(marker) + "]" * 7000)[0]
        seen["too_big"] = self.notify(
            {"title": marker, "body": marker * 2000})[0]
        seen["no_token"] = self.notify(valid, token=None)[0]
        seen["bad_token"] = self.notify(valid, token=marker)[0]
        seen["query"] = self.request(
            "POST", "/api/notify?token=wrong&x=" + marker, body=valid)[0]
        seen["path404"] = self.request("GET", "/" + marker)[0]
        seen["host403"] = self.request("GET", "/api/notifications",
                                       host=marker + ".evil.com")[0]
        seen["dismiss_bad"] = self.request(
            "POST", "/api/notifications/dismiss", body={"id": marker})[0]
        seen["clear_bad"] = self.request(
            "POST", "/api/notifications/clear", body={"app": [marker]})[0]
        seen["clear_json"] = self.request(
            "POST", "/api/notifications/clear", body='{"app": "%s' % marker)[0]
        seen["put"] = self.request("PUT", "/api/notify", body=valid,
                                   headers={"X-Bedside-Token": TOKEN})[0]
        # Raw, malformed requests.
        port = self.port
        self.raw(("%s garbage line\r\n\r\n" % marker).encode())
        self.raw(("POST /api/notify HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n"
                  "X-Bedside-Token: %s\r\nContent-Length: -5\r\n\r\n%s"
                  % (port, TOKEN, marker)).encode())
        self.raw(("POST /api/notify HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n"
                  "X-Bedside-Token: %s\r\nContent-Length: abc\r\n\r\n%s"
                  % (port, TOKEN, marker)).encode())
        self.raw(("POST /api/notify HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n"
                  "X-Bedside-Token: %s\r\nContent-Length: 5000\r\n\r\n"
                  '{"title": "%s"' % (port, TOKEN, marker)).encode())
        self.raw(("GET /api/notifications HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n"
                  "X-%s: %s\r\n" % (port, marker, "v" * 70000)).encode())
        return seen

    def test_marker_never_on_stdout_or_stderr(self):
        marker = "ZQXMARK" + uuid.uuid4().hex
        with capture_all_output(self.tmp.name) as out:
            seen = self._exercise(marker)
            time.sleep(0.3)  # let handler threads finish
        # Sanity: the valid post really was stored (so the marker was live).
        self.assertEqual(seen["valid"], 200)
        titles = [it["title"] for it in self.feed()["items"]]
        self.assertIn("Title " + marker, titles)
        self.assertNotIn(marker, out["stdout"])
        self.assertNotIn(marker, out["stderr"])
        self.assertNotIn("Traceback", out["stderr"])
        self.assertEqual(out["stdout"], "")
        self.assertEqual(out["stderr"], "")

    def test_handler_exception_writes_no_traceback(self):
        marker = "ZQXBOOM" + uuid.uuid4().hex

        class BoomStore:
            seq = 0

            def _boom(self, *a, **k):
                raise RuntimeError("store failed on " + marker)
            add = list = dismiss = clear = _boom

        def boom_discover(*a, **k):
            raise RuntimeError("discover failed on " + marker)

        statuses = {}
        with capture_all_output(self.tmp.name) as out:
            self.srv.store = BoomStore()
            statuses["notify"] = self.notify(
                {"app": marker, "title": marker, "body": marker})[0]
            statuses["list"] = self.request("GET", "/api/notifications")[0]
            statuses["dismiss"] = self.request(
                "POST", "/api/notifications/dismiss", body={"id": 1})[0]
            statuses["clear"] = self.request(
                "POST", "/api/notifications/clear", body={"app": marker})[0]
            with mock.patch.object(server, "discover", boom_discover):
                statuses["discover"] = self.request("GET", "/api/discover")[0]
            # An exception that escapes the handler entirely reaches the
            # server's handle_error hook.
            with mock.patch.object(server.Handler, "parse_request",
                                   side_effect=RuntimeError(
                                       "parse failed on " + marker)):
                try:
                    self.request("GET", "/api/notifications")
                except (http.client.HTTPException, OSError):
                    pass
            time.sleep(0.3)
        for k, v in statuses.items():
            with self.subTest(route=k):
                self.assertNotEqual(v, 200)
        self.assertNotIn(marker, out["stdout"])
        self.assertNotIn(marker, out["stderr"])
        self.assertNotIn("Traceback", out["stderr"])
        self.assertNotIn("Traceback", out["stdout"])
        self.assertEqual(out["stderr"], "")


# ---------------------------------------------------------------------------
# Optional: a real non-loopback client, via this machine's LAN IP
# ---------------------------------------------------------------------------

class LanClientTests(ServerTestBase):
    bind = "0.0.0.0"

    def setUp(self):
        self.lan = lan_ipv4()
        if not self.lan:
            self.skipTest("no non-loopback IPv4 address on this machine")
        super().setUp()
        self.connect_addr = self.lan

    def test_client_ip_is_really_not_loopback(self):
        # Guard against a false pass: the server must see the LAN IP.
        seen = []
        orig = server.is_local

        def spy(ip, host):
            seen.append(ip)
            return orig(ip, host)
        with mock.patch.object(server, "is_local", spy):
            self.request("GET", "/api/notifications")
        self.assertTrue(seen)
        self.assertNotIn(seen[0], ("127.0.0.1", "::1", "::ffff:127.0.0.1"))

    def test_lan_get_notifications_403(self):
        for host in ("127.0.0.1:%d" % self.port, "localhost",
                     "%s:%d" % (self.lan, self.port)):
            with self.subTest(host=host):
                status, _, data = self.request("GET", "/api/notifications",
                                               host=host)
                self.assertEqual(status, 403, data)

    def test_lan_other_loopback_routes_403(self):
        host = "127.0.0.1:%d" % self.port
        for method, path, body in LoopbackAccessTests.ROUTES:
            with self.subTest(method=method, path=path):
                status, _, _ = self.request(method, path, body=body, host=host)
                self.assertEqual(status, 403)

    def test_lan_notify_with_token_200(self):
        status, _, data = self.notify(
            {"app": "Phone", "title": "From LAN", "body": "made up"},
            host="%s:%d" % (self.lan, self.port))
        self.assertEqual(status, 200, data)
        self.assertIsInstance(json.loads(data)["id"], int)
        items = self.srv.store.list()["items"]
        self.assertEqual([it["title"] for it in items], ["From LAN"])

    def test_lan_notify_without_token_401(self):
        status, _, _ = self.notify({"title": "x", "body": "y"}, token=None)
        self.assertEqual(status, 401)
        self.assertEqual(self.srv.store.list()["items"], [])

    def test_lan_other_methods_and_routes_404(self):
        hdrs = {"X-Bedside-Token": TOKEN}
        body = {"app": "A", "title": "sneak", "body": "b"}
        for method in ("HEAD", "PUT", "OPTIONS", "DELETE", "PATCH", "FOO"):
            for path in ("/api/notify", "/api/notifications",
                         "/api/notifications/clear", "/"):
                with self.subTest(method=method, path=path):
                    status, _, _ = self.request(method, path, body=body,
                                                headers=hdrs)
                    self.assertEqual(status, 404)
        for path in ("/api/notify", "/no/such/route", "/api/nothing"):
            with self.subTest(method="GET", path=path):
                status, _, _ = self.request("GET", path)
                self.assertEqual(status, 404)
        self.assertEqual(self.srv.store.list()["items"], [])


# ---------------------------------------------------------------------------
# LAN connection limits (T-010): cap, deadline, slot release.
# The constants are shrunk by patching the module attributes; server.py reads
# LAN_MAX_CONNS and LAN_DEADLINE at call time, so the patch takes effect.
# ---------------------------------------------------------------------------

def _is_closed_now(s):
    """Read whatever is ready on s. True if the peer closed or reset it."""
    try:
        data = s.recv(65536)
    except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
        return True
    except socket.timeout:
        return False
    except OSError:
        return True
    return data == b""


def wait_for_closes(socks, timeout):
    """Watch socks for up to timeout seconds. Returns {index: seconds from
    the call until the server closed that socket}."""
    t0 = time.monotonic()
    end = t0 + timeout
    closed = {}
    while len(closed) < len(socks):
        left = end - time.monotonic()
        if left <= 0:
            break
        live = [s for i, s in enumerate(socks) if i not in closed]
        ready, _, _ = select.select(live, [], [], left)
        for s in ready:
            if _is_closed_now(s):
                closed[socks.index(s)] = time.monotonic() - t0
    return closed


class LanLimitTests(ServerTestBase):
    bind = "0.0.0.0"
    CAP = 3
    DEADLINE = 30.0  # long by default so only the cap closes anything

    def setUp(self):
        self.lan = lan_ipv4()
        if not self.lan:
            self.skipTest("no non-loopback IPv4 address on this machine")
        # Patch before the server starts; the cleanup that undoes it runs
        # after the server is stopped (cleanups are LIFO).
        for name, value in (("LAN_MAX_CONNS", self.CAP),
                            ("LAN_DEADLINE", self.DEADLINE)):
            p = mock.patch.object(server, name, value)
            p.start()
            self.addCleanup(p.stop)
        super().setUp()
        self.connect_addr = self.lan

    def lan_sock(self):
        s = socket.create_connection((self.lan, self.port), timeout=5)
        self.addCleanup(s.close)
        return s

    def notify_request(self, title):
        body = json.dumps({"app": "Phone", "title": title,
                           "body": "made up"}).encode()
        head = ("POST /api/notify HTTP/1.1\r\n"
                "Host: %s:%d\r\n"
                "X-Bedside-Token: %s\r\n"
                "Content-Type: application/json\r\n"
                "Content-Length: %d\r\n"
                "Connection: close\r\n\r\n"
                % (self.lan, self.port, TOKEN, len(body)))
        return head.encode() + body

    @staticmethod
    def read_status(s):
        """Read to EOF and return the HTTP status, or None if the server
        closed or reset without answering."""
        chunks = []
        try:
            while True:
                c = s.recv(65536)
                if not c:
                    break
                chunks.append(c)
        except (OSError, socket.timeout):
            pass
        data = b"".join(chunks)
        if not data.startswith(b"HTTP/"):
            return None
        return int(data.split(b" ", 2)[1])

    def test_over_cap_lan_closed_while_loopback_answers(self):
        socks = [self.lan_sock() for _ in range(self.CAP + 2)]
        closed = wait_for_closes(socks, 1.0)
        self.assertEqual(sorted(closed), [self.CAP, self.CAP + 1],
                         "expected exactly the 2 over-cap LAN connections "
                         "to be closed by the server; closed=%r" % closed)
        # The cap slots are all held, yet loopback is not counted.
        status, _, data = self.request("GET", "/api/notifications",
                                       addr="127.0.0.1")
        self.assertEqual(status, 200, data)
        self.assertEqual(json.loads(data)["items"], [])
        # The held LAN connections are still open after the loopback request.
        still = wait_for_closes(socks[:self.CAP], 0.2)
        self.assertEqual(still, {})

    def test_slow_lan_connection_cut_at_deadline(self):
        deadline = 1.5
        give_up = deadline + 3.0  # far below the 15 s per-read timeout
        with mock.patch.object(server, "LAN_DEADLINE", deadline):
            s = self.lan_sock()
            t0 = time.monotonic()
            s.sendall(b"GET /api/notifications HTTP/1.1\r\n"
                      b"Host: 127.0.0.1\r\nX-Drip: ")
            # Drip one byte every 0.25 s, so a per-read timeout never fires;
            # only a wall-clock deadline can end this connection.
            closed_at = None
            while time.monotonic() - t0 < give_up:
                ready, _, _ = select.select([s], [], [], 0.25)
                if ready and _is_closed_now(s):
                    closed_at = time.monotonic() - t0
                    break
                try:
                    s.send(b"a")
                except OSError:
                    closed_at = time.monotonic() - t0
                    break
        self.assertIsNotNone(closed_at,
                             "slow LAN connection still open after %.1f s"
                             % give_up)
        self.assertGreaterEqual(closed_at, deadline - 0.3)
        self.assertLessEqual(closed_at, deadline + 1.5)

    def fresh_round(self, tag):
        """Hold CAP fresh LAN connections at once, then POST on each.
        Returns (statuses, titles)."""
        socks = [self.lan_sock() for _ in range(self.CAP)]
        titles = ["%s-%d-%s" % (tag, i, uuid.uuid4().hex[:8])
                  for i in range(self.CAP)]
        for s, t in zip(socks, titles):
            try:
                s.sendall(self.notify_request(t))
            except OSError:
                pass
        statuses = [self.read_status(s) for s in socks]
        for s in socks:
            s.close()
        return statuses, titles

    def assert_round_served(self, tag):
        # Slot release happens just after the client sees the close, so give
        # the server a short, bounded moment. A leaked slot never frees, so
        # this cannot hide a leak.
        end = time.monotonic() + 3.0
        while True:
            statuses, titles = self.fresh_round(tag)
            if statuses == [200] * self.CAP or time.monotonic() > end:
                break
            time.sleep(0.1)
        self.assertEqual(statuses, [200] * self.CAP,
                         "fresh LAN connections refused after a flood")
        stored = {it["title"] for it in self.srv.store.list()["items"]}
        for t in titles:
            self.assertIn(t, stored)

    def test_no_leaked_slots_after_flood(self):
        with mock.patch.object(server, "LAN_DEADLINE", 1.0):
            # Flood 1: partial headers, the cap slots get cut at the
            # deadline and the extras are refused.
            flood = [self.lan_sock() for _ in range(self.CAP + 2)]
            for s in flood:
                try:
                    s.sendall(b"POST /api/notify HTTP/1.1\r\nHost: x\r\n")
                except OSError:
                    pass
            closed = wait_for_closes(flood, 3.0)
            self.assertEqual(len(closed), self.CAP + 2,
                             "flood connections not all closed: %r" % closed)
            for s in flood:
                s.close()
            # Flood 2: idle connections the client drops itself.
            for _ in range(self.CAP + 2):
                self.lan_sock().close()
            # Every slot must be free again: CAP concurrent connections are
            # accepted and served, twice over (served connections release too).
            self.assert_round_served("a")
            self.assert_round_served("b")


# ---------------------------------------------------------------------------
# Clear with `upto` (T-013 contract, tests T-016). An item is removed when it
# matches `app` (if given) and has id <= upto (if given). Missing or null upto
# means no limit. A bad upto is 400 {"error": "bad upto"} and moves nothing.
# ---------------------------------------------------------------------------

def _ids(items):
    return [it["id"] for it in items]


class NotificationStoreUptoTests(unittest.TestCase):

    def fill(self, st, apps):
        """Add one item per entry in apps, in order. Returns their ids."""
        return [st.add(app, "u%d" % i, "made up") for i, app in
                enumerate(apps)]

    def test_upto_without_app_keeps_newer(self):
        st = server.NotificationStore()
        ids = self.fill(st, ["A", "B", "A", "B", "A"])
        seq0 = st.seq
        st.clear(upto=ids[2])
        # ids[2] itself is removed (id <= upto); the two newer ones stay.
        self.assertEqual(_ids(st.list()["items"]), [ids[4], ids[3]])
        self.assertGreater(st.seq, seq0)

    def test_upto_with_app_removes_only_that_apps_older_items(self):
        st = server.NotificationStore()
        ids = self.fill(st, ["A", "B", "A", "B", "A", "A"])
        st.clear("A", upto=ids[4])
        items = st.list()["items"]
        # A ids[0], ids[2], ids[4] go (ids[4] == upto); A ids[5] is newer and
        # stays; B is untouched on both sides of upto.
        self.assertEqual(_ids(items), [ids[5], ids[3], ids[1]])
        self.assertEqual([it["app"] for it in items], ["A", "B", "B"])

    def test_upto_boundary_is_inclusive(self):
        st = server.NotificationStore()
        ids = self.fill(st, ["A", "A"])
        st.clear(upto=ids[0])
        self.assertEqual(_ids(st.list()["items"]), [ids[1]])
        st.clear("A", upto=ids[1])
        self.assertEqual(st.list()["items"], [])

    def test_upto_zero_removes_nothing_but_bumps_seq(self):
        st = server.NotificationStore()
        ids = self.fill(st, ["A", "B"])
        seq0 = st.seq
        st.clear(upto=0)
        self.assertEqual(_ids(st.list()["items"]), [ids[1], ids[0]])
        seq1 = st.seq
        self.assertGreater(seq1, seq0)
        st.clear("A", upto=0)
        self.assertEqual(_ids(st.list()["items"]), [ids[1], ids[0]])
        self.assertGreater(st.seq, seq1)

    def test_upto_above_every_id_clears_like_no_limit(self):
        st = server.NotificationStore()
        ids = self.fill(st, ["A", "B", "A"])
        st.clear("A", upto=ids[-1] + 1000)
        self.assertEqual(_ids(st.list()["items"]), [ids[1]])
        st.clear(upto=ids[-1] + 1000)
        self.assertEqual(st.list()["items"], [])

    def test_upto_none_is_unchanged_behaviour(self):
        st = server.NotificationStore()
        ids = self.fill(st, ["A", "B", "A"])
        seq0 = st.seq
        st.clear("A", upto=None)
        self.assertEqual(_ids(st.list()["items"]), [ids[1]])
        self.assertGreater(st.seq, seq0)
        self.fill(st, ["C", "D"])
        seq1 = st.seq
        st.clear(upto=None)
        self.assertEqual(st.list()["items"], [])
        self.assertGreater(st.seq, seq1)


class ClearUptoRouteTests(ServerTestBase):

    def clear(self, body):
        status, _, data = self.request("POST", "/api/notifications/clear",
                                       body=body)
        return status, data

    def post_items(self, apps):
        return [self.notify_json({"app": app, "title": "r%d" % i,
                                  "body": "made up"})["id"]
                for i, app in enumerate(apps)]

    def assert_ok(self, body):
        status, data = self.clear(body)
        self.assertEqual(status, 200, data)
        self.assertEqual(json.loads(data), {"ok": True})

    def test_upto_without_app_keeps_newer(self):
        ids = self.post_items(["A", "B", "A", "B", "A"])
        seq0 = self.feed()["seq"]
        self.assert_ok({"upto": ids[2]})
        f = self.feed()
        self.assertEqual(_ids(f["items"]), [ids[4], ids[3]])
        self.assertGreater(f["seq"], seq0)

    def test_upto_with_app_removes_only_that_apps_older_items(self):
        ids = self.post_items(["A", "B", "A", "B", "A", "A"])
        self.assert_ok({"app": "A", "upto": ids[4]})
        items = self.feed()["items"]
        self.assertEqual(_ids(items), [ids[5], ids[3], ids[1]])
        self.assertEqual([it["app"] for it in items], ["A", "B", "B"])

    def test_item_arriving_after_last_poll_survives(self):
        # The page's flow: poll, a new item lands, then the user clears with
        # upto = the newest id the page had seen.
        self.post_items(["Chat", "Chat"])
        seen = max(_ids(self.feed()["items"]))
        late = self.notify_json({"app": "Chat", "title": "late",
                                 "body": "made up"})["id"]
        self.assert_ok({"app": "Chat", "upto": seen})
        self.assertEqual(_ids(self.feed()["items"]), [late])

    def test_upto_zero_removes_nothing_but_bumps_seq(self):
        ids = self.post_items(["A", "B"])
        for body in ({"upto": 0}, {"app": "A", "upto": 0}):
            with self.subTest(body=body):
                seq0 = self.feed()["seq"]
                self.assert_ok(body)
                f = self.feed()
                self.assertEqual(_ids(f["items"]), [ids[1], ids[0]])
                self.assertGreater(f["seq"], seq0)

    def test_null_or_missing_upto_is_unchanged_behaviour(self):
        cases = [({"app": "A", "upto": None}, ["B"]),
                 ({"app": "A"}, ["B"]),
                 ({"upto": None}, []),
                 ({}, [])]
        for body, left in cases:
            with self.subTest(body=body):
                self.srv.store = server.NotificationStore()
                self.post_items(["A", "B", "A"])
                seq0 = self.feed()["seq"]
                self.assert_ok(body)
                f = self.feed()
                self.assertEqual([it["app"] for it in f["items"]], left)
                self.assertGreater(f["seq"], seq0)

    def test_bad_upto_400_and_no_side_effect(self):
        self.post_items(["A", "B", "A"])
        bad = [True, False, -1, "5", 1.5, {"n": 1}, [3]]
        for value in bad:
            for extra in ({}, {"app": "A"}):
                body = dict(extra, upto=value)
                with self.subTest(body=body):
                    before = self.feed()
                    status, data = self.clear(body)
                    self.assertEqual(status, 400, data)
                    self.assertEqual(json.loads(data), {"error": "bad upto"})
                    self.assertEqual(self.feed(), before)


# ---------------------------------------------------------------------------
# LAN drain cap (T-016). A LAN client that announces a huge body gets its
# 401/413 and is cut off after about LAN_DRAIN (contract: about 20 KiB), not
# after LOCAL_DRAIN (1 MiB). Loopback still drains up to 1 MiB, so a loopback
# body between the two gets a clean 413 and a FIN, not a reset.
#
# Measured by how many body bytes the client could push before the server's
# reset (EPIPE / ECONNRESET). Kernel buffers add to that count, so both ends
# get small fixed buffers (the accepted socket inherits SO_RCVBUF from the
# listening socket). With 16 KiB buffers this machine measured about 40-57 KB
# for the real cap and about 1.06 MB with a 1 MiB cap.
# ---------------------------------------------------------------------------

CONTRACT_LAN_DRAIN = 20 * 1024   # "at most about 20 KiB"
CONTRACT_LOCAL_DRAIN = 1024 * 1024
SOCK_BUF = 16 * 1024
DRAIN_SLACK = 128 * 1024         # buffers on both ends plus in-flight data


def _status_of(resp):
    if not resp.startswith(b"HTTP/"):
        return None
    return int(resp.split(b" ", 2)[1])


class LanDrainTests(ServerTestBase):
    bind = "0.0.0.0"
    HUGE = 5 * 1024 * 1024
    LIMIT = CONTRACT_LAN_DRAIN + DRAIN_SLACK

    def setUp(self):
        self.lan = lan_ipv4()
        if not self.lan:
            self.skipTest("no non-loopback IPv4 address on this machine")
        super().setUp()
        self.srv.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF,
                                   SOCK_BUF)
        self.connect_addr = self.lan

    def stream_huge_post(self, token):
        """Announce HUGE bytes, then stream the body until the server cuts
        the connection. Returns (bytes_sent, send_error, response_bytes)."""
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(s.close)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SOCK_BUF)
        s.settimeout(5)
        s.connect((self.lan, self.port))
        head = ("POST /api/notify HTTP/1.1\r\nHost: %s:%d\r\n"
                "Content-Type: application/json\r\n%s"
                "Content-Length: %d\r\n\r\n"
                % (self.lan, self.port,
                   "X-Bedside-Token: %s\r\n" % TOKEN if token else "",
                   self.HUGE))
        s.sendall(head.encode())
        s.setblocking(False)
        chunk = b"x" * 4096
        sent, err, resp, eof = 0, None, b"", False
        # Stop well past LOCAL_DRAIN so a wrong cap shows its real size.
        stop_at = 2 * CONTRACT_LOCAL_DRAIN
        end = time.monotonic() + 10
        while sent < stop_at and time.monotonic() < end:
            r, w, _ = select.select([] if eof else [s], [s], [], 1.0)
            if r:
                try:
                    d = s.recv(65536)
                    resp += d
                    eof = not d
                except BlockingIOError:
                    pass
                except OSError as e:
                    err = e
                    break
            if w:
                try:
                    sent += s.send(chunk)
                except BlockingIOError:
                    pass
                except OSError as e:
                    err = e
                    break
        # Collect any reply still buffered.
        s.setblocking(True)
        s.settimeout(1)
        try:
            while not eof:
                d = s.recv(65536)
                resp += d
                eof = not d
        except OSError:
            pass
        return sent, err, resp

    def check(self, token, allowed):
        sent, err, resp = self.stream_huge_post(token)
        self.assertIn(_status_of(resp), allowed, resp[:200])
        self.assertIsNotNone(err, "server never cut the connection; sent "
                                  "%d bytes" % sent)
        self.assertIsInstance(err, (BrokenPipeError, ConnectionResetError,
                                    ConnectionAbortedError), repr(err))
        self.assertLessEqual(sent, self.LIMIT,
                             "LAN client pushed %d body bytes before the "
                             "close; cap should be about %d" %
                             (sent, CONTRACT_LAN_DRAIN))

    def test_lan_huge_body_with_token_413_then_cut(self):
        self.check(True, (413,))

    def test_lan_huge_body_without_token_401_or_413_then_cut(self):
        self.check(False, (401, 413))


class LoopbackDrainTests(ServerTestBase):
    """A loopback body above the LAN cap and below LOCAL_DRAIN is drained
    in full, so the reply arrives cleanly and the close is a FIN.

    Small buffers on both ends keep most of the body unsent until the server
    reads it, so a server that stopped reading early resets the client
    mid-send instead of racing a FIN against the reset."""

    SIZE = 512 * 1024

    def setUp(self):
        super().setUp()
        self.srv.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF,
                                   SOCK_BUF)

    def post_big(self, token):
        self.assertGreater(self.SIZE, CONTRACT_LAN_DRAIN + DRAIN_SLACK)
        self.assertLess(self.SIZE, CONTRACT_LOCAL_DRAIN)
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(s.close)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SOCK_BUF)
        s.settimeout(10)
        s.connect(("127.0.0.1", self.port))
        head = ("POST /api/notify HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n"
                "Content-Type: application/json\r\n%s"
                "Content-Length: %d\r\n\r\n"
                % (self.port,
                   "X-Bedside-Token: %s\r\n" % TOKEN if token else "",
                   self.SIZE))
        resp, err = b"", None
        try:
            s.sendall(head.encode() + b"x" * self.SIZE)
            while True:
                d = s.recv(65536)
                if not d:
                    break
                resp += d
        except OSError as e:
            err = e
        return resp, err

    def check(self, token, want):
        resp, err = self.post_big(token)
        self.assertIsNone(err, "loopback client got %r instead of a clean "
                               "close" % (err,))
        self.assertEqual(_status_of(resp), want, resp[:200])
        head, _, body = resp.partition(b"\r\n\r\n")
        m = [ln for ln in head.split(b"\r\n")
             if ln.lower().startswith(b"content-length:")]
        self.assertEqual(len(m), 1, head)
        self.assertEqual(len(body), int(m[0].split(b":", 1)[1]))

    def test_loopback_big_body_with_token_clean_413(self):
        self.check(True, 413)

    def test_loopback_big_body_without_token_clean_401(self):
        self.check(False, 401)


# ---------------------------------------------------------------------------
# phone_seen and the {"ping": true} heartbeat (T-020, contract from T-018)
# ---------------------------------------------------------------------------

class PhoneSeenTests(ServerTestBase):
    """phone_seen in GET /api/notifications and ping in POST /api/notify.

    The store is swapped for one on a FakeClock (the contract's clock= hook),
    so every update lands on a known value.
    """

    START = 1_800_000_000.0

    def setUp(self):
        super().setUp()
        self.clk = FakeClock(self.START)
        self.srv.store = server.NotificationStore(cap=50, dedupe_seconds=10,
                                                  clock=self.clk)

    def seen(self):
        f = self.feed()
        self.assertIn("phone_seen", f)
        return f["phone_seen"]

    def tick(self, by=5.0):
        self.clk.t += by
        return self.clk.t

    def assert_seen(self, want):
        got = self.seen()
        self.assertIsInstance(got, float)
        self.assertEqual(got, want)

    # --- null at start -----------------------------------------------------

    def test_null_at_start(self):
        status, _, data = self.request("GET", "/api/notifications")
        self.assertEqual(status, 200, data)
        f = json.loads(data)
        self.assertIn("phone_seen", f)
        self.assertIsNone(f["phone_seen"])
        # Reading the feed is not a sign of the phone.
        self.assertIsNone(self.seen())

    def test_real_clock_value_is_epoch_float(self):
        # The default make_server store uses the wall clock.
        srv = self.start_server("127.0.0.1", REAL_WEB_DIR)
        port = srv.server_address[1]
        before = time.time()
        status, _, data = self.notify({"ping": True}, port=port)
        after = time.time()
        self.assertEqual(status, 200, data)
        status, _, data = self.request(
            "GET", "/api/notifications", port=port,
            host="127.0.0.1:%d" % port)
        self.assertEqual(status, 200, data)
        seen = json.loads(data)["phone_seen"]
        self.assertIsInstance(seen, float)
        self.assertGreaterEqual(seen, before - 1)
        self.assertLessEqual(seen, after + 1)

    # --- updates on every valid-token notify --------------------------------

    def test_updates_on_stored_notify_without_extra_seq(self):
        t = self.tick()
        r = self.notify_json({"app": "Chat", "title": "Hi", "body": "made up"})
        self.assertIn("id", r)
        self.assert_seen(t)
        # Only the add bumped seq: 0 -> 1.
        self.assertEqual(self.feed()["seq"], 1)

    def test_updates_on_duplicate_without_bumping_seq(self):
        obj = {"app": "Chat", "title": "Same", "body": "made up"}
        self.notify_json(obj)
        seq0 = self.feed()["seq"]
        t = self.tick(1.0)  # inside the 10 s dedupe window
        self.assertEqual(self.notify_json(obj),
                         {"ok": True, "duplicate": True})
        self.assert_seen(t)
        self.assertEqual(self.feed()["seq"], seq0)

    def test_updates_on_ignored_empty_without_bumping_seq(self):
        t = self.tick()
        self.assertEqual(self.notify_json({"app": "Sys", "title": " ",
                                           "body": ""}),
                         {"ok": True, "ignored": True})
        self.assert_seen(t)
        f = self.feed()
        self.assertEqual(f["seq"], 0)
        self.assertEqual(f["items"], [])

    def test_updates_on_ping(self):
        t = self.tick()
        self.assertEqual(self.notify_json({"ping": True}),
                         {"ok": True, "ping": True})
        self.assert_seen(t)

    def test_increases_across_each_kind(self):
        obj = {"app": "Chat", "title": "Seq", "body": "made up"}
        steps = [
            ("stored", obj, "id"),
            ("duplicate", obj, "duplicate"),
            ("ignored", {"app": "Sys"}, "ignored"),
            ("ping", {"ping": True}, "ping"),
        ]
        last = None
        for name, body, key in steps:
            with self.subTest(step=name):
                t = self.tick(1.0)
                self.assertIn(key, self.notify_json(body))
                got = self.seen()
                self.assertEqual(got, t)
                if last is not None:
                    self.assertGreater(got, last)
                last = got

    def test_query_token_ping_updates(self):
        t = self.tick()
        status, _, data = self.request(
            "POST", "/api/notify?token=" + TOKEN, body={"ping": True},
            headers={"Content-Type": "application/json"})
        self.assertEqual(status, 200, data)
        self.assertEqual(json.loads(data), {"ok": True, "ping": True})
        self.assert_seen(t)

    # --- no update on rejected requests ------------------------------------

    def rejected_requests(self):
        """(label, callable returning status, expected status)."""
        ping = {"ping": True}
        item = {"app": "A", "title": "t", "body": "b"}
        big = json.dumps({"app": "A", "title": "big",
                          "body": "x" * (16 * 1024)})
        return [
            ("missing token ping", lambda: self.notify(ping, token=None), 401),
            ("missing token item", lambda: self.notify(item, token=None), 401),
            ("wrong token ping", lambda: self.notify(ping, token="nope"), 401),
            ("wrong token item", lambda: self.notify(item, token="nope"), 401),
            ("empty token", lambda: self.notify(ping, token=""), 401),
            ("wrong query token", lambda: self.request(
                "POST", "/api/notify?token=nope", body=ping), 401),
            ("bad json", lambda: self.notify(raw_body='{"ping": '), 400),
            ("not json", lambda: self.notify(raw_body="ping"), 400),
            ("json array", lambda: self.notify(raw_body="[true]"), 400),
            ("too large", lambda: self.notify(raw_body=big), 413),
            ("too large, bad token",
             lambda: self.notify(raw_body=big, token="nope"), 401),
        ]

    def test_rejected_requests_leave_null(self):
        for label, send, want in self.rejected_requests():
            with self.subTest(case=label):
                self.tick()
                status, _, data = send()
                self.assertEqual(status, want, data)
                self.assertIsNone(self.seen())

    def test_rejected_requests_leave_value_unchanged(self):
        t0 = self.tick()
        self.notify_json({"ping": True})
        self.assert_seen(t0)
        for label, send, want in self.rejected_requests():
            with self.subTest(case=label):
                self.tick()
                status, _, data = send()
                self.assertEqual(status, want, data)
                self.assertEqual(self.seen(), t0)

    def test_loopback_routes_do_not_update(self):
        self.notify_json({"app": "A", "title": "x", "body": ""})
        t0 = self.seen()
        for method, path, body in (
                ("GET", "/api/notifications", None),
                ("POST", "/api/notifications/dismiss", {"id": 999}),
                ("POST", "/api/notifications/clear", {"upto": 0})):
            with self.subTest(method=method, path=path):
                self.tick()
                status, _, data = self.request(method, path, body=body)
                self.assertEqual(status, 200, data)
                self.assertEqual(self.seen(), t0)

    # --- ping semantics ----------------------------------------------------

    def test_ping_stores_nothing_and_keeps_seq(self):
        reply = self.notify_json({"ping": True})
        self.assertEqual(reply, {"ok": True, "ping": True})
        f = self.feed()
        self.assertEqual(f["items"], [])
        self.assertEqual(f["seq"], 0)

    def test_ping_with_items_present_keeps_seq_and_items(self):
        self.notify_json({"app": "Chat", "title": "keep", "body": "made up"})
        before = self.feed()
        for _ in range(3):
            self.tick()
            self.assertEqual(self.notify_json({"ping": True}),
                             {"ok": True, "ping": True})
        after = self.feed()
        self.assertEqual(after["seq"], before["seq"])
        self.assertEqual(after["items"], before["items"])

    def test_ping_ignores_other_fields(self):
        reply = self.notify_json({"ping": True, "title": "x"})
        self.assertEqual(reply, {"ok": True, "ping": True})
        reply = self.notify_json({"ping": True, "app": "Chat",
                                  "title": "made up", "body": "words"})
        self.assertEqual(reply, {"ok": True, "ping": True})
        f = self.feed()
        self.assertEqual(f["items"], [])
        self.assertEqual(f["seq"], 0)

    def test_ping_does_not_seed_dedupe(self):
        # A ping carrying fields must not leave a dedupe key behind, so the
        # same text sent as a real notification right after is stored.
        obj = {"app": "Chat", "title": "x", "body": "y"}
        self.assertEqual(self.notify_json(dict(obj, ping=True)),
                         {"ok": True, "ping": True})
        self.tick(1.0)
        r = self.notify_json(obj)
        self.assertIn("id", r)
        self.assertEqual([it["title"] for it in self.feed()["items"]], ["x"])

    def test_only_json_true_is_a_ping(self):
        # Each of these is a normal body: with a title it is stored.
        for i, val in enumerate(("true", 1, 1.0, "yes", False, None, [True],
                                 {"v": True})):
            with self.subTest(ping=val):
                seq0 = self.feed()["seq"]
                t = self.tick()
                title = "not a ping %d" % i
                r = self.notify_json({"ping": val, "app": "B", "title": title})
                self.assertNotIn("ping", r)
                self.assertIsInstance(r.get("id"), int, r)
                f = self.feed()
                self.assertEqual(f["items"][0]["title"], title)
                self.assertEqual(f["seq"], seq0 + 1)
                # Still a valid-token post, so phone_seen moves.
                self.assertEqual(f["phone_seen"], t)

    def test_non_true_ping_alone_is_an_ignored_empty(self):
        for val in ("true", 1, 1.0):
            with self.subTest(ping=val):
                t = self.tick()
                r = self.notify_json({"ping": val})
                self.assertEqual(r, {"ok": True, "ignored": True})
                f = self.feed()
                self.assertEqual(f["items"], [])
                self.assertEqual(f["seq"], 0)
                self.assertEqual(f["phone_seen"], t)


class PhoneSeenLanTests(ServerTestBase):
    """Ping and phone_seen from a real non-loopback client."""
    bind = "0.0.0.0"

    def setUp(self):
        self.lan = lan_ipv4()
        if not self.lan:
            self.skipTest("no non-loopback IPv4 address on this machine")
        super().setUp()
        self.connect_addr = self.lan
        self.clk = FakeClock(1_800_000_000.0)
        self.srv.store = server.NotificationStore(cap=50, dedupe_seconds=10,
                                                  clock=self.clk)

    def loopback_feed(self):
        status, _, data = self.request("GET", "/api/notifications",
                                       addr="127.0.0.1")
        self.assertEqual(status, 200, data)
        return json.loads(data)

    def test_lan_ping_works(self):
        self.assertIsNone(self.loopback_feed()["phone_seen"])
        self.clk.t += 5
        status, _, data = self.notify({"ping": True},
                                      host="%s:%d" % (self.lan, self.port))
        self.assertEqual(status, 200, data)
        self.assertEqual(json.loads(data), {"ok": True, "ping": True})
        f = self.loopback_feed()
        self.assertEqual(f["phone_seen"], self.clk.t)
        self.assertEqual(f["items"], [])
        self.assertEqual(f["seq"], 0)

    def test_lan_ping_without_token_401_no_update(self):
        status, _, _ = self.notify({"ping": True}, token=None)
        self.assertEqual(status, 401)
        status, _, _ = self.notify({"ping": True}, token="nope")
        self.assertEqual(status, 401)
        self.assertIsNone(self.loopback_feed()["phone_seen"])

    def test_lan_get_403_does_not_update(self):
        for host in ("127.0.0.1:%d" % self.port,
                     "%s:%d" % (self.lan, self.port)):
            with self.subTest(host=host, start="null"):
                status, _, data = self.request("GET", "/api/notifications",
                                               host=host)
                self.assertEqual(status, 403, data)
                self.assertIsNone(self.loopback_feed()["phone_seen"])
        self.notify_json({"ping": True})
        t0 = self.clk.t
        for host in ("127.0.0.1:%d" % self.port,
                     "%s:%d" % (self.lan, self.port)):
            with self.subTest(host=host, start="set"):
                self.clk.t += 5
                status, _, data = self.request("GET", "/api/notifications",
                                               host=host)
                self.assertEqual(status, 403, data)
                self.assertEqual(self.loopback_feed()["phone_seen"], t0)


# ---------------------------------------------------------------------------
# Plain-text notify body (T-025, spec from T-024 in tracking/BACKLOG.md).
# A Content-Type starting with text/plain (any parameters, any case) makes
# POST /api/notify read the body as lines: CRLF and CR become LF, bytes are
# decoded as UTF-8 with errors="replace", line 1 is app, line 2 is title and
# the rest is body. Everything after that is the JSON path's: limits, empty
# ignored, dedupe, phone_seen, reply shape. Token, size and LAN rules come
# before the body is read. A text body is never a ping.
# ---------------------------------------------------------------------------

TEXT_TYPES = ("text/plain", "text/plain; charset=utf-8",
              "text/plain;charset=UTF-8", "TEXT/PLAIN", "Text/Plain",
              "Text/Plain; Charset=utf-8", "TEXT/PLAIN; CHARSET=UTF-8",
              "text/plain; format=flowed")
# Anything that does not start with text/plain, plus no header at all (None).
JSON_TYPES = (None, "application/json", "application/json; charset=utf-8",
              "APPLICATION/JSON", "text/html", "text/csv",
              "application/x-www-form-urlencoded", "application/octet-stream",
              "application/json; note=text/plain")


class TextNotifyBase(ServerTestBase):
    """Store on a FakeClock so phone_seen, ts and dedupe are exact."""

    START = 1_800_000_000.0

    def setUp(self):
        super().setUp()
        self.clk = FakeClock(self.START)
        self.srv.store = server.NotificationStore(cap=50, dedupe_seconds=10,
                                                  clock=self.clk)

    def post_text(self, data, ctype="text/plain", token=TOKEN,
                  path="/api/notify", **kw):
        """POST data as-is. ctype=None sends no Content-Type header."""
        if isinstance(data, str):
            data = data.encode("utf-8")
        headers = {}
        if ctype is not None:
            headers["Content-Type"] = ctype
        if token is not None:
            headers["X-Bedside-Token"] = token
        return self.request("POST", path, body=data, headers=headers, **kw)

    def text_json(self, data, **kw):
        status, _, raw = self.post_text(data, **kw)
        self.assertEqual(status, 200, raw)
        return json.loads(raw)

    def stored(self, data, **kw):
        """Post, check the reply is exactly {"ok": true, "id": n}, and
        return the stored feed item."""
        r = self.text_json(data, **kw)
        self.assertEqual(set(r), {"ok", "id"}, r)
        self.assertIs(r["ok"], True)
        self.assertIsInstance(r["id"], int)
        self.assertNotIsInstance(r["id"], bool)
        items = self.feed()["items"]
        self.assertTrue(items, "reply had an id but the feed is empty")
        self.assertEqual(items[0]["id"], r["id"])
        return items[0]

    @staticmethod
    def fields(item):
        return (item["app"], item["title"], item["body"])

    def assert_fields(self, data, want, **kw):
        self.assertEqual(self.fields(self.stored(data, **kw)), want)

    def tick(self, by=5.0):
        self.clk.t += by
        return self.clk.t

    def assert_nothing_happened(self):
        f = self.feed()
        self.assertEqual(f["items"], [])
        self.assertEqual(f["seq"], 0)
        self.assertIsNone(f["phone_seen"])


class TextNotifyContentTypeTests(TextNotifyBase):

    def test_text_plain_with_params_and_any_case_parses_lines(self):
        for i, ctype in enumerate(TEXT_TYPES):
            with self.subTest(ctype=ctype):
                self.assert_fields(
                    "Chat\nTitle %d\nmade-up body" % i,
                    ("Chat", "Title %d" % i, "made-up body"), ctype=ctype)
        self.assertEqual(len(self.feed()["items"]), len(TEXT_TYPES))

    def test_other_or_missing_type_still_parses_json(self):
        for i, ctype in enumerate(JSON_TYPES):
            with self.subTest(ctype=ctype):
                obj = {"app": "Chat", "title": "JSON %d" % i,
                       "body": "made up\nwith \"quotes\""}
                self.assert_fields(json.dumps(obj),
                                   ("Chat", "JSON %d" % i,
                                    "made up\nwith \"quotes\""),
                                   ctype=ctype)

    def test_other_or_missing_type_rejects_line_body_as_bad_json(self):
        for ctype in JSON_TYPES:
            with self.subTest(ctype=ctype):
                status, _, data = self.post_text("Chat\nTitle\nBody",
                                                 ctype=ctype)
                self.assertEqual(status, 400, data)
                self.assertEqual(json.loads(data), {"error": "bad json"})
        self.assert_nothing_happened()

    def test_json_ping_unchanged_with_json_or_no_type(self):
        for ctype in (None, "application/json",
                      "application/json; charset=utf-8"):
            with self.subTest(ctype=ctype):
                t = self.tick()
                self.assertEqual(self.text_json('{"ping": true}', ctype=ctype),
                                 {"ok": True, "ping": True})
                f = self.feed()
                self.assertEqual(f["items"], [])
                self.assertEqual(f["seq"], 0)
                self.assertEqual(f["phone_seen"], t)


class TextNotifyParseTests(TextNotifyBase):

    def test_three_lines_are_app_title_body(self):
        self.assert_fields("Chat\nAda\nSee you at noon",
                           ("Chat", "Ada", "See you at noon"))

    def test_body_keeps_newlines_quotes_and_backslashes(self):
        body = ('line one\nhe said "hi" and \'bye\'\n'
                '{"title": "not json"}\n\nback\\slash \\n stays literal')
        self.assert_fields("Chat\nAda \"Q\" Lovelace\n" + body,
                           ("Chat", "Ada \"Q\" Lovelace", body))

    def test_crlf_becomes_lf(self):
        self.assert_fields("Chat\r\nTitle\r\nb1\r\nb2\r\n\r\nb3",
                           ("Chat", "Title", "b1\nb2\n\nb3"))

    def test_lone_cr_becomes_lf(self):
        self.assert_fields("Chat\rTitle\rb1\rb2\r\rb3",
                           ("Chat", "Title", "b1\nb2\n\nb3"))

    def test_mixed_line_endings(self):
        self.assert_fields("Chat\r\nMixed\rb1\nb2\r\nb3\rb4",
                           ("Chat", "Mixed", "b1\nb2\nb3\nb4"))
        # CR then CRLF is two breaks; LF then CR is two breaks.
        self.assert_fields("Chat\nPairs\nx\r\r\ny\n\rz",
                           ("Chat", "Pairs", "x\n\ny\n\nz"))

    def test_missing_lines_become_empty_strings(self):
        cases = [
            ("Chat\nTwo lines", ("Chat", "Two lines", "")),
            ("Chat\nTrailing newline\n", ("Chat", "Trailing newline", "")),
            ("\nNo app\nmade up", ("", "No app", "made up")),
            ("Chat\n\nBody only", ("Chat", "", "Body only")),
            ("\n\nJust a body", ("", "", "Just a body")),
        ]
        for data, want in cases:
            with self.subTest(data=data):
                self.assert_fields(data, want)

    def test_one_line_or_empty_body_is_ignored_empty(self):
        for data in ("OnlyApp", "OnlyApp\n", "", "\n", "\n\n", "\r\n\r\n",
                     "Sys\n   \n \n\t ", "Sys\n\t\n\n\n"):
            with self.subTest(data=data):
                t = self.tick()
                self.assertEqual(self.text_json(data),
                                 {"ok": True, "ignored": True})
                f = self.feed()
                self.assertEqual(f["items"], [])
                self.assertEqual(f["seq"], 0)
                self.assertEqual(f["phone_seen"], t)

    def test_lines_are_not_stripped(self):
        # The spec splits on line breaks and says nothing about trimming,
        # and the JSON path does not trim either.
        self.assert_fields("  Chat \n\tTitle  \n  body  \n",
                           ("  Chat ", "\tTitle  ", "  body  \n"))

    def test_undecodable_bytes_replaced_not_400(self):
        raw = b"App\xff\nTi\xfftle\nBo\xc3dy \xe9t\xe9 \xed\xa0\x80"
        want = tuple(raw.decode("utf-8", "replace").split("\n", 2))
        self.assertIn("\ufffd", want[2])
        self.assert_fields(raw, want)
        self.assertEqual(want[:2], ("App\ufffd", "Ti\ufffdtle"))

    def test_truncated_multibyte_at_end_replaced(self):
        raw = b"App\nCut\nends mid-char \xe4\xb8"
        want = tuple(raw.decode("utf-8", "replace").split("\n", 2))
        self.assert_fields(raw, want)

    def test_charset_parameter_does_not_change_decoding(self):
        # The spec says decode UTF-8, whatever parameters the type carries.
        raw = b"Caf\xe9\nCaf\xc3\xa9\nmade up"
        self.assert_fields(raw, ("Caf\ufffd", "Caf\u00e9", "made up"),
                           ctype="text/plain; charset=iso-8859-1")

    def test_valid_utf8_preserved(self):
        self.assert_fields("Caf\u00e9 \u2615\n\u4e2d\u6587 title\n"
                           "emoji \U0001F642 body\n\u00fcber",
                           ("Caf\u00e9 \u2615", "\u4e2d\u6587 title",
                            "emoji \U0001F642 body\n\u00fcber"))

    def test_reply_and_item_shape_match_json_path(self):
        t = self.tick()
        it = self.stored("Chat\nShape\nmade up")
        self.assertEqual(set(it), {"id", "app", "title", "body", "ts"})
        self.assertIsInstance(it["ts"], float)
        self.assertEqual(it["ts"], t)

    def test_query_token_accepted(self):
        it = self.stored("Chat\nBy query\nmade up", token=None,
                         path="/api/notify?token=" + TOKEN)
        self.assertEqual(self.fields(it), ("Chat", "By query", "made up"))


class TextNotifyPipelineTests(TextNotifyBase):
    """The parsed fields go through the same path as JSON fields."""

    def test_field_limits_as_for_json(self):
        self.assert_fields("a" * 100 + "\n" + "t" * 300 + "\n" + "b" * 2000,
                           ("a" * 64, "t" * 200, "b" * 1000))

    def test_limits_count_characters_and_body_newlines(self):
        body = "\u00fc\n" * 700  # 1400 characters, newlines included
        self.assert_fields("\u00e9" * 100 + "\n" + "\u4e2d" * 300 + "\n"
                           + body,
                           ("\u00e9" * 64, "\u4e2d" * 200, body[:1000]))

    def test_values_at_limit_unchanged(self):
        self.assert_fields("a" * 64 + "\n" + "t" * 200 + "\n" + "b" * 1000,
                           ("a" * 64, "t" * 200, "b" * 1000))

    def test_long_title_line_is_truncated_not_spilled_into_body(self):
        self.assert_fields("Chat\n" + "t" * 250 + "\nshort",
                           ("Chat", "t" * 200, "short"))

    def check_dedupe(self, first, second):
        r1 = first()
        self.assertIn("id", r1)
        self.tick(9.0)
        self.assertEqual(second(), {"ok": True, "duplicate": True})
        f = self.feed()
        self.assertEqual(len(f["items"]), 1)
        self.assertEqual(f["seq"], 1)
        self.tick(2.0)  # 11 s after the first
        self.assertIn("id", second())
        self.assertEqual(len(self.feed()["items"]), 2)

    OBJ = {"app": "Chat", "title": "Same \"one\"",
           "body": "two\nlines with \"quotes\""}
    TEXT = 'Chat\nSame "one"\ntwo\nlines with "quotes"'

    def test_dedupe_text_then_json(self):
        self.check_dedupe(lambda: self.text_json(self.TEXT),
                          lambda: self.notify_json(self.OBJ))

    def test_dedupe_json_then_text(self):
        self.check_dedupe(lambda: self.notify_json(self.OBJ),
                          lambda: self.text_json(self.TEXT))

    def test_dedupe_text_lf_then_text_crlf(self):
        crlf = self.TEXT.replace("\n", "\r\n")
        self.check_dedupe(lambda: self.text_json(self.TEXT),
                          lambda: self.text_json(crlf, ctype="TEXT/PLAIN"))

    def test_different_text_is_not_a_duplicate(self):
        self.assertIn("id", self.text_json(self.TEXT))
        self.assertIn("id", self.text_json(self.TEXT + " "))
        self.assertEqual(len(self.feed()["items"]), 2)

    def test_phone_seen_touched_on_every_text_outcome(self):
        steps = [
            ("stored", "Chat\nSeen\nmade up", "id", 1),
            ("duplicate", "Chat\nSeen\nmade up", "duplicate", 1),
            ("ignored", "Sys", "ignored", 1),
            ("ping-looking", '{"ping": true}', "ignored", 1),
            ("undecodable", b"Chat\nSeen \xff\nmade up", "id", 2),
        ]
        last = None
        for name, data, key, seq in steps:
            with self.subTest(step=name):
                t = self.tick(1.0)
                self.assertIn(key, self.text_json(data))
                f = self.feed()
                self.assertEqual(f["phone_seen"], t)
                self.assertEqual(f["seq"], seq)
                if last is not None:
                    self.assertGreater(f["phone_seen"], last)
                last = f["phone_seen"]

    def test_text_ping_body_is_not_a_ping(self):
        # One line, so app is the string '{"ping": true}' and title and body
        # are empty: the spec makes this an ignored empty item, not a ping.
        for ctype in ("text/plain", "text/plain; charset=utf-8",
                      "TEXT/PLAIN"):
            for data in ('{"ping": true}', '{"ping": true}\n',
                         '{"ping": true}\r\n', '{"ping":true}'):
                with self.subTest(ctype=ctype, data=data):
                    t = self.tick()
                    r = self.text_json(data, ctype=ctype)
                    self.assertNotIn("ping", r)
                    self.assertEqual(r, {"ok": True, "ignored": True})
                    f = self.feed()
                    self.assertEqual(f["items"], [])
                    self.assertEqual(f["seq"], 0)
                    self.assertEqual(f["phone_seen"], t)

    def test_text_ping_line_with_title_is_stored_as_app(self):
        it = self.stored('{"ping": true}\nHeartbeat\nmade up')
        self.assertEqual(self.fields(it),
                         ('{"ping": true}', "Heartbeat", "made up"))
        self.assertEqual(self.feed()["seq"], 1)

    def test_text_ping_does_not_change_json_ping(self):
        self.text_json('{"ping": true}')
        self.assertEqual(self.notify_json({"ping": True}),
                         {"ok": True, "ping": True})
        self.assertEqual(self.feed()["seq"], 0)


class TextNotifyRejectTests(TextNotifyBase):

    BIG = "A\nT\n" + "y" * (16 * 1024)

    def test_bad_or_missing_token_is_401_whatever_the_text(self):
        bodies = [
            ("normal", "Chat\nTitle\nmade up"),
            ("undecodable", b"\xff\xfe\x00\nTi\xc3\n\xed\xa0\x80"),
            ("ping-looking", '{"ping": true}'),
            ("empty", ""),
            ("too large", self.BIG),
        ]
        tokens = [
            ("missing", {"token": None}),
            ("wrong", {"token": "nope"}),
            ("empty", {"token": ""}),
            ("wrong query", {"token": None,
                             "path": "/api/notify?token=nope"}),
        ]
        for bname, data in bodies:
            for tname, kw in tokens:
                for ctype in ("text/plain", "TEXT/PLAIN; charset=utf-8"):
                    with self.subTest(body=bname, token=tname, ctype=ctype):
                        self.tick()
                        status, _, raw = self.post_text(data, ctype=ctype,
                                                        **kw)
                        self.assertEqual(status, 401, raw)
                        self.assertEqual(json.loads(raw),
                                         {"error": "unauthorized"})
        self.assert_nothing_happened()

    def test_413_above_16_kib(self):
        self.assertEqual(len(self.BIG.encode()), 16 * 1024 + 4)
        for ctype in ("text/plain", "Text/Plain; charset=UTF-8"):
            with self.subTest(ctype=ctype):
                status, _, raw = self.post_text(self.BIG, ctype=ctype)
                self.assertEqual(status, 413, raw)
        self.assert_nothing_happened()

    def test_413_one_byte_over(self):
        data = "A\nT\n" + "y" * (16 * 1024 + 1 - 4)
        self.assertEqual(len(data.encode()), 16 * 1024 + 1)
        status, _, raw = self.post_text(data)
        self.assertEqual(status, 413, raw)
        self.assert_nothing_happened()

    def test_exactly_16_kib_accepted_and_truncated(self):
        data = "A\nT\n" + "y" * (16 * 1024 - 4)
        self.assertEqual(len(data.encode()), 16 * 1024)
        self.assert_fields(data, ("A", "T", "y" * 1000))

    def headers_then_wait(self, token, length, partial=b"Chat\nTi"):
        """Send the headers and only part of the body, keep the socket open,
        and return the status if a reply arrives within 3 s, else None.
        A server that reads the body before deciding has to wait for bytes
        that never come, so it cannot answer in time."""
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        self.addCleanup(s.close)
        head = ("POST /api/notify HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n"
                "Content-Type: text/plain; charset=utf-8\r\n%s"
                "Content-Length: %d\r\n\r\n"
                % (self.port,
                   "X-Bedside-Token: %s\r\n" % token if token else "",
                   length))
        s.sendall(head.encode() + partial)
        s.settimeout(3.0)
        buf = b""
        try:
            while b"\r\n\r\n" not in buf:
                c = s.recv(65536)
                if not c:
                    break
                buf += c
        except socket.timeout:
            return None
        return _status_of(buf)

    def test_401_decided_before_body_is_read(self):
        for token in (None, "nope"):
            with self.subTest(token=token):
                self.assertEqual(self.headers_then_wait(token, 200), 401)
        self.assert_nothing_happened()

    def test_413_decided_before_body_is_read(self):
        self.assertEqual(self.headers_then_wait(TOKEN, 16 * 1024 + 1), 413)
        self.assert_nothing_happened()

    def test_413_with_bad_token_is_401(self):
        self.assertEqual(self.headers_then_wait("nope", 16 * 1024 + 1), 401)
        self.assert_nothing_happened()


class TextNotifyOtherRoutesTests(TextNotifyBase):

    def test_loopback_dismiss_and_clear_still_read_json(self):
        # text/plain changes /api/notify only.
        a1 = self.stored("A\none\nmade up")["id"]
        a2 = self.stored("A\ntwo\nmade up")["id"]
        b1 = self.stored("B\nthree\nmade up")["id"]
        hdr = {"Content-Type": "text/plain"}
        status, _, data = self.request(
            "POST", "/api/notifications/dismiss",
            body=json.dumps({"id": a2}), headers=hdr)
        self.assertEqual(status, 200, data)
        self.assertEqual(json.loads(data), {"ok": True})
        status, _, data = self.request(
            "POST", "/api/notifications/clear",
            body=json.dumps({"app": "B", "upto": b1}), headers=hdr)
        self.assertEqual(status, 200, data)
        self.assertEqual([it["id"] for it in self.feed()["items"]], [a1])
        status, _, data = self.request(
            "POST", "/api/notifications/clear", body="A\nnot json",
            headers=hdr)
        self.assertEqual(status, 400, data)
        self.assertEqual([it["id"] for it in self.feed()["items"]], [a1])

    def test_text_plain_get_or_other_method_on_notify_404(self):
        for method in ("GET", "PUT"):
            with self.subTest(method=method):
                status, _, data = self.request(
                    method, "/api/notify", body="Chat\nsneak\nmade up",
                    headers={"Content-Type": "text/plain",
                             "X-Bedside-Token": TOKEN})
                self.assertEqual(status, 404, data)
        self.assert_nothing_happened()


class TextNotifyLanTests(TextNotifyBase):
    bind = "0.0.0.0"

    def setUp(self):
        self.lan = lan_ipv4()
        if not self.lan:
            self.skipTest("no non-loopback IPv4 address on this machine")
        super().setUp()
        self.connect_addr = self.lan

    def loopback_feed(self):
        status, _, data = self.request("GET", "/api/notifications",
                                       addr="127.0.0.1")
        self.assertEqual(status, 200, data)
        return json.loads(data)

    feed = loopback_feed  # the LAN address would get 403 on the feed

    def test_lan_text_notify_with_token_stored(self):
        t = self.tick()
        status, _, data = self.post_text(
            "Phone\nFrom LAN\nline \"one\"\r\nline two",
            host="%s:%d" % (self.lan, self.port))
        self.assertEqual(status, 200, data)
        r = json.loads(data)
        self.assertEqual(set(r), {"ok", "id"})
        f = self.loopback_feed()
        self.assertEqual([(it["app"], it["title"], it["body"])
                          for it in f["items"]],
                         [("Phone", "From LAN", "line \"one\"\nline two")])
        self.assertEqual(f["phone_seen"], t)

    def test_lan_text_notify_without_token_401(self):
        for token in (None, "nope"):
            with self.subTest(token=token):
                status, _, _ = self.post_text("Phone\nx\ny", token=token)
                self.assertEqual(status, 401)
        f = self.loopback_feed()
        self.assertEqual(f["items"], [])
        self.assertIsNone(f["phone_seen"])

    def test_lan_text_type_on_loopback_routes_still_403(self):
        keep = self.stored("Phone\nkeep\nmade up", addr="127.0.0.1")["id"]
        hdrs = {"Content-Type": "text/plain", "X-Bedside-Token": TOKEN}
        for host in ("127.0.0.1:%d" % self.port,
                     "%s:%d" % (self.lan, self.port)):
            for method, path, body in (
                    ("GET", "/api/notifications", None),
                    ("POST", "/api/notifications/dismiss",
                     json.dumps({"id": keep})),
                    ("POST", "/api/notifications/clear", "{}"),
                    ("POST", "/api/notifications/clear", "Phone\nx\ny")):
                with self.subTest(host=host, method=method, path=path,
                                  body=body):
                    status, _, data = self.request(method, path, body=body,
                                                   headers=hdrs, host=host)
                    self.assertEqual(status, 403, data)
        self.assertEqual([it["id"] for it in self.loopback_feed()["items"]],
                         [keep])


class TextNotifyNoEchoTests(TextNotifyBase):

    def test_text_content_never_in_reply_or_output(self):
        marker = "ZQXTEXT" + uuid.uuid4().hex
        replies = {}
        with capture_all_output(self.tmp.name) as out:
            m = marker.encode()
            for name, data, kw in (
                    ("stored", b"App" + m + b"\nT" + m + b"\nB" + m, {}),
                    ("duplicate", b"App" + m + b"\nT" + m + b"\nB" + m, {}),
                    ("ignored", m, {}),
                    ("undecodable", b"\xff" + m + b"\n\xc3" + m + b"\n" + m,
                     {}),
                    ("bad token", b"A\n" + m + b"\n" + m, {"token": "nope"}),
                    ("no token", b"A\n" + m + b"\n" + m, {"token": None}),
                    ("too big", b"A\n" + m + b"\n" + m * 600, {}),
                    ("json type", b"A\n" + m + b"\n" + m,
                     {"ctype": "application/json"})):
                status, hdrs, body = self.post_text(data, **kw)
                replies[name] = (status, body)
            time.sleep(0.3)  # let handler threads finish
        self.assertEqual(replies["stored"][0], 200)
        self.assertIn("T" + marker,
                      [it["title"] for it in self.feed()["items"]])
        for name, (status, body) in replies.items():
            with self.subTest(case=name):
                self.assertNotIn(marker.encode(), body)
        self.assertEqual(out["stdout"], "")
        self.assertEqual(out["stderr"], "")



# ---------------------------------------------------------------------------
# 411 for a text body without a length (T-027, contract in
# docs/02-architecture.md "Plain-text form"). A text/plain POST /api/notify
# with no Content-Length header, or with any Transfer-Encoding header, gets
# 411 {"error": "length required"} after the token check (401 wins) and before
# any body byte is read. phone_seen is not updated. JSON is unchanged: chunked
# JSON is still 400.
#
# These send headers only and read the reply without half-closing, so a
# server that waited for the body would time out instead of answering. The
# chunk body, when sent at all, goes after the reply has been read, so an
# unread body can never reset the connection before the status arrives.
# ---------------------------------------------------------------------------

CHUNK_BODY = b"1a\r\nChat\nMade-up title\nmade up\r\n0\r\n\r\n"


class TextNotifyLengthRequiredTests(TextNotifyBase):

    LENGTH_REQUIRED = {"error": "length required"}

    def head_only(self, headers, path="/api/notify", after=None):
        """Send a POST request line and headers, no body, and read one full
        reply (headers plus Content-Length bytes) without half-closing. Then
        send `after`, if given, ignoring errors (the server may already have
        closed).

        Stops at a complete reply rather than EOF: after a 401 the server may
        still be draining a declared Content-Length that is never sent.
        Returns (status, headers dict lowercased, body bytes).
        """
        lines = ["POST %s HTTP/1.1" % path, "Host: 127.0.0.1:%d" % self.port]
        lines += ["%s: %s" % kv for kv in headers]
        req = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1")
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        data = b""
        status = hdrs = body = None
        try:
            s.sendall(req)
            while True:
                try:
                    c = s.recv(65536)
                except socket.timeout:
                    self.fail("no full reply within 5 s (server waited for "
                              "a body?): %r" % data)
                except OSError:
                    c = b""
                data += c
                head, sep, body = data.partition(b"\r\n\r\n")
                if sep and status is None:
                    hlines = head.decode("latin-1").split("\r\n")
                    parts = hlines[0].split(" ", 2)
                    self.assertEqual(parts[0][:5], "HTTP/", hlines[0])
                    status = int(parts[1])
                    hdrs = {}
                    for line in hlines[1:]:
                        k, _, v = line.partition(":")
                        hdrs[k.strip().lower()] = v.strip()
                    self.assertIn("content-length", hdrs, hdrs)
                if status is not None and \
                        len(body) >= int(hdrs["content-length"]):
                    body = body[:int(hdrs["content-length"])]
                    break
                if not c:
                    self.fail("connection closed before a full reply: %r"
                              % data)
            if after is not None:
                try:
                    s.sendall(after)
                except OSError:
                    pass
        finally:
            s.close()
        return status, hdrs, body

    @staticmethod
    def text_headers(ctype="text/plain", token=TOKEN, extra=()):
        h = []
        if ctype is not None:
            h.append(("Content-Type", ctype))
        if token is not None:
            h.append(("X-Bedside-Token", token))
        h.extend(extra)
        return h

    CHUNKED = (("Transfer-Encoding", "chunked"),)

    def assert_411(self, status, body):
        self.assertEqual(status, 411, body)
        self.assertEqual(json.loads(body), self.LENGTH_REQUIRED)

    # -- 411 cases ---------------------------------------------------------

    def test_chunked_text_with_good_token_is_411(self):
        for ctype in ("text/plain", "text/plain; charset=utf-8",
                      "TEXT/PLAIN; CHARSET=UTF-8"):
            with self.subTest(ctype=ctype):
                status, hdrs, body = self.head_only(
                    self.text_headers(ctype, extra=self.CHUNKED))
                self.assert_411(status, body)
                self.assertTrue(
                    hdrs.get("content-type", "").startswith(
                        "application/json"), hdrs)
        self.assert_nothing_happened()

    def test_chunked_text_with_token_in_query_is_411(self):
        status, _, body = self.head_only(
            self.text_headers(token=None, extra=self.CHUNKED),
            path="/api/notify?token=" + TOKEN)
        self.assert_411(status, body)
        self.assert_nothing_happened()

    def test_chunked_text_body_sent_after_reply_is_never_stored(self):
        status, _, body = self.head_only(
            self.text_headers(extra=self.CHUNKED), after=CHUNK_BODY)
        self.assert_411(status, body)
        time.sleep(0.2)  # give any stray handler time to act
        self.assert_nothing_happened()

    def test_any_transfer_encoding_on_text_is_411(self):
        for te in ("chunked", "Chunked", "gzip, chunked", "identity"):
            with self.subTest(te=te):
                status, _, body = self.head_only(
                    self.text_headers(extra=(("Transfer-Encoding", te),)))
                self.assert_411(status, body)
        self.assert_nothing_happened()

    def test_text_with_content_length_and_transfer_encoding_is_411(self):
        for cl in ("0", "26"):
            with self.subTest(content_length=cl):
                status, _, body = self.head_only(self.text_headers(extra=(
                    ("Content-Length", cl),
                    ("Transfer-Encoding", "chunked"))))
                self.assert_411(status, body)
        self.assert_nothing_happened()

    def test_411_with_content_length_and_te_closes_without_draining(self):
        # The declared 26 bytes are never sent. The 411 must not wait for
        # them: the server closes at once rather than draining (which could
        # hold the handler for up to its 15 s socket timeout).
        req = ("POST /api/notify HTTP/1.1\r\n"
               "Host: 127.0.0.1:%d\r\n"
               "Content-Type: text/plain\r\n"
               "X-Bedside-Token: %s\r\n"
               "Content-Length: 26\r\n"
               "Transfer-Encoding: chunked\r\n\r\n"
               % (self.port, TOKEN)).encode()
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        try:
            s.sendall(req)
            data = b""
            while b"\r\n\r\n" not in data:
                c = s.recv(65536)
                self.assertTrue(c, "closed before a reply: %r" % data)
                data += c
            head, _, body = data.partition(b"\r\n\r\n")
            self.assertEqual(head.split(b" ", 2)[1], b"411", data)
            n = int([ln.split(b":", 1)[1] for ln in head.split(b"\r\n")
                     if ln.lower().startswith(b"content-length:")][0])
            s.settimeout(1.0)
            while len(body) < n:
                c = s.recv(65536)
                self.assertTrue(c, "closed mid-reply: %r" % data)
                body += c
            self.assertEqual(json.loads(body[:n]), self.LENGTH_REQUIRED)
            extra = body[n:]
            try:
                while True:
                    c = s.recv(65536)
                    if not c:
                        break
                    extra += c
            except socket.timeout:
                self.fail("server kept the connection open over 1 s after "
                          "the 411 (draining the unsent body?)")
            except ConnectionResetError:
                pass  # closed, which is what this checks
            self.assertEqual(extra, b"")
        finally:
            s.close()
        self.assert_nothing_happened()

    def test_text_with_no_length_and_no_encoding_is_411(self):
        status, _, body = self.head_only(
            self.text_headers(extra=(("Connection", "close"),)))
        self.assert_411(status, body)
        self.assert_nothing_happened()

    def test_text_with_no_length_half_closed_is_411(self):
        req = ("POST /api/notify HTTP/1.1\r\n"
               "Host: 127.0.0.1:%d\r\n"
               "Content-Type: text/plain\r\n"
               "X-Bedside-Token: %s\r\n"
               "Connection: close\r\n\r\n" % (self.port, TOKEN)).encode()
        data = self.raw(req)
        self.assertTrue(data.startswith(b"HTTP/1."), data)
        self.assertEqual(data.split(b" ", 2)[1], b"411", data)
        self.assertEqual(json.loads(data.partition(b"\r\n\r\n")[2]),
                         self.LENGTH_REQUIRED)
        self.assert_nothing_happened()

    # -- token wins ----------------------------------------------------------

    def test_bad_or_missing_token_is_401_not_411(self):
        tokens = [("missing", None, "/api/notify"),
                  ("wrong", "nope", "/api/notify"),
                  ("empty", "", "/api/notify"),
                  ("wrong query", None, "/api/notify?token=nope")]
        shapes = [("chunked", self.CHUNKED),
                  ("CL and TE", (("Content-Length", "5"),
                                 ("Transfer-Encoding", "chunked"))),
                  ("no length", (("Connection", "close"),))]
        for tname, tok, path in tokens:
            for sname, extra in shapes:
                with self.subTest(token=tname, shape=sname):
                    status, _, body = self.head_only(
                        self.text_headers(token=tok, extra=extra), path=path)
                    self.assertEqual(status, 401, body)
                    self.assertEqual(json.loads(body),
                                     {"error": "unauthorized"})
        self.assert_nothing_happened()

    # -- phone_seen and feed untouched ---------------------------------------

    def test_411_leaves_phone_seen_null(self):
        self.tick()
        status, _, body = self.head_only(
            self.text_headers(extra=self.CHUNKED))
        self.assert_411(status, body)
        self.assertIsNone(self.feed()["phone_seen"])

    def test_411_leaves_prior_phone_seen_and_feed_unchanged(self):
        t_ping = self.tick()
        self.assertEqual(self.text_json('{"ping": true}',
                                        ctype="application/json"),
                         {"ok": True, "ping": True})
        self.assertEqual(self.feed()["phone_seen"], t_ping)
        t_item = self.tick()
        self.stored("Chat\nMade-up title\nmade-up body")
        before = self.feed()
        self.assertEqual(before["phone_seen"], t_item)
        for sname, extra in (
                ("chunked", self.CHUNKED),
                ("CL and TE", (("Content-Length", "5"),
                               ("Transfer-Encoding", "chunked"))),
                ("no length", (("Connection", "close"),))):
            with self.subTest(shape=sname):
                self.tick()
                status, _, body = self.head_only(
                    self.text_headers(extra=extra), after=CHUNK_BODY)
                self.assert_411(status, body)
                self.assertEqual(self.feed(), before)
        self.assertEqual(self.feed()["phone_seen"], t_item)

    def test_411_is_not_a_ping_after_a_ping(self):
        t = self.tick()
        self.text_json('{"ping": true}')
        self.tick()
        status, _, body = self.head_only(
            self.text_headers(extra=self.CHUNKED))
        self.assert_411(status, body)
        f = self.feed()
        self.assertEqual(f["phone_seen"], t)
        self.assertEqual(f["items"], [])
        self.assertEqual(f["seq"], 0)

    # -- regressions ---------------------------------------------------------

    def test_text_with_content_length_still_200_with_id(self):
        t = self.tick()
        item = self.stored("Chat\nMade-up title\nmade-up body")
        self.assertEqual(self.fields(item),
                         ("Chat", "Made-up title", "made-up body"))
        self.assertEqual(self.feed()["phone_seen"], t)

    def test_text_with_content_length_zero_still_ignored(self):
        t = self.tick()
        status, _, body = self.head_only(
            self.text_headers(extra=(("Content-Length", "0"),)))
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body), {"ok": True, "ignored": True})
        self.assertEqual(self.feed()["phone_seen"], t)

    def test_chunked_json_still_400_bad_json(self):
        for ctype in (None, "application/json",
                      "application/json; charset=utf-8"):
            with self.subTest(ctype=ctype):
                self.tick()
                status, _, body = self.head_only(
                    self.text_headers(ctype, extra=self.CHUNKED))
                self.assertEqual(status, 400, body)
                self.assertEqual(json.loads(body), {"error": "bad json"})
        self.assert_nothing_happened()

    def test_chunked_json_with_bad_token_still_401(self):
        status, _, body = self.head_only(
            self.text_headers("application/json", token="nope",
                              extra=self.CHUNKED))
        self.assertEqual(status, 401, body)
        self.assertEqual(json.loads(body), {"error": "unauthorized"})
        self.assert_nothing_happened()

    def test_411_writes_nothing_to_stdout_or_stderr(self):
        with capture_all_output(self.tmp.name) as out:
            status, _, body = self.head_only(
                self.text_headers(extra=self.CHUNKED), after=CHUNK_BODY)
            time.sleep(0.2)  # let the handler thread finish
        self.assert_411(status, body)
        self.assertEqual(out["stdout"], "")
        self.assertEqual(out["stderr"], "")


if __name__ == "__main__":
    unittest.main()
