#!/bin/bash
# Digital Frame — Photo Preparation Script (macOS built-in sips, bash 3.2 safe)
# Usage:
#   ./prep_photos.sh                 # reads root_folder from config.json
#   ./prep_photos.sh /path/to/dir    # uses a custom root folder
#
# What it does inside each channel folder:
#   - Converts .HEIC / .HEIF files to 4K (max 3840px) .jpg and backs up originals to .originals/
#   - Caps oversized .jpg / .jpeg / .png files (> 3840px) and backs up originals to .originals/
#   - Generates 1536px .jpg copies inside .ipad/ for iPad mini 2 (skips unchanged files)

set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TV_MAX=3840
TV_QUALITY=85
IPAD_MAX=1536
IPAD_QUALITY=82

if ! command -v sips >/dev/null 2>&1; then
  echo "ERROR: macOS 'sips' tool not found. Run this script on your Mac."
  exit 1
fi

if [ $# -ge 1 ]; then
  ROOT_DIR="$1"
elif [ -f "$SCRIPT_DIR/config.json" ] && command -v python3 >/dev/null 2>&1; then
  ROOT_DIR="$(python3 -c '
import json, os, sys
with open(sys.argv[1], "r", encoding="utf-8") as fh:
    cfg = json.load(fh)
print(os.path.expanduser(cfg.get("root_folder", "~/WallpaperChannels")))
' "$SCRIPT_DIR/config.json")"
else
  ROOT_DIR="$HOME/WallpaperChannels"
fi

if [ ! -d "$ROOT_DIR" ]; then
  echo "ERROR: Folder not found: $ROOT_DIR"
  echo "Create it first or pass a path: ./prep_photos.sh /path/to/WallpaperChannels"
  exit 1
fi

get_max_dim() {
  local file="$1"
  local w h
  w="$(sips -g pixelWidth "$file" 2>/dev/null | awk '/pixelWidth:/ {print $2}')"
  h="$(sips -g pixelHeight "$file" 2>/dev/null | awk '/pixelHeight:/ {print $2}')"
  case "$w" in ''|*[!0-9]*) w=0 ;; esac
  case "$h" in ''|*[!0-9]*) h=0 ;; esac
  if [ "$w" -ge "$h" ]; then
    echo "$w"
  else
    echo "$h"
  fi
}

backup_original() {
  local src="$1"
  local orig_dir="$2"
  local base
  base="$(basename "$src")"
  mkdir -p "$orig_dir"
  if [ ! -f "$orig_dir/$base" ]; then
    cp -p "$src" "$orig_dir/$base"
  fi
}

converted=0
resized_tv=0
created_ipad=0
skipped_ipad=0

echo "Scanning channel folders in: $ROOT_DIR"

for channel_dir in "$ROOT_DIR"/*; do
  [ -d "$channel_dir" ] || continue
  channel_name="$(basename "$channel_dir")"
  case "$channel_name" in
    .*) continue ;;
  esac

  echo ""
  echo "==> $channel_name"
  ipad_dir="$channel_dir/.ipad"
  orig_dir="$channel_dir/.originals"

  # Pass 1: Convert HEIC / HEIF files into 4K .jpg and archive originals
  for src in "$channel_dir"/*; do
    [ -f "$src" ] || continue
    base="$(basename "$src")"
    case "$base" in
      .*) continue ;;
    esac

    ext="$(printf '%s' "${base##*.}" | tr '[:upper:]' '[:lower:]')"
    case "$ext" in
      heic|heif)
        stem="${base%.*}"
        dest_jpg="$channel_dir/$stem.jpg"
        echo "  [HEIC->JPG] $base -> $stem.jpg"
        if sips -s format jpeg -s formatOptions "$TV_QUALITY" -Z "$TV_MAX" "$src" --out "$dest_jpg" >/dev/null 2>&1; then
          mkdir -p "$orig_dir"
          mv "$src" "$orig_dir/$base"
          converted=$((converted + 1))
        else
          echo "  [WARN] Failed to convert: $base"
        fi
        ;;
    esac
  done

  # Pass 2: Cap oversized TV files at 3840px and build .ipad/ 1536px copies
  for src in "$channel_dir"/*; do
    [ -f "$src" ] || continue
    base="$(basename "$src")"
    case "$base" in
      .*) continue ;;
    esac

    ext="$(printf '%s' "${base##*.}" | tr '[:upper:]' '[:lower:]')"
    case "$ext" in
      jpg|jpeg|png) ;;
      *) continue ;;
    esac

    max_dim="$(get_max_dim "$src")"
    if [ "$max_dim" -gt "$TV_MAX" ]; then
      backup_original "$src" "$orig_dir"
      echo "  [TV 4K] Resizing $base (${max_dim}px -> ${TV_MAX}px)"
      if [ "$ext" = "png" ]; then
        sips -Z "$TV_MAX" "$src" --out "$src" >/dev/null 2>&1 && resized_tv=$((resized_tv + 1))
      else
        sips -s format jpeg -s formatOptions "$TV_QUALITY" -Z "$TV_MAX" "$src" --out "$src" >/dev/null 2>&1 && resized_tv=$((resized_tv + 1))
      fi
    fi

    mkdir -p "$ipad_dir"
    stem="${base%.*}"
    ipad_out="$ipad_dir/$stem.jpg"
    if [ -f "$ipad_out" ] && [ "$ipad_out" -nt "$src" ]; then
      skipped_ipad=$((skipped_ipad + 1))
    else
      echo "  [iPad 1536px] $base -> .ipad/$stem.jpg"
      if sips -s format jpeg -s formatOptions "$IPAD_QUALITY" -Z "$IPAD_MAX" "$src" --out "$ipad_out" >/dev/null 2>&1; then
        created_ipad=$((created_ipad + 1))
      else
        echo "  [WARN] Failed to build iPad copy for: $base"
      fi
    fi
  done
done

echo ""
echo "Done!"
echo "  HEIC converted:   $converted"
echo "  TV resized (>4K): $resized_tv"
echo "  iPad created:     $created_ipad"
echo "  iPad up-to-date:  $skipped_ipad"
