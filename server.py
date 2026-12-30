#!/usr/bin/env python3
"""Entrypoint for the zero-dependency Digital Frame server."""

import json
import signal
import sys
import threading

from frame_server.config import CONFIG_PATH, load_config, log_info
from frame_server.http_server import FrameHTTPServer, FrameRequestHandler
from frame_server.weather import WeatherCache


def create_server(cfg):
    port = cfg["port"]
    weather_cache = WeatherCache(cfg["latitude"], cfg["longitude"])
    try:
        return FrameHTTPServer(
            ("::", port),
            FrameRequestHandler,
            cfg,
            weather_cache,
            use_ipv6=True,
        )
    except OSError as exc:
        log_info(f"INFO: Dual-stack IPv6 bind unavailable ({exc}); falling back to IPv4 0.0.0.0:{port}")
        return FrameHTTPServer(
            ("0.0.0.0", port),
            FrameRequestHandler,
            cfg,
            weather_cache,
            use_ipv6=False,
        )


def main():
    try:
        cfg = load_config(CONFIG_PATH)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        log_info(f"ERROR: Failed to load config.json: {exc}")
        sys.exit(1)

    frame_server = create_server(cfg)

    def handle_stop(signum, _frame):
        log_info(f"Stopping server (signal {signum})...")
        threading.Thread(target=frame_server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGINT, handle_stop)

    log_info(f"Digital Frame server running on port {cfg['port']}")
    log_info(f"Root folder: {cfg['root_real']}")
    log_info(f"Allowed IPs: {', '.join(sorted(cfg['allowed_ips_set']))}")
    try:
        frame_server.serve_forever()
    finally:
        frame_server.server_close()
        log_info("Server closed cleanly.")


if __name__ == "__main__":
    main()
