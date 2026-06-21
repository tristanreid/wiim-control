#!/usr/bin/env python3
"""Local control-panel server for a WiiM / LinkPlay streamer.

Serves index.html and proxies /api?cmd=<CMD> to the device's LinkPlay HTTP API
(https://<host>/httpapi.asp?command=<CMD>). The proxy exists because the device
uses a self-signed TLS cert and does not send CORS headers, so the browser can't
call it directly. Binds to localhost only.

Usage:
    uv run server.py                 # defaults below
    WIIM_HOST=WiiM-Amp-XXXX.local PORT=8765 uv run server.py
"""
from __future__ import annotations

import json
import os
import ssl
import sys
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, quote

import music  # Apple Music control via AppleScript

WIIM_HOST = os.environ.get("WIIM_HOST", "WiiM-Amp-XXXX.local")
PORT = int(os.environ.get("PORT", "8765"))
HERE = Path(__file__).resolve().parent

# The device presents a self-signed cert on the LAN; don't verify it.
_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

# Restrict commands to a printable, URL-shaped character set (no spaces or
# control chars). The proxy always targets the fixed WIIM_HOST device API, so
# this is just input hygiene. The broader set permits stream/file URLs in
# commands like setPlayerCmd:play:http://host/stream.mp3
_ALLOWED = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    ":/._~-?&=%+@!*(),;"
)


def _safe(cmd: str) -> bool:
    return bool(cmd) and all(c in _ALLOWED for c in cmd)


def wiim_request(cmd: str) -> tuple[int, bytes]:
    # Keep URL-ish characters literal; the device wants the raw command string
    # (e.g. an embedded http:// stream URL) rather than a percent-encoded one.
    url = f"https://{WIIM_HOST}/httpapi.asp?command={quote(cmd, safe=':/._~-?&=%+@!*(),;')}"
    req = urllib.request.Request(url, headers={"User-Agent": "wiim-panel"})
    try:
        with urllib.request.urlopen(req, timeout=8, context=_SSL_CTX) as resp:
            return resp.status, resp.read()
    except Exception as exc:  # network/timeout/etc -> report as 502
        return 502, json.dumps({"error": str(exc)}).encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quieter logs
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, status: int, body: bytes, ctype: str):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        # Allow the page to call this server even when it's loaded from a
        # different origin (e.g. a preview pane with a null/blob origin).
        # Safe here: the server binds to localhost only.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            html = (HERE / "index.html").read_bytes()
            return self._send(200, html, "text/html; charset=utf-8")

        if parsed.path == "/api":
            cmd = (parse_qs(parsed.query).get("cmd") or [""])[0]
            if not _safe(cmd):
                return self._send(
                    400, json.dumps({"error": "bad command"}).encode(),
                    "application/json",
                )
            status, body = wiim_request(cmd)
            # The device returns JSON for status queries and "OK" for commands;
            # pass it through verbatim as JSON-ish text.
            return self._send(status, body, "application/json; charset=utf-8")

        if parsed.path.startswith("/am/"):
            return self._handle_am(parsed)

        if parsed.path == "/health":
            return self._send(200, b'{"ok":true}', "application/json")

        self._send(404, b"not found", "text/plain")

    def _handle_am(self, parsed):
        """Apple Music endpoints, backed by AppleScript via the music module."""
        q = parse_qs(parsed.query)
        action = parsed.path[len("/am/"):]
        try:
            if action == "devices":
                result = music.devices()
            elif action == "airplay":
                result = music.set_airplay(q.get("name", [music.AIRPLAY_NAME])[0])
            elif action == "search":
                result = music.search((q.get("q") or [""])[0])
            elif action == "playlists":
                result = music.playlists()
            elif action == "playtrack":
                result = music.play_track((q.get("id") or [""])[0])
            elif action == "playlist":
                result = music.play_playlist((q.get("name") or [""])[0])
            elif action == "transport":
                result = music.transport((q.get("action") or [""])[0])
            else:
                return self._send(404, b'{"error":"unknown"}', "application/json")
        except Exception as exc:
            body = json.dumps({"error": str(exc)}).encode()
            return self._send(502, body, "application/json")
        return self._send(200, json.dumps(result).encode(), "application/json")


def main():
    httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"WiiM control panel -> http://127.0.0.1:{PORT}")
    print(f"Proxying to device: {WIIM_HOST}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


if __name__ == "__main__":
    main()
