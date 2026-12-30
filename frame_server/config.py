import json
import os
import re
import time


BASE_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
WEB_DIR = os.path.realpath(os.path.join(BASE_DIR, "web"))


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
