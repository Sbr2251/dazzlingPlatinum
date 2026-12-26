#!/usr/bin/env python3
"""End-to-end and unit test harness for Rage Shake bug reporting.

Usage:
    # Full E2E + unit tests (after building build_macos/main):
    python3 tools/rage_shake/test_rage_shake.py --game build_macos/main

    # Unit + mock-server + Worker-JS tests only (no game binary required):
    python3 tools/rage_shake/test_rage_shake.py --unit-only
"""

import argparse
import hmac
import http.server
import io
import json
import os
import plistlib
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
DAZZLING_DIR = os.path.join(ROOT, "tools", "dazzling")
TEST_DIR = os.path.join(DAZZLING_DIR, "test")

sys.path.insert(0, HERE)
sys.path.insert(0, DAZZLING_DIR)
sys.path.insert(0, TEST_DIR)

import configure_playtest_build as stamper  # noqa: E402
import mark as mark_mod                   # noqa: E402

EXPECTED_SAVE_BYTES = 524288  # 512 KB raw NDS flash save
MAX_BODY_BYTES = 10 * 1024 * 1024
LOCAL_TEST_TOKEN = "local-test-secret"

CHECKS = []


def check(label, condition, detail=""):
    CHECKS.append((label, bool(condition), detail))
    status = "PASS" if condition else "FAIL"
    print(f"{status} {label}" + (f" - {detail}" if detail else ""))
    if not condition:
        raise AssertionError(f"{label}: {detail}")


# ----------------------------------------------------------------- PNG helper

def decode_png_rgba(data):
    """Pure-stdlib PNG decoder for 8-bit RGB/RGBA images; returns (w, h, rgba)."""
    if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("missing PNG signature")
    pos = 8
    width = height = depth = color = None
    idat = bytearray()
    while pos + 8 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, pos)
        chunk_start = pos + 8
        chunk_end = chunk_start + length
        if chunk_end + 4 > len(data):
            raise ValueError("truncated PNG chunk")
        if kind == b"IHDR":
            width, height, depth, color = struct.unpack_from(">IIBB", data, chunk_start)
        elif kind == b"IDAT":
            idat += data[chunk_start:chunk_end]
        elif kind == b"IEND":
            break
        pos = chunk_end + 4

    if not width or not height:
        raise ValueError(f"invalid PNG dimensions: {width}x{height}")
    if depth != 8 or color not in (2, 6):
        raise ValueError(f"unsupported PNG format depth={depth} color={color}")

    channels = 4 if color == 6 else 3
    raw = zlib.decompress(bytes(idat))
    stride = width * channels
    expected_len = height * (1 + stride)
    if len(raw) < expected_len:
        raise ValueError(f"PNG IDAT too short ({len(raw)} < {expected_len})")

    out = bytearray()
    prev = bytearray(stride)
    idx = 0
    for _ in range(height):
        filt = raw[idx]
        idx += 1
        line = bytearray(raw[idx:idx + stride])
        idx += stride
        if filt == 1:
            for x in range(channels, stride):
                line[x] = (line[x] + line[x - channels]) & 0xFF
        elif filt == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif filt == 3:
            for x in range(stride):
                a = line[x - channels] if x >= channels else 0
                line[x] = (line[x] + ((a + prev[x]) >> 1)) & 0xFF
        elif filt == 4:
            for x in range(stride):
                a = line[x - channels] if x >= channels else 0
                b = prev[x]
                c = prev[x - channels] if x >= channels else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 0xFF
        elif filt != 0:
            raise ValueError(f"unsupported PNG filter type {filt}")
        prev = line
        if channels == 4:
            out += line
        else:
            for x in range(0, stride, 3):
                out += line[x:x + 3] + b"\xff"

    return width, height, bytes(out)


def verify_png_non_blank(data):
    """Return (width, height, distinct_sampled_colors) or raise ValueError if blank."""
    w, h, rgba = decode_png_rgba(data)
    if w < 64 or h < 64:
        raise ValueError(f"PNG too small: {w}x{h}")
    step_x = max(1, w // 32)
    step_y = max(1, h // 32)
    colors = set()
    non_black = 0
    for y in range(0, h, step_y):
        for x in range(0, w, step_x):
            off = (y * w + x) * 4
            rgb = (rgba[off], rgba[off + 1], rgba[off + 2])
            colors.add(rgb)
            if rgb != (0, 0, 0):
                non_black += 1
    if non_black == 0:
        raise ValueError(f"PNG {w}x{h} is completely black")
    if len(colors) < 3:
        raise ValueError(f"PNG {w}x{h} appears blank/solid ({len(colors)} unique sampled colors)")
    return w, h, len(colors)


def make_test_png(width=128, height=96):
    """Create a small non-blank 8-bit RGB PNG for unit tests."""
    def chunk(kind, payload):
        return (
            struct.pack(">I", len(payload))
            + kind
            + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
        )

    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            raw.extend(((x * 2) & 0xFF, (y * 2) & 0xFF, ((x + y) & 0xFF)))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + chunk(b"IEND", b"")
    )


# ----------------------------------------------------------- Mock HTTP Worker

class MockRageShakeServer:
    """Local ThreadingHTTPServer implementing the exact Worker HTTP contract."""

    def __init__(self, expected_token=LOCAL_TEST_TOKEN):
        self.expected_token = expected_token
        self.received = []
        self.received_event = threading.Event()
        self.lock = threading.Lock()
        self._server = None
        self._thread = None

    def start(self):
        parent = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt, *args):
                pass  # keep test output crisp

            def _send_json(self, status, obj):
                raw = json.dumps(obj).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if self.path == "/health":
                    self._send_json(200, {"ok": True})
                    return
                self._send_json(404, {"ok": False, "error": "not found"})

            def do_POST(self):
                if self.path not in ("/report", "/"):
                    self._send_json(404, {"ok": False, "error": "not found"})
                    return

                token = self.headers.get("X-Playtest-Token") or ""
                if not hmac.compare_digest(token, parent.expected_token):
                    self._send_json(401, {"ok": False, "error": "unauthorized"})
                    return

                try:
                    length = int(self.headers.get("Content-Length") or "0")
                except ValueError:
                    self._send_json(400, {"ok": False, "error": "invalid Content-Length"})
                    return

                if length <= 0:
                    self._send_json(400, {"ok": False, "error": "empty body"})
                    return
                if length > MAX_BODY_BYTES:
                    self._send_json(413, {"ok": False, "error": "payload too large"})
                    return

                body = self.rfile.read(length)
                if len(body) < 4 or body[:4] != b"PK\x03\x04":
                    self._send_json(400, {"ok": False, "error": "missing ZIP magic"})
                    return

                try:
                    files = {}
                    with zipfile.ZipFile(io.BytesIO(body), "r") as zf:
                        for info in zf.infolist():
                            if not info.is_dir():
                                files[info.filename] = zf.read(info.filename)
                except zipfile.BadZipFile as exc:
                    self._send_json(400, {"ok": False, "error": f"bad zip: {exc}"})
                    return

                required = ("mark.json", "picture.png", "save.sav", "input.json", "log.txt")
                missing = [name for name in required if name not in files]
                if missing:
                    self._send_json(
                        400, {"ok": False, "error": f"missing required zip entries: {missing}"}
                    )
                    return

                try:
                    mark_json = json.loads(files["mark.json"].decode("utf-8"))
                    input_json = json.loads(files["input.json"].decode("utf-8"))
                    png_info = verify_png_non_blank(files["picture.png"])
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": f"invalid archive content: {exc}"})
                    return

                if len(files["save.sav"]) != EXPECTED_SAVE_BYTES:
                    self._send_json(
                        400,
                        {
                            "ok": False,
                            "error": (
                                f"save.sav size mismatch: got {len(files['save.sav'])}, "
                                f"expected {EXPECTED_SAVE_BYTES}"
                            ),
                        },
                    )
                    return

                record = {
                    "path": self.path,
                    "content_type": self.headers.get("Content-Type") or "",
                    "author": urllib.parse.unquote(self.headers.get("X-Report-Author") or ""),
                    "note": urllib.parse.unquote(self.headers.get("X-Report-Note") or ""),
                    "mark_folder": self.headers.get("X-Mark-Folder") or "",
                    "zip_bytes": len(body),
                    "file_names": sorted(files.keys()),
                    "mark": mark_json,
                    "input": input_json,
                    "png_info": png_info,
                    "save_size": len(files["save.sav"]),
                    "log_text": files["log.txt"].decode("utf-8", errors="replace"),
                    "note_txt": files["note.txt"].decode("utf-8", errors="replace").strip()
                    if "note.txt" in files else None,
                }
                with parent.lock:
                    parent.received.append(record)
                    parent.received_event.set()

                self._send_json(
                    200,
                    {
                        "ok": True,
                        "issue_number": 999,
                        "issue_url": "https://github.com/Sbr2251/dazzlingPlatinum/issues/999",
                        "asset": "mark-test.zip",
                    },
                )

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self.port

    @property
    def port(self):
        return self._server.server_address[1]

    @property
    def report_url(self):
        return f"http://127.0.0.1:{self.port}/report"

    def close(self):
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.close()
        return False


# ----------------------------------------------------------------- Unit tests

def test_mark_issue_parser_and_zip_slip():
    # 1) HTML marker parsing
    body = (
        "**Reporter:** Alex\n\nStuck behind ledge.\n\n"
        "<!-- rage-shake-asset: mark-2026-12-25_19-45-00-abcd1234.zip -->\n"
        "**Mark Archive:** [mark.zip](https://github.com/Sbr2251/dazzlingPlatinum/releases/download/playtest-marks/mark-2026-12-25_19-45-00-abcd1234.zip)\n"
    )
    asset, tag = mark_mod.parse_issue_asset(body)
    check(
        "mark.parse_issue_asset: parses HTML marker",
        asset == "mark-2026-12-25_19-45-00-abcd1234.zip" and tag is None,
        f"{asset!r}, {tag!r}",
    )

    # 2) Release URL fallback when HTML marker is absent
    url_only = (
        "Attached: https://github.com/Sbr2251/dazzlingPlatinum/releases/download/"
        "custom-marks/mark-2026-12-25_20-00-00-deadbeef.zip"
    )
    asset2, tag2 = mark_mod.parse_issue_asset(url_only)
    check(
        "mark.parse_issue_asset: parses release URL fallback",
        asset2 == "mark-2026-12-25_20-00-00-deadbeef.zip" and tag2 == "custom-marks",
        f"{asset2!r}, {tag2!r}",
    )

    # 3) Path traversal marker rejected
    for bad_body in (
        "<!-- rage-shake-asset: ../../evil.zip -->",
        "<!-- rage-shake-asset: dir/evil.zip -->",
        "<!-- rage-shake-asset: not-a-zip.txt -->",
        "No asset link anywhere in this issue.",
    ):
        failed = False
        try:
            mark_mod.parse_issue_asset(bad_body)
        except mark_mod.MarkError:
            failed = True
        check(f"mark.parse_issue_asset: rejects invalid/unsafe body ({bad_body[:36]!r})", failed)

    # 4) safe_extract_zip on valid archive and zip-slip attacks
    tmp = tempfile.mkdtemp(prefix="dz-rage-zip-test-")
    try:
        good_zip = os.path.join(tmp, "good.zip")
        with zipfile.ZipFile(good_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("mark.json", json.dumps({"format": 1}))
            zf.writestr("note.txt", "hello")
        good_dst = os.path.join(tmp, "good_out")
        mark_mod.safe_extract_zip(good_zip, good_dst)
        check(
            "mark.safe_extract_zip: extracts clean archive",
            os.path.isfile(os.path.join(good_dst, "mark.json"))
            and open(os.path.join(good_dst, "note.txt"), encoding="utf-8").read() == "hello",
        )

        # Zip-slip relative traversal
        slip_zip = os.path.join(tmp, "slip.zip")
        with zipfile.ZipFile(slip_zip, "w") as zf:
            zf.writestr("../escaped.txt", "pwned")
        slip_dst = os.path.join(tmp, "slip_out")
        refused = False
        try:
            mark_mod.safe_extract_zip(slip_zip, slip_dst)
        except mark_mod.MarkError:
            refused = True
        check(
            "mark.safe_extract_zip: rejects '../escaped.txt' zip-slip",
            refused and not os.path.exists(os.path.join(tmp, "escaped.txt")),
        )

        # Nested traversal
        nested_zip = os.path.join(tmp, "nested.zip")
        with zipfile.ZipFile(nested_zip, "w") as zf:
            zf.writestr("sub/../../escaped2.txt", "pwned")
        refused = False
        try:
            mark_mod.safe_extract_zip(nested_zip, os.path.join(tmp, "nested_out"))
        except mark_mod.MarkError:
            refused = True
        check(
            "mark.safe_extract_zip: rejects 'sub/../../escaped2.txt'",
            refused and not os.path.exists(os.path.join(tmp, "escaped2.txt")),
        )

        # Absolute path
        abs_zip = os.path.join(tmp, "abs.zip")
        with zipfile.ZipFile(abs_zip, "w") as zf:
            zf.writestr("/tmp/should_not_write.txt", "pwned")
        refused = False
        try:
            mark_mod.safe_extract_zip(abs_zip, os.path.join(tmp, "abs_out"))
        except mark_mod.MarkError:
            refused = True
        check("mark.safe_extract_zip: rejects absolute path", refused)

        # POSIX symlink entry
        sym_zip = os.path.join(tmp, "sym.zip")
        with zipfile.ZipFile(sym_zip, "w") as zf:
            info = zipfile.ZipInfo("link.txt")
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(info, "/etc/passwd")
        refused = False
        try:
            mark_mod.safe_extract_zip(sym_zip, os.path.join(tmp, "sym_out"))
        except mark_mod.MarkError:
            refused = True
        check("mark.safe_extract_zip: rejects POSIX symlink entry", refused)

        # Uncompressed size bomb cap
        bomb_zip = os.path.join(tmp, "bomb.zip")
        with zipfile.ZipFile(bomb_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("huge.bin", b"\x00" * (2 * 1024 * 1024))
        refused = False
        try:
            mark_mod.safe_extract_zip(bomb_zip, os.path.join(tmp, "bomb_out"), max_bytes=1024)
        except mark_mod.MarkError:
            refused = True
        check("mark.safe_extract_zip: enforces uncompressed size limit", refused)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_playtest_stamper():
    tmp = tempfile.mkdtemp(prefix="dz-stamper-test-")
    try:
        base_plist = {"CFBundleIdentifier": "local.dazzlingplatinum.test", "CFBundleName": "Dazzling Platinum"}

        # macOS .app (Contents/Info.plist)
        mac_app = os.path.join(tmp, "Dazzling Platinum.app")
        os.makedirs(os.path.join(mac_app, "Contents"))
        mac_plist = os.path.join(mac_app, "Contents", "Info.plist")
        with open(mac_plist, "wb") as f:
            plistlib.dump(base_plist, f)
        res = stamper.stamp_target(
            mac_app,
            url="https://example.workers.dev/report",
            token="super-secret-token-1234",
            author="Alex",
            sign=False,
        )
        check(
            "stamper: macOS .app stamps Contents/Info.plist",
            res["kind"] == "macos_app"
            and res["values"]["DZBugReportURL"] == "https://example.workers.dev/report"
            and res["values"]["DZBugReportToken"] == "super-secret-token-1234"
            and res["values"]["DZBugReportAuthor"] == "Alex",
        )
        stamper.stamp_target(mac_app, clear=True, sign=False)
        _, cleared = stamper.read_target_config(mac_app)
        check("stamper: --clear removes DZBugReport* keys", all(v is None for v in cleared.values()))

        # iOS .app (flat Info.plist)
        ios_app = os.path.join(tmp, "iOSApp.app")
        os.makedirs(ios_app)
        with open(os.path.join(ios_app, "Info.plist"), "wb") as f:
            plistlib.dump(base_plist, f)
        res_ios = stamper.stamp_target(
            ios_app,
            url="https://example.workers.dev/report",
            token="ios-token-5678",
            sign=False,
        )
        check(
            "stamper: iOS .app stamps root Info.plist",
            res_ios["kind"] == "ios_app" and res_ios["values"]["DZBugReportToken"] == "ios-token-5678",
        )

        # Unsigned iOS .ipa
        ipa_path = os.path.join(tmp, "DazzlingPlatinum.ipa")
        with zipfile.ZipFile(ipa_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("Payload/Dazzling Platinum.app/Info.plist", plistlib.dumps(base_plist))
            zf.writestr("Payload/Dazzling Platinum.app/DazzlingPlatinum", b"fake-binary")
        stamper.stamp_target(
            ipa_path,
            url="https://example.workers.dev/report",
            token="ipa-token-9999",
        )
        kind_ipa, ipa_vals = stamper.read_target_config(ipa_path)
        check(
            "stamper: unsigned .ipa updates Payload/*.app/Info.plist",
            kind_ipa == "ipa"
            and ipa_vals["DZBugReportURL"] == "https://example.workers.dev/report"
            and ipa_vals["DZBugReportToken"] == "ipa-token-9999",
        )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_mock_worker_contract():
    with MockRageShakeServer(expected_token=LOCAL_TEST_TOKEN) as srv:
        # GET /health
        with urllib.request.urlopen(f"http://127.0.0.1:{srv.port}/health", timeout=5) as resp:
            check("mock worker: GET /health returns 200 ok", resp.status == 200 and json.loads(resp.read()) == {"ok": True})

        # Build a valid synthetic mark zip
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("mark.json", json.dumps({"format": 1, "game": {"app": "field"}}))
            zf.writestr("picture.png", make_test_png())
            zf.writestr("save.sav", b"\x42" * EXPECTED_SAVE_BYTES)
            zf.writestr("input.json", json.dumps({"frames": []}))
            zf.writestr("log.txt", "boot ok\n")
            zf.writestr("note.txt", "synthetic note")
        zip_bytes = buf.getvalue()

        # Wrong token -> 401
        bad_req = urllib.request.Request(
            srv.report_url,
            data=zip_bytes,
            method="POST",
            headers={"Content-Type": "application/zip", "X-Playtest-Token": "wrong-token"},
        )
        got_401 = False
        try:
            urllib.request.urlopen(bad_req, timeout=5)
        except urllib.error.HTTPError as err:
            got_401 = err.code == 401 and json.loads(err.read()).get("ok") is False
        check("mock worker: wrong token returns 401", got_401)

        # Valid upload -> 200
        ok_req = urllib.request.Request(
            srv.report_url,
            data=zip_bytes,
            method="POST",
            headers={
                "Content-Type": "application/zip",
                "X-Playtest-Token": LOCAL_TEST_TOKEN,
                "X-Report-Author": urllib.parse.quote("Alex"),
                "X-Report-Note": urllib.parse.quote("synthetic note"),
                "X-Mark-Folder": "2026-12-25_19-45-00",
            },
        )
        with urllib.request.urlopen(ok_req, timeout=5) as resp:
            payload = json.loads(resp.read())
        check(
            "mock worker: valid ZIP upload returns issue 999",
            payload.get("ok") is True and payload.get("issue_number") == 999 and payload.get("asset") == "mark-test.zip",
            str(payload),
        )


def test_cloudflare_worker_js():
    node = shutil.which("node")
    if not node:
        print("NOTE worker js: node not found; skipping Worker JS unit test")
        return

    worker_path = os.path.join(HERE, "worker", "src", "index.js")
    tmp = tempfile.mkdtemp(prefix="dz-worker-js-test-")
    try:
        mark_sample = {
            "format": 1,
            "version": {"project_git": "abc1234", "libntr_git": "def5678", "platform": "iOS"},
            "display": {"renderer": "gpu", "layout": "wide"},
            "game": {
                "app": "field",
                "app_detail": "",
                "save": {"present": True, "exact": False, "frames_earlier": 180},
                "state": {
                    "map": "MAP_HEADER_JUBILIFE_CITY",
                    "player": {"x": 12, "z": 34, "dir": "DIR_SOUTH"},
                    "party": [{"species": "Piplup", "level": 12, "hp": 30, "max_hp": 34}],
                },
            },
        }
        png_bytes = make_test_png()
        for label, comp in (("stored", zipfile.ZIP_STORED), ("deflated", zipfile.ZIP_DEFLATED)):
            zpath = os.path.join(tmp, f"{label}.zip")
            with zipfile.ZipFile(zpath, "w", compression=comp) as zf:
                zf.writestr("mark.json", json.dumps(mark_sample))
                zf.writestr("picture.png", png_bytes)
                zf.writestr("note.txt", "Camera clipped behind sign")
                zf.writestr("save.sav", b"\x00" * 1024)
                zf.writestr("input.json", json.dumps({"frames": []}))
                zf.writestr("log.txt", "log line")

        script = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const workerUrl = pathToFileURL(process.env.DZ_WORKER_JS).href;
const tmpDir = process.env.DZ_TMP_DIR;
const mod = await import(workerUrl);
const worker = mod.default;

// 1. constantTimeEqual
assert.equal(await mod.constantTimeEqual("secret-123", "secret-123"), true);
assert.equal(await mod.constantTimeEqual("secret-123", "secret-124"), false);
assert.equal(await mod.constantTimeEqual("short", "much-longer-secret"), false);

// 2. parseZipEntries for both stored (0) and deflated (8)
for (const kind of ["stored", "deflated"]) {
  const bytes = new Uint8Array(fs.readFileSync(path.join(tmpDir, `${kind}.zip`)));
  const entries = await mod.parseZipEntries(bytes, {
    "mark.json": 1024 * 1024,
    "note.txt": 65536,
    "picture.png": 1024 * 1024,
  });
  const mark = JSON.parse(new TextDecoder().decode(entries["mark.json"]));
  assert.equal(mark.game.state.map, "MAP_HEADER_JUBILIFE_CITY");
  assert.equal(new TextDecoder().decode(entries["note.txt"]), "Camera clipped behind sign");
  assert.equal(entries["picture.png"][0], 0x89);
}

// 3. Health + auth + mocked GitHub API full flow
const env = {
  PLAYTEST_TOKEN: "test-tok",
  GITHUB_TOKEN: "ghp_fake",
  GITHUB_REPO: "Sbr2251/dazzlingPlatinum",
  RELEASE_TAG: "playtest-marks",
};

const healthRes = await worker.fetch(new Request("https://worker.test/health"), env);
assert.equal(healthRes.status, 200);
assert.deepEqual(await healthRes.json(), { ok: true });

const unauthRes = await worker.fetch(
  new Request("https://worker.test/report", {
    method: "POST",
    headers: { "X-Playtest-Token": "nope" },
    body: new Uint8Array([0x50, 0x4b, 0x03, 0x04]),
  }),
  env
);
assert.equal(unauthRes.status, 401);

const badMagicRes = await worker.fetch(
  new Request("https://worker.test/report", {
    method: "POST",
    headers: { "X-Playtest-Token": "test-tok" },
    body: new TextEncoder().encode("not a zip"),
  }),
  env
);
assert.equal(badMagicRes.status, 400);

// Mock global fetch for GitHub API calls
const calls = [];
globalThis.fetch = async (url, opts = {}) => {
  const method = opts.method || "GET";
  calls.push({ method, url: String(url), body: opts.body });
  if (method === "GET" && String(url).includes("/releases/tags/playtest-marks")) {
    return new Response("Not Found", { status: 404 });
  }
  if (method === "POST" && String(url).endsWith("/releases")) {
    return new Response(JSON.stringify({
      id: 10,
      upload_url: "https://uploads.github.com/repos/Sbr2251/dazzlingPlatinum/releases/10/assets{?name,label}",
    }), { status: 201 });
  }
  if (method === "POST" && String(url).startsWith("https://uploads.github.com/")) {
    const name = new URL(url).searchParams.get("name");
    return new Response(JSON.stringify({
      browser_download_url: `https://github.com/Sbr2251/dazzlingPlatinum/releases/download/playtest-marks/${name}`,
    }), { status: 201 });
  }
  if (method === "POST" && String(url).endsWith("/labels")) {
    return new Response(JSON.stringify({ name: "playtest-bug" }), { status: 201 });
  }
  if (method === "POST" && String(url).endsWith("/issues")) {
    return new Response(JSON.stringify({
      number: 77,
      html_url: "https://github.com/Sbr2251/dazzlingPlatinum/issues/77",
    }), { status: 201 });
  }
  if (method === "PATCH" && String(url).endsWith("/issues/77")) {
    return new Response(JSON.stringify({ number: 77 }), { status: 200 });
  }
  throw new Error(`unexpected fetch: ${method} ${url}`);
};

const zipBytes = fs.readFileSync(path.join(tmpDir, "deflated.zip"));
const reportRes = await worker.fetch(
  new Request("https://worker.test/report", {
    method: "POST",
    headers: {
      "Content-Type": "application/zip",
      "X-Playtest-Token": "test-tok",
      "X-Report-Author": encodeURIComponent("Alex"),
      "X-Report-Note": encodeURIComponent("Camera clipped behind sign"),
      "X-Mark-Folder": "2026-12-25_19-45-00",
    },
    body: zipBytes,
  }),
  env
);
assert.equal(reportRes.status, 201);
const reportJson = await reportRes.json();
assert.equal(reportJson.ok, true);
assert.equal(reportJson.issue_number, 77);
assert.equal(reportJson.issue_url, "https://github.com/Sbr2251/dazzlingPlatinum/issues/77");
assert.match(reportJson.asset, /^mark-2026-12-25_19-45-00-[0-9a-f]{8}\.zip$/);

const patchCall = calls.find((c) => c.method === "PATCH" && c.url.endsWith("/issues/77"));
assert.ok(patchCall, "expected PATCH to insert exact issue number");
const patchedBody = JSON.parse(patchCall.body).body;
assert.ok(patchedBody.includes("python3 tools/dazzling/mark.py open --issue 77 --replay"));
assert.ok(patchedBody.includes(`<!-- rage-shake-asset: ${reportJson.asset} -->`));
assert.ok(patchedBody.includes("Piplup Lv12 30/34"));
assert.ok(patchedBody.includes("180 frames earlier"));
console.log("WORKER_JS_OK");
"""
        env = dict(os.environ, DZ_WORKER_JS=worker_path, DZ_TMP_DIR=tmp)
        proc = subprocess.run(
            [node, "--input-type=module", "-e", script],
            env=env, text=True, capture_output=True, timeout=30,
        )
        check(
            "worker js: ZIP parse (stored+deflated), auth, GitHub relay & issue patch",
            proc.returncode == 0 and "WORKER_JS_OK" in proc.stdout,
            (proc.stdout + proc.stderr).strip(),
        )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ E2E test

def test_game_e2e(game_binary):
    if not os.path.isfile(game_binary):
        raise FileNotFoundError(
            f"game binary not found: {game_binary} (build it first, or run with --unit-only)"
        )

    from offline_session import open_session  # noqa: E402

    work_root = tempfile.mkdtemp(prefix="dz-rage-shake-e2e-")
    expected_note = "Friend playtest bug test"
    expected_author = "Alex"

    try:
        with MockRageShakeServer(expected_token=LOCAL_TEST_TOKEN) as srv:
            env = {
                "SIM_WATCHDOG_SEC": "0",
                "SIM_RENDERER": "gpu",
                "SIM_BUG_REPORT_URL": srv.report_url,
                "SIM_BUG_REPORT_TOKEN": LOCAL_TEST_TOKEN,
            }
            with open_session(
                game_binary,
                work_root,
                "rage-shake-e2e",
                direct=True,
                env=env,
                config={"InternalResolutionScale": "1"},
            ) as s:
                s.boot()
                s.step(60)

                reply = s.cmd(
                    {
                        "cmd": "rage_shake",
                        "note": expected_note,
                        "author": expected_author,
                        "send": True,
                        "_expect_error": True,
                    }
                )
                check("e2e: lockstep rage_shake command accepted", bool(reply.get("ok")), str(reply))

                deadline = time.monotonic() + 30.0
                while not srv.received_event.is_set() and time.monotonic() < deadline:
                    s.step(10)
                    srv.received_event.wait(timeout=0.2)

                check(
                    "e2e: real NSURLSession HTTP upload arrived at local worker",
                    srv.received_event.is_set() and len(srv.received) == 1,
                    f"received={len(srv.received)}, reply={reply}",
                )

                rec = srv.received[0]
                check(
                    "e2e: Content-Type is application/zip",
                    "application/zip" in rec["content_type"].lower(),
                    rec["content_type"],
                )
                check("e2e: X-Report-Author decoded cleanly", rec["author"] == expected_author, repr(rec["author"]))
                check("e2e: X-Report-Note decoded cleanly", rec["note"] == expected_note, repr(rec["note"]))
                for fname in ("mark.json", "picture.png", "save.sav", "input.json", "log.txt", "note.txt"):
                    check(f"e2e: archive contains {fname}", fname in rec["file_names"], str(rec["file_names"]))
                check(
                    "e2e: note.txt matches sent note",
                    rec["note_txt"] == expected_note,
                    repr(rec["note_txt"]),
                )
                check(
                    "e2e: save.sav is exactly 524,288 bytes",
                    rec["save_size"] == EXPECTED_SAVE_BYTES,
                    str(rec["save_size"]),
                )
                check(
                    "e2e: picture.png is valid and non-blank",
                    rec["png_info"][0] >= 64 and rec["png_info"][1] >= 64 and rec["png_info"][2] >= 3,
                    f"{rec['png_info'][0]}x{rec['png_info'][1]}, {rec['png_info'][2]} sampled colors",
                )
                check(
                    "e2e: mark.json has format 1 and field state",
                    rec["mark"].get("format") == 1
                    and (rec["mark"].get("game") or {}).get("app") == "field",
                    str((rec["mark"].get("game") or {}).get("app")),
                )
    finally:
        shutil.rmtree(work_root, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rage Shake unit & E2E test harness.")
    parser.add_argument(
        "--game",
        default=os.path.join(ROOT, "build_macos", "main"),
        help="path to game binary for E2E lockstep test (default: build_macos/main)",
    )
    parser.add_argument(
        "--unit-only",
        action="store_true",
        help="run unit, stamper, mock-server, and Worker-JS tests without launching the game",
    )
    args = parser.parse_args(argv)

    test_mark_issue_parser_and_zip_slip()
    test_playtest_stamper()
    test_mock_worker_contract()
    test_cloudflare_worker_js()
    if not args.unit_only:
        test_game_e2e(os.path.abspath(args.game))

    print(f"\nAll {len(CHECKS)} checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
