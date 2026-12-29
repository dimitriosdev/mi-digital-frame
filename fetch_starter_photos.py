#!/usr/bin/env python3
"""Digital Frame — Starter Photo Fetcher (Zero Dependencies).

Downloads high-resolution JPEG matches from Wikimedia Commons for the
starter entries in 01_Famous_Paintings/captions.json and
02_Famous_Places/captions.json. Saves a sources.json log in each folder
with original links, dimensions, author, and license details so you can
review or swap any photo easily.

Usage examples:
  python3 fetch_starter_photos.py --out ./starter-photos
  python3 fetch_starter_photos.py --out ./starter-photos --dry-run
  python3 fetch_starter_photos.py --out ./starter-photos --only starry_night.jpg --pick 2
  python3 fetch_starter_photos.py   # uses root_folder from config.json
"""

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.realpath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "DigitalFrameStarterFetcher/1.0 (local personal photo frame script)"

REQUEST_DELAY_SEC = 1.0
REQUEST_TIMEOUT_SEC = 25
MAX_DOWNLOAD_BYTES = 45 * 1024 * 1024  # 45 MB safety cap per image
PREFERRED_MAX_WIDTH = 3840
STREAM_CHUNK_BYTES = 65536

# Each entry: (filename, search query, prefer_landscape)
STARTER_CATALOG = {
    "01_Famous_Paintings": [
        ("starry_night.jpg", "The Starry Night Vincent van Gogh 1889 painting", True),
        ("mona_lisa.jpg", "Mona Lisa Leonardo da Vinci Louvre painting", False),
        ("girl_with_a_pearl_earring.jpg", "Girl with a Pearl Earring Johannes Vermeer Mauritshuis", False),
        ("the_great_wave_off_kanagawa.jpg", "Great Wave off Kanagawa Hokusai woodblock print", True),
        ("the_scream.jpg", "The Scream Edvard Munch 1893 painting", False),
        ("impression_sunrise.jpg", "Impression Sunrise Claude Monet 1872 painting", True),
        ("water_lilies.jpg", "Water Lilies Nympheas Claude Monet painting", True),
        ("the_night_watch.jpg", "The Night Watch Rembrandt Rijksmuseum painting", True),
        ("the_kiss.jpg", "The Kiss Gustav Klimt Belvedere painting", False),
        ("sunday_afternoon_on_la_grande_jatte.jpg", "A Sunday Afternoon on the Island of La Grande Jatte Seurat", True),
        ("wanderer_above_the_sea_of_fog.jpg", "Wanderer above the Sea of Fog Caspar David Friedrich", False),
        ("the_birth_of_venus.jpg", "The Birth of Venus Sandro Botticelli Uffizi", True),
        ("american_gothic.jpg", "American Gothic Grant Wood 1930 painting", False),
        ("cafe_terrace_at_night.jpg", "Cafe Terrace at Night Vincent van Gogh 1888", False),
        ("las_meninas.jpg", "Las Meninas Diego Velazquez Prado painting", False),
        ("the_persistence_of_memory.jpg", "The Persistence of Memory Salvador Dali 1931", True),
    ],
    "02_Famous_Places": [
        ("matterhorn.jpg", "Matterhorn Zermatt Switzerland landscape", True),
        ("eiffel_tower.jpg", "Eiffel Tower Paris landscape view", True),
        ("colosseum.jpg", "Colosseum Rome Italy exterior", True),
        ("machu_picchu.jpg", "Machu Picchu Peru panoramic landscape", True),
        ("taj_mahal.jpg", "Taj Mahal Agra India reflection", True),
        ("santorini.jpg", "Santorini Oia caldera sunset Greece", True),
        ("petra.jpg", "Al-Khazneh Treasury Petra Jordan", False),
        ("grand_canyon.jpg", "Grand Canyon Arizona landscape view", True),
        ("mount_fuji.jpg", "Mount Fuji Japan landscape", True),
        ("kyoto_fushimi_inari.jpg", "Fushimi Inari Taisha Kyoto torii gates", True),
        ("lofoten_islands.jpg", "Lofoten Islands Norway landscape", True),
        ("sagrada_familia.jpg", "Sagrada Familia Barcelona Spain", False),
        ("venice_grand_canal.jpg", "Grand Canal Venice Italy view", True),
        ("great_wall.jpg", "Great Wall of China landscape view", True),
        ("banff_moraine_lake.jpg", "Moraine Lake Banff National Park Canada", True),
    ],
}

PAINTING_PENALTY_WORDS = (
    "stamp", "coin", "plaque", "poster", "postcard", "parody", "lego",
    "replica", "graffiti", "mug", "shirt", "book", "cover", "signature",
    "detail", "crop", "sketch", "drawing", "engraving", "etching", "black and white",
    "monochrome", "exhibition", "visitors", "crowd", "gallery", "room", "interior",
    "ticket", "screenshot", "logo", "meme", "diagram", "map",
)

PLACE_PENALTY_WORDS = (
    "map", "diagram", "logo", "icon", "flag", "coat of arms", "stamp",
    "coin", "poster", "postcard", "painting", "engraving", "drawing",
    "sketch", "ticket", "plan", "blueprint", "chart", "collage", "black and white",
    "historic", "1890", "1900", "1910", "1920", "1930", "1940", "1950",
)

ARTIST_HINT_WORDS = (
    "van gogh", "gogh", "vinci", "vermeer", "hokusai", "munch", "monet",
    "rembrandt", "klimt", "seurat", "friedrich", "botticelli", "wood",
    "velazquez", "velázquez", "dali", "dalí",
)


def strip_html(raw_text):
    if not raw_text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", str(raw_text))
    cleaned = html.unescape(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def load_default_root():
    if os.path.isfile(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
                cfg = json.load(fh)
            root = str(cfg.get("root_folder", "~/WallpaperChannels")).strip()
            if root:
                return os.path.expanduser(root)
        except (OSError, ValueError):
            pass
    return os.path.expanduser("~/WallpaperChannels")


def http_get_bytes(url, max_bytes=None):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SEC) as resp:
                chunks = []
                total = 0
                while True:
                    chunk = resp.read(STREAM_CHUNK_BYTES)
                    if not chunk:
                        break
                    total += len(chunk)
                    if max_bytes and total > max_bytes:
                        raise ValueError(f"File exceeded {max_bytes // (1024 * 1024)} MB limit")
                    chunks.append(chunk)
                return b"".join(chunks)
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) and attempt == 0:
                retry_after = exc.headers.get("Retry-After", "5")
                try:
                    wait_sec = min(15.0, max(2.0, float(retry_after)))
                except ValueError:
                    wait_sec = 5.0
                print(f"    (Wikimedia asked to slow down; waiting {wait_sec:.0f}s...)")
                time.sleep(wait_sec)
                continue
            raise


def search_commons(query, limit=15):
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "gsrsearch": query,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": str(PREFERRED_MAX_WIDTH),
    }
    url = API_URL + "?" + urllib.parse.urlencode(params)
    payload = http_get_bytes(url)
    data = json.loads(payload.decode("utf-8"))
    pages = data.get("query", {}).get("pages", [])
    return pages if isinstance(pages, list) else []


def meta_value(extmeta, key):
    entry = extmeta.get(key)
    if isinstance(entry, dict):
        return strip_html(entry.get("value", ""))
    return ""


def score_candidate(page, folder_name, query, prefer_landscape, min_long_edge):
    info_list = page.get("imageinfo") or []
    if not info_list:
        return None
    info = info_list[0]

    mime = str(info.get("mime", "")).lower()
    if mime != "image/jpeg":
        return None

    orig_w = int(info.get("width") or 0)
    orig_h = int(info.get("height") or 0)
    long_edge = max(orig_w, orig_h)
    short_edge = min(orig_w, orig_h)
    if long_edge < min_long_edge or short_edge < 600:
        return None

    # Use resized <= 3840px copy when Wikimedia provides a JPEG thumbnail
    dl_url = str(info.get("url") or "")
    dl_w = orig_w
    dl_h = orig_h
    thumb_url = str(info.get("thumburl") or "")
    thumb_w = int(info.get("thumbwidth") or 0)
    thumb_h = int(info.get("thumbheight") or 0)
    if orig_w > PREFERRED_MAX_WIDTH and thumb_url and thumb_w >= min_long_edge:
        if thumb_url.lower().split("?")[0].endswith((".jpg", ".jpeg")):
            dl_url = thumb_url
            dl_w = thumb_w
            dl_h = thumb_h

    if not dl_url.startswith("https://"):
        return None

    title = str(page.get("title", ""))
    if title.startswith("File:"):
        title = title[5:]
    title_low = title.lower()

    extmeta = info.get("extmetadata") or {}
    desc = meta_value(extmeta, "ImageDescription")
    artist = meta_value(extmeta, "Artist")
    license_name = meta_value(extmeta, "LicenseShortName")
    combined_low = (title + " " + desc).lower()

    # Start with search relevance rank
    search_index = int(page.get("index") or 20)
    score = max(0.0, 25.0 - search_index * 1.4)

    # Resolution preference (good for 55-inch 4K TV without pointless extremes)
    if long_edge >= 3000:
        score += 18.0
    elif long_edge >= 2000:
        score += 12.0
    elif long_edge >= 1500:
        score += 6.0

    # Keyword overlap with query
    q_words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2]
    hits = sum(1 for w in q_words if w in combined_low)
    score += min(18.0, hits * 2.5)

    # Orientation bonus for TV framing
    is_landscape = orig_w >= orig_h
    aspect = orig_w / float(orig_h) if orig_h else 1.0
    if prefer_landscape and is_landscape:
        score += 10.0
    elif not prefer_landscape and not is_landscape:
        score += 6.0
    # Penalize extreme ultra-wide panoramas or skinny strips
    if aspect > 2.6 or aspect < 0.45:
        score -= 18.0

    # Soft penalties for unwanted derivatives
    penalties = PAINTING_PENALTY_WORDS if folder_name == "01_Famous_Paintings" else PLACE_PENALTY_WORDS
    for word in penalties:
        if word in title_low:
            score -= 22.0

    # Bonus if painting artist name appears in file metadata/title
    if folder_name == "01_Famous_Paintings":
        for hint in ARTIST_HINT_WORDS:
            if hint in query.lower() and (hint in title_low or hint in artist.lower()):
                score += 8.0
                break
        if "google art project" in title_low:
            score += 10.0

    # Prefer clearly tagged public-domain or CC licenses
    lic_low = license_name.lower()
    if "public domain" in lic_low or lic_low.startswith("pd") or "cc0" in lic_low:
        score += 6.0
    elif "cc by" in lic_low:
        score += 3.0

    return {
        "score": round(score, 2),
        "title": title,
        "download_url": dl_url,
        "width": dl_w,
        "height": dl_h,
        "orig_width": orig_w,
        "orig_height": orig_h,
        "page_url": str(info.get("descriptionurl") or ""),
        "artist": artist[:200],
        "license": license_name[:120],
    }


def rank_candidates(pages, folder_name, query, prefer_landscape, min_long_edge):
    ranked = []
    seen_urls = set()
    for page in pages:
        item = score_candidate(page, folder_name, query, prefer_landscape, min_long_edge)
        if not item or item["download_url"] in seen_urls:
            continue
        seen_urls.add(item["download_url"])
        ranked.append(item)
    ranked.sort(key=lambda x: x["score"], reverse=True)
    return ranked


def load_sources(path):
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_sources(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def write_jpeg_atomic(dest_path, raw_bytes):
    if not raw_bytes.startswith(b"\xff\xd8\xff"):
        raise ValueError("Downloaded bytes are not a valid JPEG file")
    tmp = dest_path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(raw_bytes)
    os.replace(tmp, dest_path)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Fetch starter high-res JPEGs from Wikimedia Commons matching starter captions.json."
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Destination root folder (defaults to root_folder in config.json, or ~/WallpaperChannels).",
    )
    parser.add_argument(
        "--channel",
        choices=["all", "paintings", "places"],
        default="all",
        help="Fetch both folders or just one (default: all).",
    )
    parser.add_argument(
        "--only",
        default="",
        help="Fetch only one exact filename (example: starry_night.jpg).",
    )
    parser.add_argument(
        "--pick",
        type=int,
        default=1,
        help="Pick the Nth highest-ranked match (default: 1; use 2 or 3 to swap a bad photo).",
    )
    parser.add_argument(
        "--min-width",
        type=int,
        default=1600,
        help="Minimum long-edge pixel size to accept (default: 1600).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace files that already exist on disk.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Search and print matched Wikimedia files without downloading anything.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    root_dir = os.path.abspath(os.path.expanduser(args.out)) if args.out else load_default_root()
    pick_index = max(1, args.pick) - 1
    only_name = args.only.strip()

    if args.channel == "paintings":
        selected_folders = ["01_Famous_Paintings"]
    elif args.channel == "places":
        selected_folders = ["02_Famous_Places"]
    else:
        selected_folders = list(STARTER_CATALOG.keys())

    print(f"Destination root: {root_dir}")
    if args.dry_run:
        print("Mode: DRY RUN (no files will be downloaded)")

    downloaded = 0
    skipped = 0
    missing = []

    for folder_name in selected_folders:
        entries = STARTER_CATALOG[folder_name]
        folder_dir = os.path.join(root_dir, folder_name)
        sources_path = os.path.join(folder_dir, "sources.json")
        sources = load_sources(sources_path)

        matched_entries = [e for e in entries if not only_name or e[0] == only_name]
        if not matched_entries:
            continue

        if not args.dry_run:
            os.makedirs(folder_dir, exist_ok=True)

        print(f"\n=== {folder_name} ===")
        for fname, query, prefer_landscape in matched_entries:
            dest_path = os.path.join(folder_dir, fname)
            if os.path.isfile(dest_path) and not args.overwrite and not args.dry_run:
                print(f"  [SKIP] {fname} (already exists; use --overwrite to replace)")
                skipped += 1
                continue

            print(f"  [SEARCH] {fname}: {query}")
            try:
                pages = search_commons(query)
                ranked = rank_candidates(pages, folder_name, query, prefer_landscape, args.min_width)
            except (urllib.error.URLError, OSError, ValueError) as exc:
                print(f"    [WARN] Search failed for {fname}: {exc}")
                missing.append((folder_name, fname, f"search error: {exc}"))
                time.sleep(REQUEST_DELAY_SEC)
                continue

            if not ranked:
                print(f"    [MISS] No JPEG >= {args.min_width}px found. Try --min-width 1200 or add manually.")
                missing.append((folder_name, fname, "no matching high-res JPEG found"))
                time.sleep(REQUEST_DELAY_SEC)
                continue

            chosen = ranked[pick_index] if pick_index < len(ranked) else ranked[-1]
            note = f" (pick {min(pick_index + 1, len(ranked))}/{len(ranked)})" if len(ranked) > 1 else ""
            print(
                f"    [MATCH]{note} {chosen['title']} | "
                f"{chosen['width']}x{chosen['height']} | {chosen['license'] or 'license unspecified'}"
            )

            if args.dry_run:
                print(f"      Page: {chosen['page_url']}")
                time.sleep(REQUEST_DELAY_SEC)
                continue

            try:
                raw_bytes = http_get_bytes(chosen["download_url"], max_bytes=MAX_DOWNLOAD_BYTES)
                write_jpeg_atomic(dest_path, raw_bytes)
                size_mb = len(raw_bytes) / float(1024 * 1024)
                print(f"    [SAVED] {dest_path} ({size_mb:.2f} MB)")
                sources[fname] = {
                    "commons_file": chosen["title"],
                    "page_url": chosen["page_url"],
                    "artist": chosen["artist"],
                    "license": chosen["license"],
                    "width": chosen["width"],
                    "height": chosen["height"],
                    "orig_width": chosen["orig_width"],
                    "orig_height": chosen["orig_height"],
                }
                save_sources(sources_path, sources)
                downloaded += 1
            except (urllib.error.URLError, OSError, ValueError) as exc:
                print(f"    [WARN] Download failed for {fname}: {exc}")
                missing.append((folder_name, fname, f"download error: {exc}"))

            time.sleep(REQUEST_DELAY_SEC)

    print("\n--- Summary ---")
    print(f"  Downloaded: {downloaded}")
    print(f"  Skipped:    {skipped}")
    print(f"  Missing:    {len(missing)}")
    if missing:
        print("\nItems to grab manually (or remove from captions.json):")
        for folder_name, fname, reason in missing:
            print(f"  - {folder_name}/{fname} ({reason})")

    if not args.dry_run and downloaded > 0:
        print("\nNext steps:")
        print("  1. Skim each folder and delete or swap any photo you don't like (--only <file> --pick 2 --overwrite).")
        print("  2. Make sure captions.json from starter-captions.zip sits in both folders.")
        print("  3. On your Mac, move these folders into ~/WallpaperChannels/ and run ./prep_photos.sh.")


if __name__ == "__main__":
    main()
