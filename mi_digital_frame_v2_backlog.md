# Multi-Channel Digital Frame — V2 Backlog

Features intentionally left out of Lean V1 to keep the first build small, read-only, fast, and easy to maintain.

## Quick Wins (Low Effort)
* **Markdown Captions (`captions.md`):** Support a plain Markdown caption file inside photo folders so you don't have to worry about JSON commas or quotes.
* **Automatic Night Dimming:** Apply a scheduled `rgba(0,0,0,0.45)` full-screen dimmer between 22:00 and 07:00 with a manual `D` hotkey toggle.
* **Large Centered Overlay Mode:** Add a third clock state (`L` key) that scales the corner clock to `140px` in the center of photo channels.
* **Adaptive 60s/1s Clock Timer:** Switch the JS clock loop to 60-second ticks when seconds are hidden.

## Bigger Upgrades (Medium–High Effort)
* **Local-Only Settings Page (`/settings`):** A simple web form for editing `config.json` values (slideshow interval, sleep hours, weather coordinates, map URLs) without opening a text editor.
  * *Security constraint:* Restrict write (`POST`) requests strictly to localhost (`127.0.0.1` and `::1`) so the iPad and other Wi-Fi devices remain read-only.
  * *Safety guardrail:* Keep `allowed_ips` and `port` out of the web form so a typo cannot lock you out of your own Mac.
* **On-the-Fly Image Resizing & `.heic` Conversion:** Convert raw iPhone `.heic` photos automatically in the background using macOS `sips` with atomic `.tmp` writes into a `.cache/` folder.
* **Auto-Captions from Photo EXIF:** Automatically read the date taken and city from personal photos in `Our Images` when no manual caption exists.
* **Floating Clock Over Live Maps:** Upgrade the Mac wrapper to two stacked `WKWebView`s with a custom `hitTest(_:)` click-through override so the corner clock floats over interactive Zoom Earth and Google Earth maps.
* **URL Secret Key & Session Cookie Auth:** Add `?key=SECRET` validation and `HttpOnly` cookies on top of the local IP allowlist.