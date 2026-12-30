import json
import os

from .config import format_display_name, is_within, log_info


ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png"}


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

    channels.append({
        "id": "flip-clock",
        "name": "Flip Clock",
        "type": "clock",
    })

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
