#!/usr/bin/env python3
"""Receive encrypted Diagnostic Log diagnostic files on Windows or macOS."""

import argparse
import webbrowser
import hashlib
import hmac
import html
import os
import re
import secrets
import ssl
import tempfile
import logging
import signal
import json
from discovery import DiscoveryPublisher, is_lan_address, load_identity
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse


MAX_UPLOAD = 20 * 1024 * 1024
APP_ID = re.compile(r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+\Z")
BUG_ID = re.compile(r"BUG-[0-9]{1,8}\Z")
DEFAULT_HOME = Path.home() / ".diagnostic-log" / "diagnostic_receiver"


class Receiver(ThreadingHTTPServer):
    def __init__(self, address, home, identity=None):
        super().__init__(address, Handler)
        self.identity = identity
        self.home = home
        self.files = home / "files"
        self.files.mkdir(parents=True, exist_ok=True, mode=0o700)
        token_file = home / "token"
        if not token_file.exists():
            token_file.write_text(secrets.token_urlsafe(32) + "\n", encoding="ascii")
            token_file.chmod(0o600)
        self.token = token_file.read_text(encoding="ascii").strip()

    def enable_https(self, cert, key):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(certfile=cert, keyfile=key)
        self.socket = context.wrap_socket(self.socket, server_side=True)


class Handler(BaseHTTPRequestHandler):
    server: Receiver

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def _local(self):
        return self.client_address[0] in ("127.0.0.1", "::1") or self.client_address[0] == self.connection.getsockname()[0]

    def _reply(self, code, body, content_type="text/plain; charset=utf-8"):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Connection", "close")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self._local() and not is_lan_address(self.client_address[0]):
            self._reply(403, "LAN only")
            return
        path = urlparse(self.path).path
        if path == "/health":
            self.send_response(200)
            self.send_header("X-Diagnostic-Receiver", (self.server.identity or {}).get("receiver_id", ""))
            self.send_header("Connection", "close")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if not self._local():
            self._reply(403, "Local dashboard only")
            return
        if path == "/":
            rows = []
            for file in sorted(self.server.files.glob("*/BUG-*/*.log"), reverse=True):
                name = html.escape(f"{file.parent.parent.name} / {file.parent.name} / {file.name}")
                link = quote(f"{file.parent.parent.name}/{file.parent.name}/{file.name}")
                rows.append(f'<li><a href="/download/{link}">{name}</a> ({file.stat().st_size} bytes)</li>')
            body = "<!doctype html><html lang=zh><meta charset=utf-8><title>日志接收服务</title><h1>日志接收服务运行中</h1><p>手机和电脑连接同一 Wi-Fi，发送日志时会自动发现此电脑。</p><h2>收到的加密日志</h2><ul>" + "".join(rows) + "</ul></html>"
            self._reply(200, body, "text/html; charset=utf-8")
            return
        if path.startswith("/download/"):
            parts = unquote(path.removeprefix("/download/")).split("/")
            if len(parts) != 3 or not APP_ID.fullmatch(parts[0]) or not BUG_ID.fullmatch(parts[1]) or Path(parts[2]).name != parts[2]:
                self._reply(400, "Invalid path")
                return
            file = self.server.files / parts[0] / parts[1] / parts[2]
            if not file.is_file() or file.suffix != ".log":
                self._reply(404, "Not found")
                return
            self._reply(200, file.read_bytes(), "application/octet-stream")
            return
        self._reply(404, "Not found")

    def do_POST(self):
        if not self._local() and not is_lan_address(self.client_address[0]):
            self._reply(403, "LAN only")
            return
        if urlparse(self.path).path != "/api/logs":
            self._reply(404, "Not found")
            return
        token = self.headers.get("X-Upload-Token", "")
        if not hmac.compare_digest(token, self.server.token):
            self._reply(401, "Invalid token")
            return
        raw_bug_ids = self.headers.get("X-Bug-Ids") or self.headers.get("X-Bug-Id", "")
        bug_ids = [value.strip().upper() for value in raw_bug_ids.split(",")]
        if not 1 <= len(bug_ids) <= 10 or len(set(bug_ids)) != len(bug_ids) or any(
            not BUG_ID.fullmatch(value) for value in bug_ids
        ):
            self._reply(400, "Invalid BUG IDs")
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._reply(411, "Content-Length required")
            return
        if length < 1 or length > MAX_UPLOAD:
            self._reply(413, "Invalid file size")
            return
        app_id = self.headers.get("X-App-Package", "")
        if not APP_ID.fullmatch(app_id) or len(app_id) > 180:
            self._reply(400, "Invalid app package")
            return
        app_folder = self.server.files / app_id
        app_folder.mkdir(mode=0o700, exist_ok=True)
        folder = app_folder / bug_ids[0]
        folder.mkdir(mode=0o700, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(prefix="upload-", dir=folder)
        temp = Path(temp_path)
        digest = hashlib.sha256()
        created = []
        try:
            with os.fdopen(fd, "wb") as output:
                remaining = length
                while remaining:
                    chunk = self.rfile.read(min(65536, remaining))
                    if not chunk:
                        raise ConnectionError("Incomplete upload")
                    output.write(chunk)
                    digest.update(chunk)
                    remaining -= len(chunk)
            name = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + secrets.token_hex(4) + ".log"
            destination = folder / name
            temp.replace(destination)
            destination.chmod(0o600)
            created.append(destination)
            for bug_id in bug_ids[1:]:
                linked_folder = app_folder / bug_id
                linked_folder.mkdir(mode=0o700, exist_ok=True)
                linked_file = linked_folder / name
                os.link(destination, linked_file)
                created.append(linked_file)
            for bug_id in bug_ids:
                for previous in (app_folder / bug_id).glob("*.log"):
                    if previous.name != name:
                        previous.unlink()
            self._reply(201, f"{','.join(bug_ids)}/{name}\nsha256={digest.hexdigest()}\n")
        except (ConnectionError, OSError):
            for file in created:
                file.unlink(missing_ok=True)
            try:
                self._reply(400, "Upload failed")
            except OSError:
                pass
        finally:
            temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--interface", help="Optional LAN adapter name, e.g. en0 or Wi-Fi; never an IP")
    parser.add_argument("--home", type=Path, default=DEFAULT_HOME)
    parser.add_argument("--cert", type=Path)
    parser.add_argument("--key", type=Path)
    parser.add_argument("--no-open", action="store_true", help="Do not open the dashboard on startup")
    args = parser.parse_args()
    args.home.mkdir(parents=True, exist_ok=True, mode=0o700)
    args.home.chmod(0o700)
    identity = load_identity(args.home)
    port = args.port or identity.get("port", 18777)
    if args.host != "0.0.0.0" and not is_lan_address(args.host):
        parser.error("discovery receiver must bind the LAN, not loopback/public IP")
    server = Receiver((args.host, port), args.home, identity)
    identity["port"] = server.server_port
    (args.home / "identity.json").write_text(json.dumps(identity, indent=2) + "\n", encoding="utf-8")
    cert = args.cert or args.home / "tls/server.crt"
    key = args.key or args.home / "tls/server.key"
    server.enable_https(cert, key)
    publisher = DiscoveryPublisher(identity, server.server_port, args.interface)
    try:
        publisher.start()
        dashboard = f"https://{identity['hostname']}:{server.server_port}/"
        print(f"LAN HTTPS receiver ready on port {server.server_port}; dashboard {dashboard}; discovery survives IP changes.", flush=True)
        if not args.no_open:
            webbrowser.open(dashboard)
        def terminate(_signum, _frame):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, terminate)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        publisher.close()
        server.server_close()


if __name__ == "__main__":
    main()
