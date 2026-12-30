# Multi-Channel Digital Frame (Lean V1)

A local-only, zero-dependency digital frame and live display built for two devices on your home Wi-Fi:

1. **Mac (macOS Monterey 12.x) + 55" Samsung TV (HDMI):** Fullscreen native Swift `WKWebView` app displaying crisp **4K (`3840px`)** photography and live maps (Zoom Earth, Google Earth).
2. **iPad mini 2 (iOS 12.5.8, 1 GB RAM):** Fullscreen web app via Safari **Add to Home Screen**, automatically served lightweight **`1536px`** copies so memory never fills up.

---

## Project Structure

```text
digital-frame/
├── README.md               # This file (setup, daily usage, shortcuts)
├── SPEC.md                 # Lean V1 blueprint (read-only reference)
├── BACKLOG.md              # V2 ideas (kept separate from V1)
├── config.json             # Local settings (port, IPs, sleep hours, weather, map URLs)
├── server.py               # Server entry point (zero pip installs)
├── frame_server/            # Config, channels, weather and HTTP server modules
├── tests/                   # Python unittest and frontend smoke checks
├── prep_photos.sh          # Converts/resizes photos to 4K + .ipad/ 1536px copies
├── start_frame.sh          # Starts server.py in background and writes frame.pid
├── stop_frame.sh           # Stops only the frame.pid process cleanly
├── web/                    # Shared ES2017 / iOS 12-safe frontend
│   ├── index.html
│   ├── style.css
│   ├── app.js               # App orchestration and interaction state
│   └── js/
│       ├── frame-api.js
│       └── frame-photo-queue.js
└── mac-wrapper/            # Xcode 14.2 Swift wrapper for Mac + 55" TV
    ├── README.md
    ├── main.swift
    ├── AppDelegate.swift
    ├── FrameModels.swift
    ├── FrameAPIClient.swift
    ├── DisplaySleepController.swift
    ├── FrameInputController.swift
    ├── Info.plist
    └── DigitalFrame.entitlements
```

Run the dependency-free checks from the repository root with `python -m unittest discover -s tests -v` and `node tests/test_frontend.js`.

---

## Quick Start (First Time on Your Mac)

### 1. Make the scripts executable
Open Terminal inside `digital-frame/` and run:
```bash
chmod +x prep_photos.sh start_frame.sh stop_frame.sh server.py
```

### 2. Configure `config.json`
Edit `config.json` in any text editor and update:
* **`allowed_ips`:** Keep `"127.0.0.1"` and `"::1"`, and replace `"192.168.1.50"` with your **iPad mini 2's fixed Wi-Fi IP** (assigned in your router settings).
* **`latitude` / `longitude`:** Weather coordinates (default: Villmergen `47.35`, `8.28`).
* **`awake_start_hour` / `awake_end_hour`:** Daytime hours to prevent Mac display sleep (default: `7` to `23`).
* **`zoom_earth_url` / `google_earth_url`:** Your preferred starting map views.

### Network Security (Important)

The frame server uses plain HTTP and listens on all network interfaces so the iPad can reach it. The `allowed_ips` list rejects requests from other source addresses, but it does **not** encrypt traffic or authenticate a device; someone with access to the Wi-Fi traffic path could observe photos or alter the page delivered to a client.

* Use this setup only on a trusted private home network. Do not use public or guest Wi-Fi, and do not forward port `8080` through your router.
* Give the iPad a DHCP reservation and keep `allowed_ips` limited to `127.0.0.1`, `::1`, and that exact iPad address. Do not use a subnet, wildcard, or broad address range.
* Configure a host firewall or access point that filters client-to-client traffic to allow inbound TCP port `8080` only from the reserved iPad address. A router firewall may not filter traffic between devices on the same Wi-Fi, so verify that the rule actually applies.
* If you need access from an untrusted network, do not expose this HTTP port; use a VPN or an HTTPS endpoint with authentication.

### 3. Add and prepare your photos
Create numbered, underscore-separated folders inside `~/WallpaperChannels/` (hidden folders like `.ipad` and empty folders are skipped automatically):

```text
~/WallpaperChannels/
├── 01_Famous_Paintings/
│   ├── starry_night.jpg
│   ├── captions.json       # Optional
│   └── .ipad/              # Created automatically by prep_photos.sh
├── 02_Famous_Places/
└── 03_Our_Images/
```

Run the photo prep script whenever you add new images:
```bash
./prep_photos.sh
```
* Converts `.HEIC` / `.HEIF` to 4K (`3840px`) `.jpg` and backs up originals to `.originals/`.
* Shrinks oversized images (> `3840px`) down to 4K.
* Generates `1536px` `.jpg` copies inside `.ipad/` for the iPad mini 2.

*(Optional)* Add a `captions.json` file inside any folder to show a title and description in the bottom-right corner:
```json
{
  "starry_night.jpg": {
    "title": "The Starry Night",
    "desc": "Vincent van Gogh, 1889 • Oil on canvas"
  }
}
```
If `captions.json` is missing, malformed, or omits a photo, the caption area simply stays hidden.

### 4. Start the local server
```bash
./start_frame.sh
```
* Click **Allow** if macOS Monterey's Firewall asks about `python3`.
* The script prints both your Mac URL (`http://localhost:8080`) and your iPad Wi-Fi URL (`http://<mac-ip>:8080`).
* Quick health check: open `http://localhost:8080/api/health` in Safari.
* Apply the network restrictions in **Network Security (Important)** above; the macOS app-firewall prompt alone does not restrict traffic to the iPad's IP.

To stop the server later:
```bash
./stop_frame.sh
```

---

## Going Live on Each Device

### iPad mini 2 (iOS 12.5.8)
1. Open Safari on the iPad and go to `http://<your-mac-ip>:8080`.
2. Tap the **Share** icon → **Add to Home Screen**.
3. Launch **Digital Frame** from the Home Screen for true fullscreen.
   * *Note:* iOS keeps `localStorage` separate between Safari and Home Screen apps, so pick your preferred overlay settings after launching from the Home Screen.
4. **Touch Controls:**
   * Swipe Left / Right → Switch channel
   * Tap bottom-left corner → Toggle clock & weather
   * Tap bottom-right corner → Toggle captions
   * Double-tap center → Open auto-hiding control bar (channels, Prev, Pause, Next, Clock, Captions, Pure Art, Sec, Interval, Reload)

### Mac + 55" Samsung TV
1. Build and run the Swift wrapper using `mac-wrapper/README.md`.
2. On the Samsung TV remote:
   * **Picture → Picture Size Settings → Fit to Screen = On** (prevents HDMI edges from clipping the clock).
   * **General → System Manager → Time:** Set **On Timer** (`07:00`, Mac HDMI input) and **Off Timer** (`23:00`).
   * **General → Eco Solution → Auto Power Off = On** (turns off TV when Mac sleeps).
3. On macOS Monterey:
   * **System Preferences → Energy Saver / Battery → Schedule:** Set Wake at `06:55` and Sleep at `23:05`.

---

## Eyes-Free Shortcuts (Mac & Bluetooth Numpad)

| Action | Numpad | Mac Keyboard |
| :--- | :--- | :--- |
| **Jump to Channel 1–9** | `1`–`9` | `1`–`9` |
| **Next / Prev Channel** | `+` / `-` | `Right` / `Left` |
| **Next Photo** | `Enter` | `Space` or `Down` |
| **Previous Photo** | `/` | `Up` |
| **Pause / Resume** | `*` | `P` |
| **Toggle Clock** | `0` | `H` |
| **Toggle Captions** | `.` *(or Swiss `,`)* | `I` |
| **Pure Art / Restore** | `Clear` | `Z` |
| **Toggle Seconds** | `=` | `S` |
| **Reload Frame** | `Backspace` | `R` |
| **Shortcut Legend** | — | `?` (`Esc` closes) |
| **Quit Mac App** | — | `Cmd + Q` |

* Every action flashes a 2-second confirmation pill.
* On map channels (Zoom Earth / Google Earth), typing inside search bars passes straight through normally.