from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
import socket
from urllib.parse import parse_qs, unquote, urlparse

from .channels import ALLOWED_IMAGE_EXTS, is_safe_segment, scan_channels
from .config import WEB_DIR, is_within, log_info, normalize_ip


IMAGE_MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}
STATIC_MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".ico": "image/x-icon",
    ".webmanifest": "application/manifest+json; charset=utf-8",
}
STREAM_CHUNK_BYTES = 65536


class FrameHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address, handler_class, cfg, weather_cache, use_ipv6=False):
        self.address_family = socket.AF_INET6 if use_ipv6 else socket.AF_INET
        self.cfg = cfg
        self.weather_cache = weather_cache
        super().__init__(server_address, handler_class)

    def server_bind(self):
        if self.address_family == socket.AF_INET6:
            try:
                self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            except OSError:
                pass
        super().server_bind()


class FrameRequestHandler(BaseHTTPRequestHandler):
    server_version = "DigitalFrame/1.0"
    sys_version = ""

    def log_message(self, format_str, *args):
        client_ip = normalize_ip(self.client_address[0] if self.client_address else "")
        log_info(f"{client_ip} {format_str % args}")

    def _send_bytes(self, status_code, body, content_type, cache_control="no-store", extra_headers=None):
        try:
            self.send_response(status_code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache_control)
            self.send_header("X-Content-Type-Options", "nosniff")
            if extra_headers:
                for key, value in extra_headers.items():
                    self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_json(self, status_code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status_code, body, "application/json; charset=utf-8", cache_control="no-store")

    def _reject_method(self):
        if not self._check_ip_allowed():
            return
        self._send_bytes(
            405,
            b"Method Not Allowed\n",
            "text/plain; charset=utf-8",
            extra_headers={"Allow": "GET"},
        )

    def _check_ip_allowed(self):
        client_ip = normalize_ip(self.client_address[0] if self.client_address else "")
        if client_ip not in self.server.cfg["allowed_ips_set"]:
            log_info(f"BLOCKED {client_ip} (not in allowed_ips)")
            self._send_bytes(403, b"Forbidden\n", "text/plain; charset=utf-8")
            return False
        return True

    def _serve_static(self, req_path):
        rel = "index.html" if req_path == "/" else req_path.lstrip("/")
        if rel == "favicon.ico" and not os.path.isfile(os.path.join(WEB_DIR, "favicon.ico")):
            try:
                self.send_response(204)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        parts = rel.split("/")
        if not all(is_safe_segment(part) for part in parts):
            self._send_bytes(403, b"Forbidden\n", "text/plain; charset=utf-8")
            return

        target_path = os.path.join(WEB_DIR, *parts)
        target_real = os.path.realpath(target_path)
        if not is_within(target_real, WEB_DIR) or not os.path.isfile(target_real):
            self._send_bytes(404, b"Not Found\n", "text/plain; charset=utf-8")
            return

        ext = os.path.splitext(target_real)[1].lower()
        content_type = STATIC_MIME_TYPES.get(ext)
        if not content_type:
            guessed, _ = mimetypes.guess_type(target_real)
            content_type = guessed or "application/octet-stream"

        try:
            with open(target_real, "rb") as fh:
                body = fh.read()
        except OSError:
            self._send_bytes(404, b"Not Found\n", "text/plain; charset=utf-8")
            return

        self._send_bytes(200, body, content_type, cache_control="no-store")

    def _serve_image(self, req_path, query_str):
        prefix = "/api/image/"
        parts = req_path[len(prefix):].split("/")
        if len(parts) != 2:
            self._send_bytes(400, b"Bad Request\n", "text/plain; charset=utf-8")
            return

        channel_name = unquote(parts[0])
        filename = unquote(parts[1])
        if not is_safe_segment(channel_name) or not is_safe_segment(filename):
            self._send_bytes(403, b"Forbidden\n", "text/plain; charset=utf-8")
            return

        ext = os.path.splitext(filename)[1].lower()
        if ext not in ALLOWED_IMAGE_EXTS:
            self._send_bytes(403, b"Forbidden\n", "text/plain; charset=utf-8")
            return

        root_real = self.server.cfg["root_real"]
        channel_real = os.path.realpath(os.path.join(root_real, channel_name))
        if not is_within(channel_real, root_real) or channel_real == root_real or not os.path.isdir(channel_real):
            self._send_bytes(403, b"Forbidden\n", "text/plain; charset=utf-8")
            return

        main_real = os.path.realpath(os.path.join(channel_real, filename))
        if not is_within(main_real, channel_real) or not os.path.isfile(main_real):
            self._send_bytes(404, b"Not Found\n", "text/plain; charset=utf-8")
            return

        chosen_real = main_real
        params = parse_qs(query_str)
        if params.get("size") == ["ipad"]:
            ipad_dir_real = os.path.realpath(os.path.join(channel_real, ".ipad"))
            if is_within(ipad_dir_real, channel_real) and os.path.isdir(ipad_dir_real):
                stem = os.path.splitext(filename)[0]
                candidates = [filename]
                if ext != ".jpg":
                    candidates.append(stem + ".jpg")
                for candidate in candidates:
                    candidate_real = os.path.realpath(os.path.join(ipad_dir_real, candidate))
                    candidate_ext = os.path.splitext(candidate_real)[1].lower()
                    if (
                        candidate_ext in ALLOWED_IMAGE_EXTS
                        and is_within(candidate_real, ipad_dir_real)
                        and os.path.isfile(candidate_real)
                    ):
                        chosen_real = candidate_real
                        break

        served_ext = os.path.splitext(chosen_real)[1].lower()
        content_type = IMAGE_MIME_TYPES.get(served_ext, "application/octet-stream")

        try:
            file_size = os.path.getsize(chosen_real)
            with open(chosen_real, "rb") as fh:
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(file_size))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                while True:
                    chunk = fh.read(STREAM_CHUNK_BYTES)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except OSError:
            self._send_bytes(404, b"Not Found\n", "text/plain; charset=utf-8")

    def do_GET(self):
        if not self._check_ip_allowed():
            return

        parsed = urlparse(self.path)
        req_path = parsed.path

        if req_path == "/api/health":
            cfg = self.server.cfg
            self._send_json(200, {
                "status": "ok",
                "slideshow_interval_sec": cfg["slideshow_interval_sec"],
                "awake_start_hour": cfg["awake_start_hour"],
                "awake_end_hour": cfg["awake_end_hour"],
            })
        elif req_path == "/api/channels":
            self._send_json(200, scan_channels(self.server.cfg))
        elif req_path == "/api/weather":
            data = self.server.weather_cache.get()
            if data is None:
                self._send_json(503, {"error": "weather_unavailable"})
            else:
                self._send_json(200, data)
        elif req_path.startswith("/api/image/"):
            self._serve_image(req_path, parsed.query)
        else:
            self._serve_static(req_path)

    def do_POST(self):
        self._reject_method()

    def do_PUT(self):
        self._reject_method()

    def do_DELETE(self):
        self._reject_method()

    def do_PATCH(self):
        self._reject_method()

    def do_HEAD(self):
        self._reject_method()

    def do_OPTIONS(self):
        self._reject_method()
