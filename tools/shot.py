"""Drive a headless Edge/Chrome over CDP and take screenshots.

Only the standard library is used, including a minimal WebSocket client.

    python tools/shot.py --url "http://127.0.0.1:8619/?intro=0" --out shot.png

    # click a button, wait for the engine, then capture
    python tools/shot.py --url "..." --out shot.png \
        --js "document.getElementById('btn-think').click()" --after 8
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import socket
import struct
import subprocess
import sys
import time
import urllib.request

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


class WS:
    def __init__(self, host: str, port: int, path: str):
        self.sock = socket.create_connection((host, port), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("handshake closed")
            head += chunk
        if b"101" not in head.split(b"\r\n")[0]:
            raise RuntimeError(head.decode("utf-8", "replace"))

    def send(self, text: str):
        payload = text.encode()
        header = bytearray([0x81])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        mask = os.urandom(4)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def _read(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("socket closed")
            buf += chunk
        return buf

    def recv_text(self) -> str:
        while True:
            head = self._read(2)
            opcode = head[0] & 0x0F
            masked = head[1] & 0x80
            n = head[1] & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if masked else b""
            payload = self._read(n)
            if mask:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            if opcode == 1:
                return payload.decode("utf-8", "replace")
            if opcode == 8:
                raise ConnectionError("websocket closed")


def cdp(ws: WS, mid: int, method: str, params: dict | None = None) -> dict:
    ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(ws.recv_text())
        if msg.get("id") == mid:
            return msg


def find_browser() -> str:
    for path in EDGE_CANDIDATES:
        if os.path.exists(path):
            return path
    raise SystemExit("no Edge/Chrome found")


def wait_for_target(port: int, timeout: float = 20.0) -> str:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as f:
                targets = json.load(f)
            for t in targets:
                if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                    return t["webSocketDebuggerUrl"]
        except Exception:
            pass
        time.sleep(0.3)
    raise SystemExit("browser did not start")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--height", type=int, default=900)
    ap.add_argument("--wait", type=float, default=1.5, help="wait after load")
    ap.add_argument("--js", default="", help="JS to run after load")
    ap.add_argument("--after", type=float, default=0.0, help="wait after the JS")
    ap.add_argument("--port", type=int, default=9333)
    args = ap.parse_args()

    profile = os.path.join(os.environ.get("TEMP", "/tmp"), "lumen-cdp-profile")
    browser = subprocess.Popen(
        [find_browser(), "--headless=new", "--disable-gpu", "--no-first-run",
         "--hide-scrollbars", f"--user-data-dir={profile}",
         f"--remote-debugging-port={args.port}", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        ws_url = wait_for_target(args.port)
        host_port, path = ws_url.split("/", 3)[2], "/" + ws_url.split("/", 3)[3]
        host, port = host_port.split(":")
        ws = WS(host, int(port), path)

        cdp(ws, 1, "Page.enable")
        cdp(ws, 2, "Emulation.setDeviceMetricsOverride", {
            "width": args.width, "height": args.height, "deviceScaleFactor": 1, "mobile": False})
        cdp(ws, 3, "Page.navigate", {"url": args.url})
        time.sleep(args.wait)

        if args.js:
            cdp(ws, 4, "Runtime.evaluate", {"expression": args.js, "awaitPromise": False})
            time.sleep(args.after)

        shot = cdp(ws, 5, "Page.captureScreenshot", {"format": "png"})
        data = shot["result"]["data"]
        with open(args.out, "wb") as f:
            f.write(base64.b64decode(data))
        print(f"saved {args.out}")
        return 0
    finally:
        browser.terminate()


if __name__ == "__main__":
    raise SystemExit(main())
