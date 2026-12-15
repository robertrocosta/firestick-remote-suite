#!/usr/bin/env python3
"""Servidor web local leve para o controle remoto interativo do Fire TV Stick."""

from __future__ import annotations

import argparse
import json
import signal
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from firetv_core import DEFAULT_APPS, DEFAULT_PORT, FireTVController, discover_devices  # noqa: E402

WEB_DIR = SCRIPT_DIR / "web"
INDEX_HTML = WEB_DIR / "index.html"
ICON_SVG = Path(__file__).resolve().parent / "assets" / "app-firestick.svg"

MANIFEST = {
    "name": "Fire Stick Controle",
    "short_name": "Fire Controle",
    "start_url": "/",
    "display": "standalone",
    "background_color": "#080c14",
    "theme_color": "#0b0f17",
    "icons": [
        {
            "src": "/icon.svg",
            "sizes": "any",
            "type": "image/svg+xml",
        }
    ],
}


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def make_handler(ctrl: FireTVController) -> type[BaseHTTPRequestHandler]:
    """Cria handler HTTP vinculado ao controlador compartilhado."""

    class RemoteHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_bytes(self, status: int, content_type: str, payload: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

        def _send_json(self, status: int, data: dict[str, Any]) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, "application/json; charset=utf-8", body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            if length > 65536:
                raise ValueError("Payload muito grande.")
            raw = self.rfile.read(length).decode("utf-8")
            obj = json.loads(raw) if raw.strip() else {}
            if not isinstance(obj, dict):
                raise ValueError("JSON inválido.")
            return obj

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            try:
                if path in ("/", "/index.html"):
                    self._send_bytes(
                        HTTPStatus.OK,
                        "text/html; charset=utf-8",
                        INDEX_HTML.read_bytes(),
                    )
                elif path == "/manifest.webmanifest":
                    self._send_json(HTTPStatus.OK, MANIFEST)
                elif path == "/icon.svg":
                    if ICON_SVG.exists():
                        self._send_bytes(HTTPStatus.OK, "image/svg+xml", ICON_SVG.read_bytes())
                    else:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Ícone não encontrado."})
                elif path == "/api/status":
                    status = ctrl.get_status()
                    status["apps"] = [
                        {
                            "id": app["id"],
                            "label": app["label"],
                            "bg": app["bg"],
                            "fg": app["fg"],
                        }
                        for app in DEFAULT_APPS
                    ]
                    self._send_json(HTTPStatus.OK, status)
                elif path == "/api/packages":
                    pkgs = ctrl.list_installed_packages(refresh=True)
                    self._send_json(HTTPStatus.OK, {"ok": True, "packages": pkgs})
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Rota não encontrada."})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

        def do_POST(self) -> None:
            path = self.path.split("?", 1)[0]
            try:
                body = self._read_json()
                if path == "/api/connect":
                    ip = str(body.get("ip", "")).strip()
                    port = int(body.get("port", DEFAULT_PORT) or DEFAULT_PORT)
                    self._send_json(HTTPStatus.OK, ctrl.connect(ip=ip or None, port=port))
                elif path == "/api/disconnect":
                    self._send_json(HTTPStatus.OK, ctrl.disconnect())
                elif path == "/api/discover":
                    port = int(body.get("port", DEFAULT_PORT) or DEFAULT_PORT)
                    self._send_json(HTTPStatus.OK, {"ok": True, "devices": discover_devices(port)})
                elif path == "/api/key":
                    key = str(body.get("key", ""))
                    long_press = bool(body.get("long_press", False))
                    self._send_json(HTTPStatus.OK, ctrl.send_key(key, long_press=long_press))
                elif path == "/api/text":
                    text = str(body.get("text", ""))
                    enter = bool(body.get("enter", False))
                    self._send_json(HTTPStatus.OK, ctrl.send_text(text, press_enter=enter))
                elif path == "/api/app":
                    app_id = str(body.get("app", "")).strip()
                    self._send_json(HTTPStatus.OK, ctrl.launch_app(app_id))
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Rota não encontrada."})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

    return RemoteHandler


def main() -> int:
    parser = argparse.ArgumentParser(description="Servidor web do controle Fire TV Stick")
    parser.add_argument("--host", default="127.0.0.1", help="Endereço de escuta (padrão: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Porta HTTP local (padrão: 8765)")
    args = parser.parse_args()

    ctrl = FireTVController()
    server = ReusableThreadingHTTPServer((args.host, args.port), make_handler(ctrl))

    def _stop(*_args: Any) -> None:
        ctrl.close()
        raise SystemExit(0)

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    print(f"Fire Stick Controle Web ativo em http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    finally:
        ctrl.close()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
