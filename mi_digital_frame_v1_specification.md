# Multi-Channel Digital Frame — Lean V1 Specification

## 1. Goal & Target Devices
Build a personal, local-only digital frame and live display for two devices on the same home Wi-Fi:
1. **Mac (macOS Monterey 12.x) + 55" Samsung TV (HDMI):** Runs fullscreen via a lightweight Swift `WKWebView` wrapper (Xcode 14.2, Safari/WebKit only, no macOS 13+ APIs) displaying crisp 4K (`3840px`) photography.
   * *TV Setup Note:* On the Samsung TV, set **Settings → Picture → Picture Size Settings → Fit to Screen = On** so HDMI overscan does not clip the corner overlays.
   * *Overnight Automation:* Use macOS **Energy Saver / Battery → Schedule** (Wake `06:55`, Sleep `23:05`) paired with the Samsung TV's built-in **On/Off Timer** and **Auto Power Off** (no cloud/SmartThings required).
2. **iPad mini 2 (iOS 12.5.8, 1 GB RAM):** Runs fullscreen via Safari "Add to Home Screen" (no App Store, no 7-day signing expiration) using lightweight `1536px` copies so RAM never fills up.

---

## 2. Tech Stack & Project Layout
Zero external packages. Everything runs on built-in macOS tools.

* **Local Server:** Python 3 built-in `http.server` + `urllib.request` (`ThreadingHTTPServer`).
* **Frontend:** Vanilla HTML5, CSS3, ES2017 JavaScript (no frameworks, no build step).
* **Mac Wrapper:** Swift 5 + AppKit + WebKit (single `WKWebView`), targeting macOS 12.0+.
* **Dual-Resolution Photo Prep (`prep_photos.sh`):**
  * Keep full 4K (`3840px` max, `.jpg`) images in each channel folder for the Mac / 55" TV.
  * Run `prep_photos.sh` whenever new photos are added. It uses macOS's built-in `sips` tool to convert/resize source photos to 4K in the main folder and automatically generates matching `1536px` copies inside a hidden `.ipad/` subfolder:
    ```text
    ~/WallpaperChannels/01_Famous_Paintings/
    ├── starry_night.jpg          # 4K (3840px) — served to Mac / 55" TV
    ├── captions.json
    └── .ipad/
        └── starry_night.jpg      # 1536px — served to iPad mini 2
    ```

### Folder Structure
```text
digital-frame/
├── SPEC.md
├── BACKLOG.md
├── config.json
├── server.py
├── frame_server/
│   ├── config.py
│   ├── channels.py
│   ├── weather.py
│   └── http_server.py
├── prep_photos.sh
├── start_frame.sh
├── stop_frame.sh
├── tests/
├── web/
│   ├── index.html
│   ├── style.css
│   ├── app.js
│   └── js/
│       ├── frame-api.js
│       └── frame-photo-queue.js
└── mac-wrapper/        # Xcode 14.2 Swift project
    ├── AppDelegate.swift
    ├── FrameModels.swift
    ├── FrameAPIClient.swift
    ├── DisplaySleepController.swift
    └── FrameInputController.swift
```

### `config.json`
```json
{
  "port": 8080,
  "root_folder": "~/WallpaperChannels",
  "allowed_ips": ["127.0.0.1", "::1", "192.168.1.50"],
  "slideshow_interval_sec": 300,
  "awake_start_hour": 7,
  "awake_end_hour": 23,
  "latitude": 47.35,
  "longitude": 8.28,
  "zoom_earth_url": "https://zoom.earth/...",
  "google_earth_url": "https://earth.google.com/web/..."
}
```

### Optional `captions.json` (Per Photo Folder)
Place an optional `captions.json` inside any photo folder (e.g., `~/WallpaperChannels/01_Famous_Paintings/captions.json`). Both `title` and `desc` are optional.
```json
{
  "starry_night.jpg": {
    "title": "The Starry Night",
    "desc": "Vincent van Gogh, 1889 • Oil on canvas"
  },
  "mona_lisa.jpg": {
    "title": "Mona Lisa",
    "desc": "Leonardo da Vinci, c. 1503"
  }
}
```
If the file is missing, malformed, or doesn't list a photo, the server ignores it and the app shows no caption.

---

## 3. Core Architecture

### A. Local Server (`server.py`, `start_frame.sh`, `stop_frame.sh`)
* Runs on `0.0.0.0:<port>` using `ThreadingHTTPServer`.
* `start_frame.sh` launches `server.py` in the background and writes its PID to `frame.pid`. `stop_frame.sh` kills only that PID and removes `frame.pid`.
* **Endpoints (`GET` only):**
  * `/` — Serves `web/index.html` and static assets with `Cache-Control: no-store` so iOS 12 never caches old code.
  * `/api/channels` — Scans `root_folder` sorted by folder name (use underscore-separated prefixes like `01_Famous_Paintings` to control order). Ignores hidden folders (like `.ipad`). Skips folders with zero `.jpg`/`.jpeg`/`.png` files. Strips leading number prefixes (`01_`) and replaces underscores with spaces for `name` so on-screen banners look clean. Safely parses optional `captions.json` (`try/except`, defaulting to `{}`). Returns:
    ```json
    [
      {
        "id": "01_Famous_Paintings",
        "name": "Famous Paintings",
        "type": "photos",
        "files": ["starry_night.jpg", "mona_lisa.jpg"],
        "captions": {
          "starry_night.jpg": { "title": "The Starry Night", "desc": "Vincent van Gogh, 1889 • Oil on canvas" }
        }
      },
      { "id": "flip-clock", "name": "Flip Clock", "type": "clock" },
      { "id": "zoom-earth", "name": "Rain Radar", "type": "map", "url": "https://zoom.earth/..." },
      { "id": "google-earth", "name": "Google Earth", "type": "map", "url": "https://earth.google.com/web/..." }
    ]
    ```
  * `/api/image/<channel>/<filename>` — URL-decodes (`urllib.parse.unquote`) both parts (handling any spaces or special characters in photo filenames) and serves the 4K image file with browser caching enabled (`Cache-Control: public, max-age=86400`). If the query string includes `?size=ipad`, check for `<channel>/.ipad/<filename>` first and serve it if present (falling back to the main image if missing).
  * `/api/weather` — Proxies Open-Meteo in memory (30-minute TTL, strict `5-second` timeout, falls back to last cached reading on error). Required so iOS 12 never hits expired SSL certs. Returns:
    ```json
    { "temp": 4, "code": 0, "is_day": 1 }
    ```
  * `/api/health` — Returns status and shared settings so both clients stay in sync with `config.json`:
    ```json
    { "status": "ok", "slideshow_interval_sec": 300, "awake_start_hour": 7, "awake_end_hour": 23 }
    ```
* **Security Rules:**
  1. Reject all non-`GET` methods (`405`).
  2. Check client IP against `allowed_ips`. Drop all others (`403`).
  3. Resolve canonical paths (`os.path.realpath`). Block any path outside `root_folder` (`403`). Serve only `.jpg`, `.jpeg`, `.png`.
  4. Never forward router ports. Keep macOS Monterey Firewall enabled.
  5. Treat this as a trusted-home-LAN-only service: it uses plain HTTP and binds to all interfaces for iPad access. The IP allowlist is not encryption or device authentication; an on-path network peer can observe photos or modify page assets.
  6. Reserve a fixed iPad address, allow only that exact address plus loopback in `allowed_ips`, and use a host firewall or access point rule that actually restricts TCP port `8080` to that iPad. Verify the rule filters same-Wi-Fi client traffic. Do not use public/guest Wi-Fi; use a VPN or authenticated HTTPS endpoint for untrusted or remote access.

### B. Frontend (`web/index.html`, `web/style.css`, `web/app.js`)
* **Strict iOS 12 Compatibility:**
  * ES2017 only (no `?.`, no `??`, no `replaceAll()`).
  * No CSS Flexbox `gap` (use margins). Include `-webkit-` prefixes for transforms, perspective, backface-visibility, and `user-select: none`.
  * Include Apple fullscreen meta tags (`apple-mobile-web-app-capable`, `black-translucent`, `viewport-fit=cover`).
  * Prevent viewport bounce scrolling on touch swipes (`e.preventDefault()` on `touchmove`).
* **Zero-Leak Two-Slot Image Buffer:**
  * Use two persistent `<img>` elements (`slotA`, `slotB`) that trade opacity for crossfades. Never append new `<img>` nodes to the DOM.
  * Always encode image URLs with `encodeURIComponent(channelId)` and `encodeURIComponent(filename)`.
  * When running on iPad/iOS, append `?size=ipad` to image requests so the server returns the `1536px` `.ipad/` copy.
* **Smart Portrait Handling:**
  * Landscape photos: fill screen (`object-fit: cover`).
  * Portrait photos: show uncropped (`object-fit: contain`) over a blurred, darkened (`blur(25px) brightness(0.45)`) copy of the same image.
* **Shuffle Bag, History & Timer Behavior:**
  * Use a Fisher-Yates shuffle queue per photo channel (every photo shows once before reshuffling).
  * Keep the last **10 shown photos** in a history array so **Previous Photo** works cleanly.
  * Reset the slideshow timer whenever the user manually skips forward or backward.
  * Support **Pause / Resume** to freeze on the current photo.
  * Pause the slideshow timer automatically while Flip Clock is active.
* **State & Hash Routing:**
  * Save active channel, clock visibility, caption visibility, `showSeconds`, and custom slideshow speed in `localStorage`.
  * Read `#ch=<index>` on load so the Mac wrapper can return from a map straight to a specific channel.
  * Expose `window.frameCommand(cmd)` for the Swift wrapper (`ch:<index>`, `next`, `prev`, `skip`, `prevPhoto`, `togglePause`, `toggleClock`, `toggleCaptions`, `togglePureArt`, `toggleSeconds`, `reload`, `toggleHelp`).
* **Screen Protection (CSS Pixel Shift):**
  * Every 10 minutes, shift the corner clock, caption block, and Flip Clock container by a random `±2px` to `±4px` on X/Y using `-webkit-transform: translate(...)`.
* **Offline Resilience:**
  * If the Mac sleeps or the server drops, keep showing the current photo and live clock. Poll `/api/health` silently every 30 seconds until it reconnects.
  * If `/api/weather` fails, hide the divider and weather cleanly.

### C. Mac Native Wrapper (`mac-wrapper/`, Single `WKWebView`)
* **Info.plist:** Set `NSAppTransportSecurity` → `NSAllowsLocalNetworking = YES` so `WKWebView` can load `http://localhost:8080`.
* **Persistent Web Data:** Use `WKWebsiteDataStore.default()` so Zoom Earth and Google Earth remember your cookie consent choice.
* **Startup Check:** Call `/api/health` on launch. If unreachable, show a clean message ("Start `start_frame.sh` to begin") and retry every 3 seconds automatically.
* **Daytime-Only Sleep Prevention:** Read `awake_start_hour` and `awake_end_hour` from `/api/health`. Hold `IOPMAssertionCreateWithName` only during those hours; check every 5 minutes and release it outside daytime hours so macOS sleeps overnight.
* **Dynamic Single WebView Switching & Hardware `keyCode` Monitor:**
  * Fetch `/api/channels` on launch so channel numbers match live folders.
  * Capture keyboard and Bluetooth numpad shortcuts globally with `NSEvent.addLocalMonitorForEvents(matching: .keyDown)` so map focus never steals keys.
  * **Let all `Cmd` shortcuts pass straight through** to macOS so `Cmd + Q` and system shortcuts work normally.
  * **Match hardware `keyCode` values** (not printed characters) so Swiss keyboard layouts (where numpad decimal outputs `,` instead of `.`) always work:
    * `82` → `0`, `83`–`89` → `1`–`7`, `91` → `8`, `92` → `9`
    * `65` → decimal (`.` or `,`), `76` → numpad `Enter`
    * `75` → `/`, `67` → `*`, `69` → `+`, `78` → `-`, `81` → `=`, `71` → `Clear`
    * *(Optional: log raw `keyCode` values once during setup to confirm third-party Bluetooth numpad firmware mappings for `Clear`, `=`, or `Backspace`.)*
  * **Map-Channel Key Handling:** On Zoom Earth / Google Earth, only intercept channel-switching keys (`1`–`9`, `Left`/`Right`, and `+`/`-`), and let normal typing pass through whenever a search bar or text box has focus.
  * Ignore `Escape` from exiting fullscreen accidentally; quit cleanly with `Cmd + Q`.
  * If target channel has `type == "map"`, load `channel.url` directly in `WKWebView`.
  * If target channel has `type == "photos"` or `"clock"`, load `http://localhost:8080/#ch=<index>` (when leaving a map) or call `webView.evaluateJavaScript("window.frameCommand('...')")` for instant switching and toggles.
* Auto-hide the mouse cursor after 3 seconds of inactivity on photo and clock channels.

---

## 4. Default Channel Lineup

| # | Folder / Name | Type | Devices | Key |
| :--- | :--- | :--- | :--- | :--- |
| **1** | `01_Famous_Paintings` | Local Folder | Mac & iPad | `1` |
| **2** | `02_Famous_Places` | Local Folder | Mac & iPad | `2` |
| **3** | `03_Our_Images` | Local Folder | Mac & iPad | `3` |
| **4** | Flip Clock | Built-in View | Mac & iPad | `4` |
| **5** | Rain Radar (Zoom Earth) | Direct Web URL | **Mac Only** | `5` |
| **6** | Google Earth | Direct Web URL | **Mac Only** | `6` |

* **Device Filtering:** Detect iPad/iOS via User-Agent and exclude all `type == "map"` channels.
* **Flip Clock:**
  * Pure black background (`#000000`), matte charcoal cards (`#1C1C1E`) with a `2px` black center split, off-white digits (`#E5E5EA`), muted gray date centered below, no weather.
  * Smooth `-webkit-` 3D flip animation on digit change.
  * Auto-hides both corner overlays while active.
  * Respects `Show Seconds` (`HH MM` vs. `HH MM SS`) with a `"Seconds On/Off"` pill; photo-only controls (`Enter`, `/`, `*`, `.`) quietly do nothing.

---

## 5. Corner Overlays (Photo Channels Only)

### A. Clock & Weather (Bottom-Left)
Two states (`Normal` or `Hidden`) with a `0.3s` fade:
* **Normal (iPad / Standard):** Bottom-left (`32px` padding on iPad, `48px` on desktop), left-aligned over a subtle dark corner gradient scrim (`rgba(0,0,0,0.4)` fading to `transparent` over 25% of the screen).
  * Time: `68px`, Light (`300`), White `100%`, `font-variant-numeric: tabular-nums`.
  * Date + Weather: `18px`, Medium (`500`), White `85%`, separated by `•` (`40%` white).
  * Weather SVGs: 7 clean WMO buckets (`0` Clear Sun/Moon, `1–2` Partly Cloudy, `3` Overcast, `45/48` Fog, `51–67/80–82` Rain, `71–77/85–86` Snow, `95–99` Thunderstorm).
* **TV Scaling (`@media (min-width: 1400px)` for 55" Samsung TV):**
  * Padding: `64px` from corner edges.
  * Time: `96px`.
  * Date + Weather: `24px`.
* **Hidden:** `opacity: 0` (including scrim). Keep an invisible `120x120px` tap zone in the bottom-left on iPad to restore it.
* **Timer:** Run one `setInterval(..., 1000)` loop and only write to the DOM when the formatted time text changes.

### B. Optional Image Caption (Bottom-Right)
Independent toggle (`Visible` or `Hidden`) with a `0.3s` fade synced to photo crossfades:
* **Visible (iPad / Standard):** Bottom-right (`32px` padding on iPad, `48px` on desktop), right-aligned, `max-width: 360px`, backed by a subtle bottom-right dark gradient scrim.
  * Title: `18px`, Medium (`500`), White `95%`.
  * Description: `14px`, Regular (`400`), White `75%`.
* **TV Scaling (`@media (min-width: 1400px)` for 55" Samsung TV):**
  * Padding: `64px` from corner edges, `max-width: 520px`.
  * Title: `22px`.
  * Description: `16px`.
* **Hidden / Empty:** `opacity: 0` (including scrim) when toggled off or when the photo has no entry in `captions.json`. Keep an invisible `120x120px` tap zone in the bottom-right on iPad.

---

## 6. Controls & Feedback

### Improved Eyes-Free Layout
| Action | Bluetooth Numpad | Mac Keyboard | Notes |
| :--- | :--- | :--- | :--- |
| **Jump to Channel 1–9** | `1`–`9` | `1`–`9` | Thumb anchors on raised `5` bump. `7`–`9` stay free for new folders. |
| **Next / Prev Channel** | `+` / `-` | `Right` / `Left` | Along the right edge of the numpad. |
| **Next Photo** | `Enter` | `Space` (or `Down`) | Big bottom-right target; resets slideshow timer. |
| **Previous Photo** | `/` | `Up` | Steps back through the last 10 shown photos. |
| **Pause / Resume** | `*` | `P` | Freezes on the current photo. |
| **Toggle Clock** | `0` | `H` | Wide bottom-left key. |
| **Toggle Captions** | `.` | `I` | Right next to `0` on the bottom row. |
| **Pure Art / Restore** | `Clear` *(if present)* | `Z` | Hides both clock & captions; pressing again restores previous states. |
| **Toggle Seconds** | `=` *(if present)* | `S` | Works on corner clock and Flip Clock. |
| **Reload Frame** | `Backspace` *(if present)* | `R` | Pulls in new photos or edited `captions.json`. |
| **Shortcut Legend** | — | `?` | Toggles a temporary cheat sheet overlay for guests. |
| **Quit Mac App** | — | `Cmd + Q` | All `Cmd` combos pass through to macOS. |

* **iPad Touch:** Swipe Left/Right (switch channel), Tap bottom-left (toggle clock), Tap bottom-right (toggle captions), Double-tap center (auto-hiding control bar: channels, **Prev**, **Next**, **Pause**, seconds, captions, slideshow speed, and **Reload**).
* **Universal Feedback Pill:** Show a brief 2-second translucent pill for **every** channel switch and toggle (e.g., `Famous Paintings`, `Slideshow Paused`, `Clock Off`, `Captions On`, `Pure Art`, `Seconds On`, `Reloaded`) so buttons always confirm their action—even on photos without captions.

---

## 7. Build Order
1. **Server & Scripts (`server.py`, `config.json`, `prep_photos.sh`, `start_frame.sh`, `stop_frame.sh`):** Zero-dependency Python server with IP allowlist, canonical path lock, URL decoding, `?size=ipad` `.ipad/` routing, `no-store` code headers, safe `captions.json` parsing, `/api/channels`, 5s-timeout `/api/weather`, `/api/health`, PID scripts, and the dual-resolution `prep_photos.sh` helper.
2. **Frontend Core (`web/`):** Two-slot image buffer, `?size=ipad` iOS detection, portrait blur-fill, Fisher-Yates shuffle, 10-photo history list, pause/resume & timer reset, `#ch=<index>` routing, `window.frameCommand()`, and iOS 12 touch/fullscreen locks.
3. **Overlays, Flip Clock & Pixel Shift:** Bottom-left clock + 7 weather SVGs, bottom-right optional captions, `@media (min-width: 1400px)` TV typography scaling, pure-black Flip Clock, shortcut legend overlay (`?`), and 10-minute `±2px`–`±4px` CSS pixel shift.
4. **Controls, Feedback & Offline Handling:** Mac keys, Bluetooth numpad keys, iPad gestures/control bar (with Prev/Next/Pause/Reload), universal 2-second feedback pill, `localStorage` persistence, and 30-second offline retry.
5. **Mac Swift Wrapper (`mac-wrapper/`):** Fullscreen `WKWebView`, `NSAllowsLocalNetworking`, `WKWebsiteDataStore.default()`, health check, daytime sleep prevention, hardware `keyCode` `NSEvent` monitor, map-channel typing protection, and map/app switching.