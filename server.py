#!/usr/bin/env python3
"""Multi-Channel Digital Frame — Lean V1 Local Server (Zero Dependencies).

Read-only (GET-only) HTTP server built for macOS Monterey Python 3.8+.
Serves static web assets, dynamic photo channels with optional captions.json,
4K TV + 1536px .ipad/ image variants, and cached Open-Meteo weather.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
import re
import signal
import socket
import sys
import threading
import time
from urllib.parse import parse_qs, unquote, urlparse
import urllib.error
import urllib.request

BASE_DIR = os.path.dirname(os.path.realpath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
WEB_DIR = os.path.realpath(os.path.join(BASE_DIR, "web"))

ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png"}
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

WEATHER_TTL_SEC = 1800        # 30 minutes
WEATHER_RETRY_SEC = 60        # avoid blocking on repeat polls when offline
WEATHER_TIMEOUT_SEC = 5       # strict 5-second timeout
STREAM_CHUNK_BYTES = 65536    # 64 KB chunks for large 4K images


def log_info(msg):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def normalize_ip(ip_str):
    if not ip_str:
        return ""
    ip = ip_str.strip()
    if ip.lower().startswith("::ffff:"):
        ip = ip[7:]
    return ip


def is_within(path_real, parent_real):
    try:
        return os.path.commonpath([parent_real, path_real]) == parent_real
    except ValueError:
        return False


def format_display_name(folder_name):
    cleaned = re.sub(r"^\d+[_\-\s]+", "", folder_name)
    cleaned = cleaned.replace("_", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if cleaned else folder_name


def load_config(path=CONFIG_PATH):
    defaults = {
        "port": 8080,
        "root_folder": "~/WallpaperChannels",
        "allowed_ips": ["127.0.0.1", "::1"],
        "slideshow_interval_sec": 300,
        "awake_start_hour": 7,
        "awake_end_hour": 23,
        "latitude": 47.35,
        "longitude": 8.28,
        "zoom_earth_url": "",
        "google_earth_url": "",
    }
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Missing config file: {path}")

    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    if not isinstance(raw, dict):
        raise ValueError("config.json must contain a JSON object")

    cfg = dict(defaults)
    cfg.update(raw)

    cfg["port"] = int(cfg["port"])
    if not (1 <= cfg["port"] <= 65535):
        raise ValueError(f"Invalid port: {cfg['port']}")

    cfg["root_real"] = os.path.realpath(os.path.expanduser(str(cfg["root_folder"])))

    raw_ips = cfg.get("allowed_ips", [])
    if not isinstance(raw_ips, list):
        raise ValueError("allowed_ips must be a JSON array")
    cfg["allowed_ips_set"] = {normalize_ip(str(x)) for x in raw_ips if str(x).strip()}

    cfg["slideshow_interval_sec"] = max(10, int(cfg.get("slideshow_interval_sec", 300)))
    cfg["awake_start_hour"] = min(23, max(0, int(cfg.get("awake_start_hour", 7))))
    cfg["awake_end_hour"] = min(23, max(0, int(cfg.get("awake_end_hour", 23))))
    cfg["latitude"] = float(cfg.get("latitude", 47.35))
    cfg["longitude"] = float(cfg.get("longitude", 8.28))
    cfg["zoom_earth_url"] = str(cfg.get("zoom_earth_url", "") or "").strip()
    cfg["google_earth_url"] = str(cfg.get("google_earth_url", "") or "").strip()

    return cfg


def load_captions_safe(channel_real):
    captions_path = os.path.join(channel_real, "captions.json")
    if not os.path.exists(captions_path):
        return {}

    captions_real = os.path.realpath(captions_path)
    if not is_within(captions_real, channel_real) or not os.path.isfile(captions_real):
        return {}

    try:
        with open(captions_real, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        log_info(f"WARN: Ignoring invalid captions.json in {os.path.basename(channel_real)}: {exc}")
        return {}

    if not isinstance(data, dict):
        log_info(f"WARN: captions.json in {os.path.basename(channel_real)} is not a JSON object; ignoring")
        return {}

    cleaned = {}
    for fname, entry in data.items():
        if not isinstance(fname, str) or not isinstance(entry, dict):
            continue
        title = entry.get("title", "")
        desc = entry.get("desc", "")
        title_str = title.strip() if isinstance(title, str) else ""
        desc_str = desc.strip() if isinstance(desc, str) else ""
        if title_str or desc_str:
            cleaned[fname] = {"title": title_str, "desc": desc_str}
    return cleaned


def scan_channels(cfg):
    channels = []
    root_real = cfg["root_real"]

    if os.path.isdir(root_real):
        try:
            entries = sorted(os.listdir(root_real), key=lambda s: s.lower())
        except OSError as exc:
            log_info(f"WARN: Cannot read root_folder {root_real}: {exc}")
            entries = []

        for entry in entries:
            if entry.startswith("."):
                continue
            folder_path = os.path.join(root_real, entry)
            folder_real = os.path.realpath(folder_path)
            if not os.path.isdir(folder_real) or not is_within(folder_real, root_real) or folder_real == root_real:
                continue

            try:
                raw_files = sorted(os.listdir(folder_real), key=lambda s: s.lower())
            except OSError as exc:
                log_info(f"WARN: Cannot read channel folder {entry}: {exc}")
                continue

            files = []
            for fname in raw_files:
                if fname.startswith("."):
                    continue
                ext = os.path.splitext(fname)[1].lower()
                if ext not in ALLOWED_IMAGE_EXTS:
                    continue
                fpath_real = os.path.realpath(os.path.join(folder_real, fname))
                if os.path.isfile(fpath_real) and is_within(fpath_real, folder_real):
                    files.append(fname)

            if not files:
                continue

            captions = load_captions_safe(folder_real)
            channels.append({
                "id": entry,
                "name": format_display_name(entry),
                "type": "photos",
                "files": files,
                "captions": captions,
            })
    else:
        log_info(f"WARN: root_folder does not exist yet: {root_real}")

    # Built-in Flip Clock channel (Mac & iPad)
    channels.append({
        "id": "flip-clock",
        "name": "Flip Clock",
        "type": "clock",
    })

    # Mac-only live map channels (frontend filters out type == "map")
    zoom_url = cfg["zoom_earth_url"]
    if zoom_url.startswith("https://") or zoom_url.startswith("http://"):
        channels.append({
            "id": "zoom-earth",
            "name": "Rain Radar",
            "type": "map",
            "url": zoom_url,
        })

    earth_url = cfg["google_earth_url"]
    if earth_url.startswith("https://") or earth_url.startswith("http://"):
        channels.append({
            "id": "google-earth",
            "name": "Google Earth",
            "type": "map",
            "url": earth_url,
        })

    return channels


def is_safe_segment(seg):
    if not seg:
        return False
    if seg in (".", "..") or seg.startswith("."):
        return False
    if "/" in seg or "\\" in seg or "\x00" in seg:
        return False
    return True


class WeatherCache:
    def __init__(self, latitude, longitude):
        self.latitude = latitude
        self.longitude = longitude
        self._lock = threading.Lock()
        self._data = None
        self._last_success = 0.0
        self._last_attempt = 0.0

    def _fetch_open_meteo(self):
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={self.latitude}&longitude={self.longitude}"
            "&current=temperature_2m,weather_code,is_day"
            "&timezone=auto"
        )
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "DigitalFrame/1.0"},
        )
        with urllib.request.urlopen(req, timeout=WEATHER_TIMEOUT_SEC) as resp:
            payload = json.loads(resp.read().decode("utf-8"))

        current = payload.get("current", {})
        temp = current.get("temperature_2m")
        code = current.get("weather_code")
        is_day = current.get("is_day")
        if temp is None or code is None or is_day is None:
            raise ValueError("Missing weather fields in Open-Meteo response")

        return {
            "temp": round(float(temp)),
            "code": int(code),
            "is_day": 1 if int(is_day) else 0,
        }

    def get(self):
        now = time.time()
        with self._lock:
            if self._data is not None and (now - self._last_success) < WEATHER_TTL_SEC:
                return self._data
            if (now - self._last_attempt) < WEATHER_RETRY_SEC:
                return self._data
            self._last_attempt = now

        try:
            fresh = self._fetch_open_meteo()
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
            log_info(f"WARN: Weather fetch failed: {exc}")
            with self._lock:
                return self._data

        with self._lock:
            self._data = fresh
            self._last_success = time.time()
            return self._data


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
                for k, v in extra_headers.items():
                    self.send_header(k, v)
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
        if not all(is_safe_segment(p) for p in parts):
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
        tail = req_path[len(prefix):]
        parts = tail.split("/")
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
        channel_path = os.path.join(root_real, channel_name)
        channel_real = os.path.realpath(channel_path)
        if not is_within(channel_real, root_real) or channel_real == root_real or not os.path.isdir(channel_real):
            self._send_bytes(403, b"Forbidden\n", "text/plain; charset=utf-8")
            return

        main_path = os.path.join(channel_real, filename)
        main_real = os.path.realpath(main_path)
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
                for cand in candidates:
                    cand_real = os.path.realpath(os.path.join(ipad_dir_real, cand))
                    cand_ext = os.path.splitext(cand_real)[1].lower()
                    if cand_ext in ALLOWED_IMAGE_EXTS and is_within(cand_real, ipad_dir_real) and os.path.isfile(cand_real):
                        chosen_real = cand_real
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


def create_server(cfg):
    port = cfg["port"]
    weather_cache = WeatherCache(cfg["latitude"], cfg["longitude"])
    try:
        server = FrameHTTPServer(("::", port), FrameRequestHandler, cfg, weather_cache, use_ipv6=True)
        return server
    except OSError as exc:
        log_info(f"INFO: Dual-stack IPv6 bind unavailable ({exc}); falling back to IPv4 0.0.0.0:{port}")
        return FrameHTTPServer(("0.0.0.0", port), FrameRequestHandler, cfg, weather_cache, use_ipv6=False)


def main():
    try:
        cfg = load_config(CONFIG_PATH)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        log_info(f"ERROR: Failed to load config.json: {exc}")
        sys.exit(1)

    server = create_server(cfg)

    def handle_stop(signum, _frame):
        log_info(f"Stopping server (signal {signum})...")
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGINT, handle_stop)

    log_info(f"Digital Frame server running on port {cfg['port']}")
    log_info(f"Root folder: {cfg['root_real']}")
    log_info(f"Allowed IPs: {', '.join(sorted(cfg['allowed_ips_set']))}")
    try:
        server.serve_forever()
    finally:
        server.server_close()
        log_info("Server closed cleanly.")


if __name__ == "__main__":
    main()
