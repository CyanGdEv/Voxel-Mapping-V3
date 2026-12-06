"""Run the local Studio frontend in the system browser.

Qt WebEngine cannot initialize its GPU process in some virtualized Windows
desktops. This host keeps the Python/Qt engine and WebChannel local while using
the installed browser for rendering, so the browser's own sandbox stays enabled.
"""
from __future__ import annotations

import json
import mimetypes
import os
import secrets
import shutil
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PySide6.QtCore import QObject, QCoreApplication, QProcess, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QHostAddress
from PySide6.QtWebChannel import QWebChannel, QWebChannelAbstractTransport
from PySide6.QtWebSockets import QWebSocketServer


class _Transport(QWebChannelAbstractTransport):
    def __init__(self, socket):
        super().__init__(socket)
        self.socket = socket
        socket.textMessageReceived.connect(self._receive)

    def _receive(self, raw):
        try:
            message = json.loads(raw)
            if isinstance(message, dict):
                self.messageReceived.emit(message, self)
        except (TypeError, ValueError):
            self.socket.close()

    def sendMessage(self, message):
        if self.socket.isValid():
            self.socket.sendTextMessage(json.dumps(message, separators=(",", ":")))


class BrowserHost(QObject):
    """Serve the packaged frontend on loopback and bridge it to ``Bridge``."""

    def __init__(self, assets: Path, bridge: QObject, parent: QObject | None = None):
        super().__init__(parent)
        self.assets = Path(assets).resolve()
        self.bridge = bridge
        self.token = secrets.token_urlsafe(32)
        self.transports = set()
        self.channels = set()

        self.websocket = QWebSocketServer(
            "Voxel Mapper local engine", QWebSocketServer.SslMode.NonSecureMode, self
        )
        self.websocket.originAuthenticationRequired.connect(self._authorize_origin)
        self.websocket.newConnection.connect(self._accept)
        if not self.websocket.listen(QHostAddress.SpecialAddress.LocalHost, 0):
            raise RuntimeError(f"Cannot start the local engine connection: {self.websocket.errorString()}")

        host = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                host._serve_http(self)

            def log_message(self, *_args):
                return

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.http.daemon_threads = True
        self.http_port = self.http.server_address[1]
        self.expected_origin = f"http://127.0.0.1:{self.http_port}"
        self.http_thread = threading.Thread(target=self.http.serve_forever, name="VoxelMapperHTTP", daemon=True)
        self.http_thread.start()
        self.url = f"{self.expected_origin}/{self.token}/index.html"
        self._open_browser()

    def _authorize_origin(self, authenticator):
        authenticator.setAllowed(authenticator.origin() == self.expected_origin)

    def _accept(self):
        while self.websocket.hasPendingConnections():
            socket = self.websocket.nextPendingConnection()
            if (socket.origin() != self.expected_origin
                    or socket.requestUrl().path() != f"/{self.token}"):
                socket.close()
                socket.deleteLater()
                continue
            transport = _Transport(socket)
            channel = QWebChannel(self)
            channel.registerObject("desktop", self.bridge)
            channel.connectTo(transport)
            self.transports.add(transport)
            self.channels.add(channel)
            socket.disconnected.connect(lambda t=transport, c=channel: self._disconnected(t, c))

    def _disconnected(self, transport, channel):
        channel.disconnectFrom(transport)
        self.transports.discard(transport)
        self.channels.discard(channel)
        QTimer.singleShot(5000, self._quit_if_unused)

    def _quit_if_unused(self):
        if not self.transports:
            QCoreApplication.quit()

    def _serve_http(self, request):
        split = urlsplit(request.path)
        path = unquote(split.path)
        prefix = f"/{self.token}/"
        host_header = request.headers.get("Host", "")
        if host_header != f"127.0.0.1:{self.http_port}" or not path.startswith(prefix):
            request.send_error(404)
            return
        relative = path[len(prefix):]
        if relative == "qwebchannel.js":
            try:
                from PySide6.QtCore import QFile, QIODevice
                resource = QFile(":/qtwebchannel/qwebchannel.js")
                if not resource.open(QIODevice.OpenModeFlag.ReadOnly):
                    raise OSError("Qt WebChannel JavaScript resource is unavailable")
                data = bytes(resource.readAll())
            except OSError:
                request.send_error(503)
                return
            content_type = "text/javascript; charset=utf-8"
        else:
            if not relative or relative == ".":
                relative = "index.html"
            target = (self.assets / relative).resolve()
            if not target.is_relative_to(self.assets) or not target.is_file():
                request.send_error(404)
                return
            data = target.read_bytes()
            content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if target.suffix in (".js", ".css", ".html"):
                content_type += "; charset=utf-8"
            if target.name == "index.html":
                data = data.replace(b"qrc:///qtwebchannel/qwebchannel.js", b"./qwebchannel.js")
                injection = (
                    f'<script>window.__VOXEL_CHANNEL__="ws://127.0.0.1:'
                    f'{self.websocket.serverPort()}/{self.token}";</script>'
                ).encode()
                data = data.replace(b"</head>", injection + b"</head>", 1)
        request.send_response(200)
        request.send_header("Content-Type", content_type)
        request.send_header("Content-Length", str(len(data)))
        request.send_header("Cache-Control", "no-store" if relative == "index.html" else "private, max-age=3600")
        request.send_header("X-Content-Type-Options", "nosniff")
        request.send_header("Referrer-Policy", "no-referrer")
        request.end_headers()
        request.wfile.write(data)

    def _open_browser(self):
        if sys.platform != "win32":
            if QDesktopServices.openUrl(QUrl(self.url)):
                return
            self.close()
            raise RuntimeError("Could not open Voxel Mapper in the default browser")

        executable = self._find_edge()
        if executable:
            # Edge's app mode gives the packaged application its own window,
            # without exposing tabs, address bar, or browser controls. Keep the
            # browser sandbox enabled; the local engine remains in this process.
            started, _pid = QProcess.startDetached(executable, [f"--app={self.url}"])
        else:
            started = False
        if not started:
            self.close()
            raise RuntimeError(
                "Could not launch Microsoft Edge in app mode. Install Microsoft Edge "
                "or repair its Windows App Paths registration, then launch Voxel Mapper again."
            )

    @staticmethod
    def _find_edge() -> str | None:
        """Resolve the installed Edge executable without launching a shell."""
        for name in ("msedge.exe", "msedge"):
            found = shutil.which(name)
            if found:
                return found

        candidates = []
        for variable in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            base = os.environ.get(variable)
            if base:
                candidates.append(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe")

        if sys.platform == "win32":
            try:
                import winreg
                for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                    for key_path in (
                        r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe",
                        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe",
                    ):
                        try:
                            with winreg.OpenKey(hive, key_path) as key:
                                value, _ = winreg.QueryValueEx(key, None)
                            candidates.append(Path(value.strip('"')))
                        except OSError:
                            continue
            except ImportError:
                pass

        return next((str(path) for path in candidates if path.is_file()), None)

    def close(self):
        if getattr(self, "websocket", None):
            self.websocket.close()
        if getattr(self, "http", None):
            self.http.shutdown()
            self.http.server_close()
