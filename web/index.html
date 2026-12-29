<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Digital Frame</title>
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
  <meta name="apple-mobile-web-app-title" content="Digital Frame">
  <meta name="mobile-web-app-capable" content="yes">
  <meta name="format-detection" content="telephone=no">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <div id="app" class="app-root">
    <!-- Photo Channel Layer (Exactly 2 persistent <img> slots) -->
    <div id="photo-layer" class="layer is-hidden">
      <div id="slot-a" class="photo-slot">
        <div id="bg-a" class="photo-bg"></div>
        <img id="img-a" class="photo-img" alt="" decoding="async">
      </div>
      <div id="slot-b" class="photo-slot">
        <div id="bg-b" class="photo-bg"></div>
        <img id="img-b" class="photo-img" alt="" decoding="async">
      </div>

      <!-- Empty / Waiting message when a channel has no photos yet -->
      <div id="photo-empty" class="empty-message is-hidden">
        <div class="empty-title">No photos found</div>
        <div class="empty-sub">Drop .jpg or .png files into your channel folder and reload.</div>
      </div>

      <!-- Bottom-left gradient scrim + Clock & Weather widget -->
      <div id="clock-scrim" class="corner-scrim scrim-bottom-left"></div>
      <div id="clock-widget" class="clock-widget">
        <div id="corner-time" class="corner-time">--:--</div>
        <div class="corner-meta">
          <span id="corner-date" class="corner-date">---</span>
          <span id="weather-sep" class="meta-sep is-hidden">&bull;</span>
          <span id="weather-block" class="weather-block is-hidden">
            <span id="weather-icon" class="weather-icon" aria-hidden="true"></span>
            <span id="weather-temp" class="weather-temp">--&deg;C</span>
          </span>
        </div>
      </div>

      <!-- Bottom-right gradient scrim + Optional Image Caption -->
      <div id="caption-scrim" class="corner-scrim scrim-bottom-right is-empty"></div>
      <div id="caption-widget" class="caption-widget is-empty">
        <div id="caption-title" class="caption-title"></div>
        <div id="caption-desc" class="caption-desc"></div>
      </div>

      <!-- Invisible 120x120px touch zones for iPad corner toggles -->
      <div id="tap-bottom-left" class="corner-tap-zone tap-left" aria-label="Toggle clock"></div>
      <div id="tap-bottom-right" class="corner-tap-zone tap-right" aria-label="Toggle captions"></div>
    </div>

    <!-- Flip Clock Channel Layer -->
    <div id="flip-layer" class="layer flip-layer is-hidden">
      <div id="flip-stage" class="flip-stage hide-seconds">
        <div class="flip-row">
          <div id="flip-hours" class="flip-card" aria-label="Hours">
            <div class="flip-half flip-static-top"><span class="flip-digit">00</span></div>
            <div class="flip-half flip-static-bottom"><span class="flip-digit">00</span></div>
            <div class="flip-half flip-anim-top"><span class="flip-digit">00</span></div>
            <div class="flip-half flip-anim-bottom"><span class="flip-digit">00</span></div>
            <div class="flip-split-line"></div>
          </div>
          <div id="flip-minutes" class="flip-card" aria-label="Minutes">
            <div class="flip-half flip-static-top"><span class="flip-digit">00</span></div>
            <div class="flip-half flip-static-bottom"><span class="flip-digit">00</span></div>
            <div class="flip-half flip-anim-top"><span class="flip-digit">00</span></div>
            <div class="flip-half flip-anim-bottom"><span class="flip-digit">00</span></div>
            <div class="flip-split-line"></div>
          </div>
          <div id="flip-seconds" class="flip-card flip-card-seconds" aria-label="Seconds">
            <div class="flip-half flip-static-top"><span class="flip-digit">00</span></div>
            <div class="flip-half flip-static-bottom"><span class="flip-digit">00</span></div>
            <div class="flip-half flip-anim-top"><span class="flip-digit">00</span></div>
            <div class="flip-half flip-anim-bottom"><span class="flip-digit">00</span></div>
            <div class="flip-split-line"></div>
          </div>
        </div>
        <div id="flip-date" class="flip-date">---</div>
      </div>
    </div>

    <!-- Startup / Offline Loading Overlay (shown only before first channel load) -->
    <div id="boot-screen" class="boot-screen">
      <div id="boot-title" class="boot-title">Connecting to Digital Frame&hellip;</div>
      <div id="boot-sub" class="boot-sub">Retrying automatically every 30 seconds</div>
    </div>

    <!-- 2-Second Translucent Feedback Pill -->
    <div id="feedback-pill" class="feedback-pill" role="status" aria-live="polite"></div>

    <!-- Subtle Offline Dot (only if server drops after initial load) -->
    <div id="offline-dot" class="offline-dot is-hidden" title="Server unreachable"></div>

    <!-- Auto-hiding Minimal Control Bar (double-tap center on iPad) -->
    <div id="control-bar" class="control-bar" aria-hidden="true">
      <div id="control-channels" class="control-row control-channels"></div>
      <div class="control-row control-actions">
        <button type="button" id="btn-prev" class="ctrl-btn">Prev</button>
        <button type="button" id="btn-pause" class="ctrl-btn">Pause</button>
        <button type="button" id="btn-next" class="ctrl-btn">Next</button>
        <span class="ctrl-divider"></span>
        <button type="button" id="btn-clock" class="ctrl-btn">Clock</button>
        <button type="button" id="btn-captions" class="ctrl-btn">Captions</button>
        <button type="button" id="btn-pure" class="ctrl-btn">Pure Art</button>
        <button type="button" id="btn-seconds" class="ctrl-btn">Sec</button>
        <button type="button" id="btn-interval" class="ctrl-btn">5m</button>
        <button type="button" id="btn-reload" class="ctrl-btn ctrl-btn-accent">Reload</button>
      </div>
    </div>

    <!-- Shortcut Legend Overlay (? key) -->
    <div id="legend-overlay" class="legend-overlay" aria-hidden="true">
      <div class="legend-card">
        <div class="legend-header">
          <div class="legend-title">Keyboard &amp; Numpad Shortcuts</div>
          <div class="legend-hint">Press ? or Esc to close</div>
        </div>
        <table class="legend-table">
          <thead>
            <tr>
              <th>Action</th>
              <th>Numpad</th>
              <th>Mac Keyboard</th>
            </tr>
          </thead>
          <tbody>
            <tr><td>Jump to Channel 1&ndash;9</td><td><kbd>1</kbd>&ndash;<kbd>9</kbd></td><td><kbd>1</kbd>&ndash;<kbd>9</kbd></td></tr>
            <tr><td>Next / Prev Channel</td><td><kbd>+</kbd> / <kbd>&minus;</kbd></td><td><kbd>&rarr;</kbd> / <kbd>&larr;</kbd></td></tr>
            <tr><td>Next Photo</td><td><kbd>Enter</kbd></td><td><kbd>Space</kbd> / <kbd>&darr;</kbd></td></tr>
            <tr><td>Previous Photo</td><td><kbd>/</kbd></td><td><kbd>&uarr;</kbd></td></tr>
            <tr><td>Pause / Resume</td><td><kbd>*</kbd></td><td><kbd>P</kbd></td></tr>
            <tr><td>Toggle Clock</td><td><kbd>0</kbd></td><td><kbd>H</kbd></td></tr>
            <tr><td>Toggle Captions</td><td><kbd>.</kbd></td><td><kbd>I</kbd></td></tr>
            <tr><td>Pure Art / Restore</td><td><kbd>Clear</kbd></td><td><kbd>Z</kbd></td></tr>
            <tr><td>Toggle Seconds</td><td><kbd>=</kbd></td><td><kbd>S</kbd></td></tr>
            <tr><td>Reload Frame</td><td><kbd>Backspace</kbd></td><td><kbd>R</kbd></td></tr>
            <tr><td>Shortcut Legend</td><td>&mdash;</td><td><kbd>?</kbd></td></tr>
            <tr><td>Quit Mac App</td><td>&mdash;</td><td><kbd>Cmd+Q</kbd></td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <script src="app.js"></script>
</body>
</html>
