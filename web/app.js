/* Multi-Channel Digital Frame — Lean V1
 * Strict iOS 12.5.8 (ES2017) compatibility:
 *   - No optional chaining (?.), nullish coalescing (??), or replaceAll()
 *   - Uses XMLHttpRequest with timeouts for clean offline handling
 *   - Two persistent <img> slots only (never appends new <img> nodes)
 */
(function () {
  'use strict';

  var STORAGE_KEY = 'digitalFrameStateV1';
  var SPEED_OPTIONS = [30, 60, 120, 300, 600, 1800];
  var MAX_HISTORY = 10;
  var WEATHER_INTERVAL_MS = 15 * 60 * 1000;
  var HEALTH_RETRY_MS = 30 * 1000;
  var PIXEL_SHIFT_MS = 10 * 60 * 1000;
  var CURSOR_HIDE_MS = 3000;
  var CONTROL_BAR_HIDE_MS = 8000;
  var PILL_HIDE_MS = 2000;
  var CAPTION_SWAP_MS = 300;
  var FADE_CLEANUP_MS = 950;

  var DAYS_SHORT = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  var DAYS_LONG = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  var MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var MONTHS_LONG = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December'
  ];

  var ua = navigator.userAgent || '';
  var isIOS = /iPad|iPhone|iPod/i.test(ua);

  if (isIOS) {
    document.documentElement.className += ' is-ipad';
  }

  // DOM References
  var elApp = document.getElementById('app');
  var elPhotoLayer = document.getElementById('photo-layer');
  var elFlipLayer = document.getElementById('flip-layer');
  var elPhotoEmpty = document.getElementById('photo-empty');
  var elBootScreen = document.getElementById('boot-screen');
  var elBootTitle = document.getElementById('boot-title');
  var elBootSub = document.getElementById('boot-sub');
  var elOfflineDot = document.getElementById('offline-dot');

  var slots = [
    {
      el: document.getElementById('slot-a'),
      bg: document.getElementById('bg-a'),
      img: document.getElementById('img-a')
    },
    {
      el: document.getElementById('slot-b'),
      bg: document.getElementById('bg-b'),
      img: document.getElementById('img-b')
    }
  ];

  var elClockScrim = document.getElementById('clock-scrim');
  var elClockWidget = document.getElementById('clock-widget');
  var elCornerTime = document.getElementById('corner-time');
  var elCornerDate = document.getElementById('corner-date');
  var elWeatherSep = document.getElementById('weather-sep');
  var elWeatherBlock = document.getElementById('weather-block');
  var elWeatherIcon = document.getElementById('weather-icon');
  var elWeatherTemp = document.getElementById('weather-temp');

  var elCaptionScrim = document.getElementById('caption-scrim');
  var elCaptionWidget = document.getElementById('caption-widget');
  var elCaptionTitle = document.getElementById('caption-title');
  var elCaptionDesc = document.getElementById('caption-desc');

  var elTapLeft = document.getElementById('tap-bottom-left');
  var elTapRight = document.getElementById('tap-bottom-right');

  var elFlipStage = document.getElementById('flip-stage');
  var elFlipDate = document.getElementById('flip-date');
  var flipCards = {
    hours: createFlipCardRef('flip-hours'),
    minutes: createFlipCardRef('flip-minutes'),
    seconds: createFlipCardRef('flip-seconds')
  };

  var elFeedbackPill = document.getElementById('feedback-pill');
  var elControlBar = document.getElementById('control-bar');
  var elControlChannels = document.getElementById('control-channels');
  var elBtnPrev = document.getElementById('btn-prev');
  var elBtnPause = document.getElementById('btn-pause');
  var elBtnNext = document.getElementById('btn-next');
  var elBtnClock = document.getElementById('btn-clock');
  var elBtnCaptions = document.getElementById('btn-captions');
  var elBtnPure = document.getElementById('btn-pure');
  var elBtnSeconds = document.getElementById('btn-seconds');
  var elBtnInterval = document.getElementById('btn-interval');
  var elBtnReload = document.getElementById('btn-reload');
  var elLegendOverlay = document.getElementById('legend-overlay');

  // Persisted Preferences
  var prefs = loadPrefs();

  // Runtime State
  var channels = [];
  var allChannels = [];
  var activeChannelIndex = 0;
  var activeSlotIndex = 0;
  var loadToken = 0;
  var channelStates = {};
  var currentPhotoFile = '';
  var currentPhotoHasCaption = false;
  var pureArtBackup = { clock: true, captions: true };
  var isPaused = false;
  var isOffline = false;
  var isBooted = false;
  var isLegendOpen = false;
  var isControlBarOpen = false;

  // Timers & Cache Strings
  var slideshowTimer = null;
  var healthTimer = null;
  var weatherTimer = null;
  var clockTimer = null;
  var shiftTimer = null;
  var pillTimer = null;
  var captionSwapTimer = null;
  var fadeCleanupTimer = null;
  var cursorTimer = null;
  var controlBarTimer = null;

  var lastCornerTimeStr = '';
  var lastCornerDateStr = '';
  var lastFlipDateStr = '';
  var lastFlipHours = '';
  var lastFlipMinutes = '';
  var lastFlipSeconds = '';

  // Touch Tracking
  var touchStartX = 0;
  var touchStartY = 0;
  var touchStartTime = 0;
  var touchMoved = false;
  var lastCenterTapTime = 0;

  // =========================================================
  // Helpers
  // =========================================================

  function createFlipCardRef(id) {
    var root = document.getElementById(id);
    return {
      el: root,
      staticTop: root.querySelector('.flip-static-top .flip-digit'),
      staticBottom: root.querySelector('.flip-static-bottom .flip-digit'),
      animTop: root.querySelector('.flip-anim-top .flip-digit'),
      animBottom: root.querySelector('.flip-anim-bottom .flip-digit'),
      animTimer: null
    };
  }

  function loadPrefs() {
    var defaults = {
      activeChannelId: '',
      activeChannelIndex: 0,
      showClock: true,
      showCaptions: true,
      showSeconds: false,
      customIntervalSec: 0,
      serverIntervalSec: 300
    };
    try {
      var raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        var parsed = JSON.parse(raw);
        if (parsed && typeof parsed === 'object') {
          if (typeof parsed.activeChannelId === 'string') defaults.activeChannelId = parsed.activeChannelId;
          if (typeof parsed.activeChannelIndex === 'number') defaults.activeChannelIndex = parsed.activeChannelIndex;
          if (typeof parsed.showClock === 'boolean') defaults.showClock = parsed.showClock;
          if (typeof parsed.showCaptions === 'boolean') defaults.showCaptions = parsed.showCaptions;
          if (typeof parsed.showSeconds === 'boolean') defaults.showSeconds = parsed.showSeconds;
          if (typeof parsed.customIntervalSec === 'number' && parsed.customIntervalSec > 0) {
            defaults.customIntervalSec = parsed.customIntervalSec;
          }
        }
      }
    } catch (err) {
      // Ignore storage errors (e.g. private browsing)
    }
    return defaults;
  }

  function savePrefs() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({
        activeChannelId: prefs.activeChannelId,
        activeChannelIndex: prefs.activeChannelIndex,
        showClock: prefs.showClock,
        showCaptions: prefs.showCaptions,
        showSeconds: prefs.showSeconds,
        customIntervalSec: prefs.customIntervalSec
      }));
    } catch (err) {
      // Ignore storage errors
    }
  }

  function getActiveIntervalSec() {
    if (prefs.customIntervalSec && prefs.customIntervalSec > 0) {
      return prefs.customIntervalSec;
    }
    if (prefs.serverIntervalSec && prefs.serverIntervalSec > 0) {
      return prefs.serverIntervalSec;
    }
    return 300;
  }

  function formatIntervalLabel(sec) {
    if (sec < 60) {
      return sec + 's';
    }
    return Math.round(sec / 60) + 'm';
  }

  function pad2(n) {
    return n < 10 ? '0' + n : String(n);
  }

  function addClass(el, cls) {
    if (!el) return;
    if (el.classList) {
      el.classList.add(cls);
    } else if ((' ' + el.className + ' ').indexOf(' ' + cls + ' ') === -1) {
      el.className = (el.className + ' ' + cls).trim();
    }
  }

  function removeClass(el, cls) {
    if (!el) return;
    if (el.classList) {
      el.classList.remove(cls);
    } else {
      el.className = (' ' + el.className + ' ').replace(' ' + cls + ' ', ' ').trim();
    }
  }

  function hasClass(el, cls) {
    if (!el) return false;
    if (el.classList) {
      return el.classList.contains(cls);
    }
    return (' ' + el.className + ' ').indexOf(' ' + cls + ' ') !== -1;
  }

  function httpGetJson(url, timeoutMs, callback) {
    var xhr = new XMLHttpRequest();
    var done = false;
    xhr.open('GET', url, true);
    xhr.timeout = timeoutMs || 8000;
    xhr.onreadystatechange = function () {
      if (xhr.readyState !== 4 || done) return;
      done = true;
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          var data = JSON.parse(xhr.responseText);
          callback(null, data);
        } catch (parseErr) {
          callback(parseErr, null);
        }
      } else {
        callback(new Error('HTTP ' + xhr.status), null);
      }
    };
    xhr.onerror = function () {
      if (done) return;
      done = true;
      callback(new Error('Network error'), null);
    };
    xhr.ontimeout = function () {
      if (done) return;
      done = true;
      callback(new Error('Timeout'), null);
    };
    try {
      xhr.send(null);
    } catch (sendErr) {
      if (!done) {
        done = true;
        callback(sendErr, null);
      }
    }
  }

  function getHashChannelIndex() {
    var hash = window.location.hash || '';
    var match = hash.match(/#ch=(\d+)/);
    if (match && match[1]) {
      return parseInt(match[1], 10);
    }
    return null;
  }

  function getCurrentChannel() {
    if (!channels.length) return null;
    if (activeChannelIndex < 0 || activeChannelIndex >= channels.length) {
      activeChannelIndex = 0;
    }
    return channels[activeChannelIndex];
  }

  function showPill(text) {
    if (!text) return;
    elFeedbackPill.textContent = text;
    addClass(elFeedbackPill, 'is-visible');
    if (pillTimer) {
      clearTimeout(pillTimer);
    }
    pillTimer = setTimeout(function () {
      removeClass(elFeedbackPill, 'is-visible');
      pillTimer = null;
    }, PILL_HIDE_MS);
  }

  function setOfflineState(offline) {
    isOffline = offline;
    if (offline) {
      removeClass(elOfflineDot, 'is-hidden');
      startHealthPolling();
    } else {
      addClass(elOfflineDot, 'is-hidden');
      stopHealthPolling();
    }
  }

  function startHealthPolling() {
    if (healthTimer) return;
    healthTimer = setInterval(function () {
      httpGetJson('/api/health', 5000, function (err, data) {
        if (!err && data && data.status === 'ok') {
          if (typeof data.slideshow_interval_sec === 'number' && data.slideshow_interval_sec > 0) {
            prefs.serverIntervalSec = data.slideshow_interval_sec;
            updateControlBarUI();
          }
          setOfflineState(false);
          if (!isBooted) {
            loadFrameData(false, false);
          } else {
            fetchWeather();
          }
        }
      });
    }, HEALTH_RETRY_MS);
  }

  function stopHealthPolling() {
    if (healthTimer) {
      clearInterval(healthTimer);
      healthTimer = null;
    }
  }

  // =========================================================
  // Weather Icons (7 clean monochrome WMO buckets)
  // =========================================================

  function getWeatherSvg(code, isDay) {
    var c = typeof code === 'number' ? code : -1;
    var day = isDay === 0 ? 0 : 1;

    // 0: Clear (Sun or Moon)
    if (c === 0) {
      if (day === 1) {
        return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round">' +
          '<circle cx="12" cy="12" r="4.2"/>' +
          '<line x1="12" y1="2.5" x2="12" y2="5"/>' +
          '<line x1="12" y1="19" x2="12" y2="21.5"/>' +
          '<line x1="2.5" y1="12" x2="5" y2="12"/>' +
          '<line x1="19" y1="12" x2="21.5" y2="12"/>' +
          '<line x1="5.3" y1="5.3" x2="7.1" y2="7.1"/>' +
          '<line x1="16.9" y1="16.9" x2="18.7" y2="18.7"/>' +
          '<line x1="5.3" y1="18.7" x2="7.1" y2="16.9"/>' +
          '<line x1="16.9" y1="7.1" x2="18.7" y2="5.3"/>' +
          '</svg>';
      }
      return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M19.5 14.5A8 8 0 0 1 9.5 4.5a7.5 7.5 0 1 0 10 10z"/>' +
        '</svg>';
    }

    // 1-2: Partly Cloudy
    if (c === 1 || c === 2) {
      if (day === 1) {
        return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' +
          '<path d="M12.5 5.5a3.5 3.5 0 0 1 5.6 2.8"/>' +
          '<line x1="14.5" y1="2.5" x2="14.5" y2="3.8"/>' +
          '<line x1="20.2" y1="7.8" x2="21.3" y2="7.8"/>' +
          '<line x1="18.8" y1="4" x2="19.6" y2="3.2"/>' +
          '<path d="M7 18.5h9.5a3.5 3.5 0 0 0 .4-7 5 5 0 0 0-9.6-1.2A3.8 3.8 0 0 0 7 18.5z"/>' +
          '</svg>';
      }
      return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M18.8 10.6a4 4 0 0 0-4.4-5.9 3.6 3.6 0 0 1 4.4 5.9z"/>' +
        '<path d="M7 18.5h9.5a3.5 3.5 0 0 0 .4-7 5 5 0 0 0-9.6-1.2A3.8 3.8 0 0 0 7 18.5z"/>' +
        '</svg>';
    }

    // 3: Overcast
    if (c === 3) {
      return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M6.5 18h10.5a4 4 0 0 0 .5-7.9A5.5 5.5 0 0 0 7 8.8 4.2 4.2 0 0 0 6.5 18z"/>' +
        '</svg>';
    }

    // 45, 48: Fog
    if (c === 45 || c === 48) {
      return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round">' +
        '<line x1="4" y1="9" x2="20" y2="9"/>' +
        '<line x1="6" y1="13" x2="18" y2="13"/>' +
        '<line x1="4" y1="17" x2="16" y2="17"/>' +
        '</svg>';
    }

    // 51-67, 80-82: Rain
    if ((c >= 51 && c <= 67) || (c >= 80 && c <= 82)) {
      return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M6.5 15h10.5a3.5 3.5 0 0 0 .4-7 5 5 0 0 0-9.6-1.2A3.6 3.6 0 0 0 6.5 15z"/>' +
        '<line x1="8.5" y1="18" x2="7.5" y2="20.5"/>' +
        '<line x1="12.5" y1="18" x2="11.5" y2="20.5"/>' +
        '<line x1="16.5" y1="18" x2="15.5" y2="20.5"/>' +
        '</svg>';
    }

    // 71-77, 85-86: Snow
    if ((c >= 71 && c <= 77) || (c >= 85 && c <= 86)) {
      return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M6.5 15h10.5a3.5 3.5 0 0 0 .4-7 5 5 0 0 0-9.6-1.2A3.6 3.6 0 0 0 6.5 15z"/>' +
        '<circle cx="8.5" cy="19" r="0.9" fill="currentColor"/>' +
        '<circle cx="12.5" cy="20.2" r="0.9" fill="currentColor"/>' +
        '<circle cx="16.2" cy="19" r="0.9" fill="currentColor"/>' +
        '</svg>';
    }

    // 95-99: Thunderstorm
    if (c >= 95 && c <= 99) {
      return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M6.5 14.5h10.5a3.5 3.5 0 0 0 .4-7 5 5 0 0 0-9.6-1.2A3.6 3.6 0 0 0 6.5 14.5z"/>' +
        '<polyline points="12.5,14.5 10.2,18.2 13,18.2 11.2,21.5"/>' +
        '</svg>';
    }

    return '';
  }

  function hideWeather() {
    addClass(elWeatherSep, 'is-hidden');
    addClass(elWeatherBlock, 'is-hidden');
  }

  function fetchWeather() {
    httpGetJson('/api/weather', 8000, function (err, data) {
      if (err || !data || typeof data.temp !== 'number' || isNaN(data.temp)) {
        hideWeather();
        return;
      }
      var svg = getWeatherSvg(data.code, data.is_day);
      if (!svg) {
        hideWeather();
        return;
      }
      elWeatherIcon.innerHTML = svg;
      elWeatherTemp.textContent = Math.round(data.temp) + '\u00B0C';
      removeClass(elWeatherSep, 'is-hidden');
      removeClass(elWeatherBlock, 'is-hidden');
    });
  }

  // =========================================================
  // Clock & Flip Clock Loop (Single 1-Second Interval)
  // =========================================================

  function setFlipCardInstant(cardRef, value) {
    if (cardRef.animTimer) {
      clearTimeout(cardRef.animTimer);
      cardRef.animTimer = null;
    }
    removeClass(cardRef.el, 'is-flipping');
    cardRef.staticTop.textContent = value;
    cardRef.staticBottom.textContent = value;
    cardRef.animTop.textContent = value;
    cardRef.animBottom.textContent = value;
  }

  function animateFlipCard(cardRef, oldVal, newVal) {
    if (oldVal === '' || oldVal === newVal) {
      setFlipCardInstant(cardRef, newVal);
      return;
    }
    if (cardRef.animTimer) {
      clearTimeout(cardRef.animTimer);
      cardRef.animTimer = null;
    }
    removeClass(cardRef.el, 'is-flipping');
    cardRef.staticTop.textContent = newVal;
    cardRef.staticBottom.textContent = oldVal;
    cardRef.animTop.textContent = oldVal;
    cardRef.animBottom.textContent = newVal;

    // Force reflow so rapid ticks re-trigger animation cleanly
    void cardRef.el.offsetWidth;
    addClass(cardRef.el, 'is-flipping');

    cardRef.animTimer = setTimeout(function () {
      removeClass(cardRef.el, 'is-flipping');
      cardRef.staticBottom.textContent = newVal;
      cardRef.animTop.textContent = newVal;
      cardRef.animTimer = null;
    }, 520);
  }

  function updateClocks() {
    var now = new Date();
    var hh = pad2(now.getHours());
    var mm = pad2(now.getMinutes());
    var ss = pad2(now.getSeconds());

    var cornerTimeStr = prefs.showSeconds ? (hh + ':' + mm + ':' + ss) : (hh + ':' + mm);
    if (cornerTimeStr !== lastCornerTimeStr) {
      lastCornerTimeStr = cornerTimeStr;
      elCornerTime.textContent = cornerTimeStr;
    }

    var cornerDateStr = DAYS_SHORT[now.getDay()] + ', ' + now.getDate() + ' ' + MONTHS_SHORT[now.getMonth()];
    if (cornerDateStr !== lastCornerDateStr) {
      lastCornerDateStr = cornerDateStr;
      elCornerDate.textContent = cornerDateStr;
    }

    var flipDateStr = DAYS_LONG[now.getDay()] + ', ' + now.getDate() + ' ' + MONTHS_LONG[now.getMonth()];
    if (flipDateStr !== lastFlipDateStr) {
      lastFlipDateStr = flipDateStr;
      elFlipDate.textContent = flipDateStr;
    }

    if (hh !== lastFlipHours) {
      animateFlipCard(flipCards.hours, lastFlipHours, hh);
      lastFlipHours = hh;
    }
    if (mm !== lastFlipMinutes) {
      animateFlipCard(flipCards.minutes, lastFlipMinutes, mm);
      lastFlipMinutes = mm;
    }
    if (prefs.showSeconds && ss !== lastFlipSeconds) {
      animateFlipCard(flipCards.seconds, lastFlipSeconds, ss);
      lastFlipSeconds = ss;
    } else if (!prefs.showSeconds && ss !== lastFlipSeconds) {
      setFlipCardInstant(flipCards.seconds, ss);
      lastFlipSeconds = ss;
    }
  }

  function syncFlipSecondsMode() {
    if (prefs.showSeconds) {
      removeClass(elFlipStage, 'hide-seconds');
      addClass(elFlipStage, 'show-seconds');
    } else {
      removeClass(elFlipStage, 'show-seconds');
      addClass(elFlipStage, 'hide-seconds');
    }
    updateClocks();
  }

  // =========================================================
  // Screen Protection: 10-Minute CSS Pixel Shift (±2px to ±4px)
  // =========================================================

  function randomShiftPx() {
    var mag = 2 + Math.floor(Math.random() * 3); // 2, 3, or 4
    return Math.random() < 0.5 ? -mag : mag;
  }

  function applyPixelShift() {
    var cx = randomShiftPx();
    var cy = randomShiftPx();
    var tx = 'translate(' + cx + 'px, ' + cy + 'px)';
    elClockWidget.style.webkitTransform = tx;
    elClockWidget.style.transform = tx;

    var rx = randomShiftPx();
    var ry = randomShiftPx();
    var rtx = 'translate(' + rx + 'px, ' + ry + 'px)';
    elCaptionWidget.style.webkitTransform = rtx;
    elCaptionWidget.style.transform = rtx;

    var fx = randomShiftPx();
    var fy = randomShiftPx();
    var ftx = 'translate(' + fx + 'px, ' + fy + 'px)';
    elFlipStage.style.webkitTransform = ftx;
    elFlipStage.style.transform = ftx;
  }

  // =========================================================
  // Overlays: Clock & Captions
  // =========================================================

  function syncOverlayVisibility() {
    if (prefs.showClock) {
      removeClass(elClockWidget, 'is-overlay-hidden');
      removeClass(elClockScrim, 'is-overlay-hidden');
    } else {
      addClass(elClockWidget, 'is-overlay-hidden');
      addClass(elClockScrim, 'is-overlay-hidden');
    }

    if (prefs.showCaptions && currentPhotoHasCaption) {
      removeClass(elCaptionWidget, 'is-overlay-hidden');
      removeClass(elCaptionScrim, 'is-overlay-hidden');
      removeClass(elCaptionWidget, 'is-empty');
      removeClass(elCaptionScrim, 'is-empty');
    } else {
      addClass(elCaptionWidget, 'is-overlay-hidden');
      addClass(elCaptionScrim, 'is-overlay-hidden');
      if (!currentPhotoHasCaption) {
        addClass(elCaptionWidget, 'is-empty');
        addClass(elCaptionScrim, 'is-empty');
      }
    }

    updateControlBarUI();
  }

  function applyCaptionForPhoto(channel, filename, animate) {
    var captionsMap = channel && channel.captions && typeof channel.captions === 'object' ? channel.captions : null;
    var entry = captionsMap && filename ? captionsMap[filename] : null;
    var title = entry && typeof entry.title === 'string' ? entry.title.trim() : '';
    var desc = entry && typeof entry.desc === 'string' ? entry.desc.trim() : '';
    var hasCaption = title.length > 0 || desc.length > 0;

    if (captionSwapTimer) {
      clearTimeout(captionSwapTimer);
      captionSwapTimer = null;
    }

    function writeCaptionDom() {
      elCaptionTitle.textContent = title;
      elCaptionDesc.textContent = desc;
      elCaptionTitle.style.display = title.length > 0 ? 'block' : 'none';
      elCaptionDesc.style.display = desc.length > 0 ? 'block' : 'none';
      currentPhotoHasCaption = hasCaption;
      removeClass(elCaptionWidget, 'is-swapping');
      syncOverlayVisibility();
    }

    if (animate && prefs.showCaptions && (currentPhotoHasCaption || hasCaption)) {
      addClass(elCaptionWidget, 'is-swapping');
      captionSwapTimer = setTimeout(writeCaptionDom, CAPTION_SWAP_MS);
    } else {
      writeCaptionDom();
    }
  }

  // =========================================================
  // Shuffle Bag, History & Two-Slot Image Renderer
  // =========================================================

  function shuffleArray(arr) {
    var copy = arr.slice();
    var i, j, tmp;
    for (i = copy.length - 1; i > 0; i--) {
      j = Math.floor(Math.random() * (i + 1));
      tmp = copy[i];
      copy[i] = copy[j];
      copy[j] = tmp;
    }
    return copy;
  }

  function getChannelState(channel) {
    if (!channelStates[channel.id]) {
      channelStates[channel.id] = {
        bag: [],
        history: [],
        historyIndex: -1
      };
    }
    return channelStates[channel.id];
  }

  function drawNextFromBag(channel, st) {
    var files = channel.files || [];
    if (!files.length) return '';
    if (!st.bag.length) {
      st.bag = shuffleArray(files);
      // Avoid repeating the same photo right at the reshuffle edge
      if (st.bag.length > 1 && st.historyIndex >= 0 && st.bag[st.bag.length - 1] === st.history[st.historyIndex]) {
        var swapIdx = 0;
        var tmp = st.bag[swapIdx];
        st.bag[swapIdx] = st.bag[st.bag.length - 1];
        st.bag[st.bag.length - 1] = tmp;
      }
    }
    return st.bag.pop();
  }

  function encodePathPart(part) {
    return encodeURIComponent(part)
      .replace(/'/g, '%27')
      .replace(/\(/g, '%28')
      .replace(/\)/g, '%29');
  }

  function buildImageUrl(channelId, filename) {
    var url = '/api/image/' + encodePathPart(channelId) + '/' + encodePathPart(filename);
    if (isIOS) {
      url += '?size=ipad';
    }
    return url;
  }

  function clearInactiveSlotBg(slotIdx) {
    var slot = slots[slotIdx];
    if (slot) {
      slot.bg.style.backgroundImage = 'none';
      removeClass(slot.el, 'is-portrait');
    }
  }

  function showPhoto(channel, filename, animateCaption) {
    if (!channel || !filename) return;
    addClass(elPhotoEmpty, 'is-hidden');

    var token = ++loadToken;
    var nextIdx = activeSlotIndex === 0 ? 1 : 0;
    var curSlot = slots[activeSlotIndex];
    var nextSlot = slots[nextIdx];
    var imgUrl = buildImageUrl(channel.id, filename);

    // If the exact same image is already visible in the active slot, just refresh caption
    if (currentPhotoFile === filename && hasClass(curSlot.el, 'is-visible') && curSlot.img.getAttribute('data-url') === imgUrl) {
      applyCaptionForPhoto(channel, filename, false);
      return;
    }

    nextSlot.img.onload = function () {
      if (token !== loadToken) return;
      var nw = nextSlot.img.naturalWidth || 0;
      var nh = nextSlot.img.naturalHeight || 0;
      var isPortrait = nh > nw && nw > 0;

      if (isPortrait) {
        nextSlot.bg.style.backgroundImage = 'url("' + imgUrl.replace(/"/g, '%22') + '")';
        addClass(nextSlot.el, 'is-portrait');
      } else {
        nextSlot.bg.style.backgroundImage = 'none';
        removeClass(nextSlot.el, 'is-portrait');
      }

      addClass(nextSlot.el, 'is-visible');
      removeClass(curSlot.el, 'is-visible');
      activeSlotIndex = nextIdx;
      currentPhotoFile = filename;
      applyCaptionForPhoto(channel, filename, animateCaption);

      if (fadeCleanupTimer) {
        clearTimeout(fadeCleanupTimer);
      }
      var oldIdx = activeSlotIndex === 0 ? 1 : 0;
      fadeCleanupTimer = setTimeout(function () {
        clearInactiveSlotBg(oldIdx);
        fadeCleanupTimer = null;
      }, FADE_CLEANUP_MS);
    };

    nextSlot.img.onerror = function () {
      if (token !== loadToken) return;
      // Check health silently in case Mac went to sleep
      httpGetJson('/api/health', 5000, function (err, data) {
        if (err || !data || data.status !== 'ok') {
          setOfflineState(true);
        }
      });
    };

    nextSlot.img.setAttribute('data-url', imgUrl);
    nextSlot.img.src = imgUrl;
  }

  function advancePhoto(isManual) {
    var ch = getCurrentChannel();
    if (!ch || ch.type !== 'photos') return;
    var files = ch.files || [];
    if (!files.length) {
      removeClass(elPhotoEmpty, 'is-hidden');
      currentPhotoHasCaption = false;
      syncOverlayVisibility();
      return;
    }
    if (files.length === 1) {
      showPhoto(ch, files[0], false);
      if (isManual) {
        resetSlideshowTimer();
        showPill('Only 1 photo');
      }
      return;
    }

    var st = getChannelState(ch);
    var nextFile = '';
    if (st.historyIndex < st.history.length - 1) {
      st.historyIndex += 1;
      nextFile = st.history[st.historyIndex];
    } else {
      nextFile = drawNextFromBag(ch, st);
      st.history.push(nextFile);
      if (st.history.length > MAX_HISTORY + 1) {
        st.history.shift();
      }
      st.historyIndex = st.history.length - 1;
    }

    showPhoto(ch, nextFile, true);
    if (isManual) {
      resetSlideshowTimer();
    }
  }

  function previousPhoto() {
    var ch = getCurrentChannel();
    if (!ch || ch.type !== 'photos') return;
    var files = ch.files || [];
    if (files.length <= 1) {
      showPill('No previous photo');
      return;
    }
    var st = getChannelState(ch);
    if (st.historyIndex > 0) {
      st.historyIndex -= 1;
      showPhoto(ch, st.history[st.historyIndex], true);
      resetSlideshowTimer();
    } else {
      showPill('Start of history');
    }
  }

  function clearSlideshowTimer() {
    if (slideshowTimer) {
      clearInterval(slideshowTimer);
      slideshowTimer = null;
    }
  }

  function resetSlideshowTimer() {
    clearSlideshowTimer();
    var ch = getCurrentChannel();
    if (!ch || ch.type !== 'photos' || isPaused) return;
    var ms = getActiveIntervalSec() * 1000;
    slideshowTimer = setInterval(function () {
      advancePhoto(false);
    }, ms);
  }

  // =========================================================
  // Channel Switching
  // =========================================================

  function renderChannel(index, showFeedback) {
    if (!channels.length) return;
    var total = channels.length;
    activeChannelIndex = ((index % total) + total) % total;
    var ch = channels[activeChannelIndex];

    prefs.activeChannelId = ch.id;
    prefs.activeChannelIndex = activeChannelIndex;
    savePrefs();

    if (ch.type === 'clock') {
      clearSlideshowTimer();
      addClass(elPhotoLayer, 'is-hidden');
      removeClass(elFlipLayer, 'is-hidden');
      syncFlipSecondsMode();
    } else if (ch.type === 'photos') {
      addClass(elFlipLayer, 'is-hidden');
      removeClass(elPhotoLayer, 'is-hidden');
      syncOverlayVisibility();

      var files = ch.files || [];
      if (!files.length) {
        clearSlideshowTimer();
        removeClass(elPhotoEmpty, 'is-hidden');
        currentPhotoHasCaption = false;
        syncOverlayVisibility();
      } else {
        addClass(elPhotoEmpty, 'is-hidden');
        var st = getChannelState(ch);
        if (st.historyIndex >= 0 && st.history[st.historyIndex] && files.indexOf(st.history[st.historyIndex]) !== -1) {
          showPhoto(ch, st.history[st.historyIndex], false);
        } else {
          st.history = [];
          st.historyIndex = -1;
          var firstFile = drawNextFromBag(ch, st);
          st.history.push(firstFile);
          st.historyIndex = 0;
          showPhoto(ch, firstFile, false);
        }
        resetSlideshowTimer();
      }
    }

    updateControlBarUI();
    if (showFeedback) {
      showPill(ch.name || ch.id);
    }
  }

  function resolveChannelIndex(idx) {
    if (!channels.length || idx < 0) return -1;
    if (allChannels.length && idx < allChannels.length && allChannels[idx].type !== 'map') {
      var targetId = allChannels[idx].id;
      var i;
      for (i = 0; i < channels.length; i++) {
        if (channels[i].id === targetId) return i;
      }
    }
    if (idx < channels.length) return idx;
    return -1;
  }

  function switchChannelByIndex(idx) {
    var resolved = resolveChannelIndex(idx);
    if (resolved === -1) return;
    renderChannel(resolved, true);
  }

  function nextChannel() {
    if (!channels.length) return;
    renderChannel(activeChannelIndex + 1, true);
  }

  function prevChannel() {
    if (!channels.length) return;
    renderChannel(activeChannelIndex - 1, true);
  }

  // =========================================================
  // Toggles & Commands
  // =========================================================

  function isPhotoChannelActive() {
    var ch = getCurrentChannel();
    return Boolean(ch && ch.type === 'photos');
  }

  function togglePause() {
    if (!isPhotoChannelActive()) return;
    isPaused = !isPaused;
    if (isPaused) {
      clearSlideshowTimer();
      showPill('Slideshow Paused');
    } else {
      resetSlideshowTimer();
      showPill('Slideshow Resumed');
    }
    updateControlBarUI();
  }

  function toggleClock() {
    if (!isPhotoChannelActive()) return;
    prefs.showClock = !prefs.showClock;
    savePrefs();
    syncOverlayVisibility();
    showPill(prefs.showClock ? 'Clock On' : 'Clock Hidden');
  }

  function toggleCaptions() {
    if (!isPhotoChannelActive()) return;
    prefs.showCaptions = !prefs.showCaptions;
    savePrefs();
    syncOverlayVisibility();
    showPill(prefs.showCaptions ? 'Captions On' : 'Captions Hidden');
  }

  function togglePureArt() {
    if (!isPhotoChannelActive()) return;
    if (prefs.showClock || prefs.showCaptions) {
      pureArtBackup = {
        clock: prefs.showClock,
        captions: prefs.showCaptions
      };
      prefs.showClock = false;
      prefs.showCaptions = false;
      showPill('Pure Art');
    } else {
      var restoreClock = pureArtBackup.clock;
      var restoreCaptions = pureArtBackup.captions;
      if (!restoreClock && !restoreCaptions) {
        restoreClock = true;
        restoreCaptions = true;
      }
      prefs.showClock = restoreClock;
      prefs.showCaptions = restoreCaptions;
      showPill('Overlays Restored');
    }
    savePrefs();
    syncOverlayVisibility();
  }

  function toggleSeconds() {
    prefs.showSeconds = !prefs.showSeconds;
    savePrefs();
    lastCornerTimeStr = '';
    syncFlipSecondsMode();
    updateClocks();
    updateControlBarUI();
    showPill(prefs.showSeconds ? 'Seconds On' : 'Seconds Off');
  }

  function cycleInterval() {
    var current = getActiveIntervalSec();
    var idx = SPEED_OPTIONS.indexOf(current);
    var nextSec = idx === -1 ? SPEED_OPTIONS[0] : SPEED_OPTIONS[(idx + 1) % SPEED_OPTIONS.length];
    prefs.customIntervalSec = nextSec;
    savePrefs();
    resetSlideshowTimer();
    updateControlBarUI();
    showPill('Interval: ' + formatIntervalLabel(nextSec));
  }

  function toggleLegend(forceState) {
    var next = typeof forceState === 'boolean' ? forceState : !isLegendOpen;
    isLegendOpen = next;
    if (isLegendOpen) {
      addClass(elLegendOverlay, 'is-visible');
      elLegendOverlay.setAttribute('aria-hidden', 'false');
    } else {
      removeClass(elLegendOverlay, 'is-visible');
      elLegendOverlay.setAttribute('aria-hidden', 'true');
    }
  }

  function showControlBar() {
    isControlBarOpen = true;
    addClass(elControlBar, 'is-visible');
    elControlBar.setAttribute('aria-hidden', 'false');
    resetControlBarTimer();
  }

  function hideControlBar() {
    isControlBarOpen = false;
    removeClass(elControlBar, 'is-visible');
    elControlBar.setAttribute('aria-hidden', 'true');
    if (controlBarTimer) {
      clearTimeout(controlBarTimer);
      controlBarTimer = null;
    }
  }

  function toggleControlBar() {
    if (isControlBarOpen) {
      hideControlBar();
    } else {
      showControlBar();
    }
  }

  function resetControlBarTimer() {
    if (controlBarTimer) {
      clearTimeout(controlBarTimer);
    }
    if (!isControlBarOpen) return;
    controlBarTimer = setTimeout(function () {
      hideControlBar();
    }, CONTROL_BAR_HIDE_MS);
  }

  // Expose Swift-to-JS bridge
  window.frameCommand = function (cmd) {
    if (typeof cmd !== 'string') return;
    if (cmd.indexOf('ch:') === 0) {
      var idx = parseInt(cmd.slice(3), 10);
      if (!isNaN(idx)) {
        // Resolve map indices cleanly if Mac wrapper indexes allChannels
        switchChannelByIndex(idx);
      }
      return;
    }
    if (cmd === 'next') {
      nextChannel();
    } else if (cmd === 'prev') {
      prevChannel();
    } else if (cmd === 'skip' || cmd === 'nextPhoto') {
      advancePhoto(true);
    } else if (cmd === 'prevPhoto') {
      previousPhoto();
    } else if (cmd === 'togglePause') {
      togglePause();
    } else if (cmd === 'toggleClock') {
      toggleClock();
    } else if (cmd === 'toggleCaptions') {
      toggleCaptions();
    } else if (cmd === 'togglePureArt') {
      togglePureArt();
    } else if (cmd === 'toggleSeconds') {
      toggleSeconds();
    } else if (cmd === 'reload') {
      reloadFrame();
    } else if (cmd === 'toggleLegend') {
      toggleLegend();
    }
  };

  // =========================================================
  // Control Bar Rendering
  // =========================================================

  function rebuildControlChannels() {
    while (elControlChannels.firstChild) {
      elControlChannels.removeChild(elControlChannels.firstChild);
    }
    var i;
    for (i = 0; i < channels.length; i++) {
      (function (idx, ch) {
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'ctrl-btn';
        btn.textContent = ch.name || ch.id;
        btn.setAttribute('data-ch-index', String(idx));
        btn.addEventListener('click', function (e) {
          e.stopPropagation();
          renderChannel(idx, true);
          resetControlBarTimer();
        }, false);
        elControlChannels.appendChild(btn);
      })(i, channels[i]);
    }
  }

  function updateControlBarUI() {
    var btns = elControlChannels.querySelectorAll('.ctrl-btn');
    var i;
    for (i = 0; i < btns.length; i++) {
      if (parseInt(btns[i].getAttribute('data-ch-index'), 10) === activeChannelIndex) {
        addClass(btns[i], 'is-active');
      } else {
        removeClass(btns[i], 'is-active');
      }
    }

    var onPhoto = isPhotoChannelActive();
    elBtnPrev.style.display = onPhoto ? 'inline-block' : 'none';
    elBtnPause.style.display = onPhoto ? 'inline-block' : 'none';
    elBtnNext.style.display = onPhoto ? 'inline-block' : 'none';
    elBtnClock.style.display = onPhoto ? 'inline-block' : 'none';
    elBtnCaptions.style.display = onPhoto ? 'inline-block' : 'none';
    elBtnPure.style.display = onPhoto ? 'inline-block' : 'none';
    elBtnInterval.style.display = onPhoto ? 'inline-block' : 'none';

    elBtnPause.textContent = isPaused ? 'Resume' : 'Pause';
    if (isPaused) addClass(elBtnPause, 'is-active'); else removeClass(elBtnPause, 'is-active');
    if (prefs.showClock) addClass(elBtnClock, 'is-active'); else removeClass(elBtnClock, 'is-active');
    if (prefs.showCaptions) addClass(elBtnCaptions, 'is-active'); else removeClass(elBtnCaptions, 'is-active');
    if (!prefs.showClock && !prefs.showCaptions) addClass(elBtnPure, 'is-active'); else removeClass(elBtnPure, 'is-active');
    if (prefs.showSeconds) addClass(elBtnSeconds, 'is-active'); else removeClass(elBtnSeconds, 'is-active');
    elBtnInterval.textContent = formatIntervalLabel(getActiveIntervalSec());
  }

  // =========================================================
  // Data Loading & Reload
  // =========================================================

  function filterChannelsForDevice(list) {
    var out = [];
    var i, item;
    for (i = 0; i < list.length; i++) {
      item = list[i];
      if (!item || !item.type) continue;
      // Map channels run natively in Mac wrapper WKWebView, never inside the shared web view
      if (item.type === 'map') continue;
      out.push(item);
    }
    return out;
  }

  function resolveInitialChannelIndex(useHash) {
    if (useHash) {
      var hashIdx = getHashChannelIndex();
      if (hashIdx !== null && hashIdx >= 0 && hashIdx < channels.length) {
        return hashIdx;
      }
      // If Mac wrapper passed an index from allChannels, try matching its id
      if (hashIdx !== null && hashIdx >= 0 && hashIdx < allChannels.length) {
        var targetId = allChannels[hashIdx].id;
        var k;
        for (k = 0; k < channels.length; k++) {
          if (channels[k].id === targetId) return k;
        }
      }
    }

    if (prefs.activeChannelId) {
      var i;
      for (i = 0; i < channels.length; i++) {
        if (channels[i].id === prefs.activeChannelId) return i;
      }
    }

    if (prefs.activeChannelIndex >= 0 && prefs.activeChannelIndex < channels.length) {
      return prefs.activeChannelIndex;
    }
    return 0;
  }

  function syncChannelStatesWithNewFiles() {
    var i, ch, st, validSet, keptHistory, k;
    for (i = 0; i < channels.length; i++) {
      ch = channels[i];
      if (ch.type !== 'photos') continue;
      st = getChannelState(ch);
      validSet = {};
      for (k = 0; k < (ch.files || []).length; k++) {
        validSet[ch.files[k]] = true;
      }
      st.bag = st.bag.filter(function (f) { return Boolean(validSet[f]); });
      keptHistory = st.history.filter(function (f) { return Boolean(validSet[f]); });
      st.history = keptHistory;
      if (st.historyIndex >= st.history.length) {
        st.historyIndex = st.history.length - 1;
      }
    }
  }

  function loadFrameData(isManualReload, useHash) {
    httpGetJson('/api/health', 6000, function (healthErr, healthData) {
      if (healthErr || !healthData || healthData.status !== 'ok') {
        if (!isBooted) {
          elBootTitle.textContent = 'Waiting for Digital Frame server…';
          elBootSub.textContent = 'Make sure start_frame.sh is running on your Mac. Retrying every 30 seconds.';
        } else if (isManualReload) {
          showPill('Server Offline');
        }
        setOfflineState(true);
        return;
      }

      if (typeof healthData.slideshow_interval_sec === 'number' && healthData.slideshow_interval_sec > 0) {
        prefs.serverIntervalSec = healthData.slideshow_interval_sec;
      }

      httpGetJson('/api/channels', 8000, function (chErr, list) {
        if (chErr || !Array.isArray(list)) {
          if (isManualReload) {
            showPill('Reload Failed');
          }
          setOfflineState(true);
          return;
        }

        setOfflineState(false);
        allChannels = list;
        channels = filterChannelsForDevice(list);

        if (!channels.length) {
          elBootTitle.textContent = 'No channels available';
          elBootSub.textContent = 'Add photo folders to your WallpaperChannels directory.';
          removeClass(elBootScreen, 'is-hidden');
          return;
        }

        syncChannelStatesWithNewFiles();
        rebuildControlChannels();

        var startIdx = resolveInitialChannelIndex(useHash);
        isBooted = true;
        addClass(elBootScreen, 'is-hidden');

        // On reload, force-update caption even if same photo stays shown
        renderChannel(startIdx, false);
        if (isManualReload) {
          var ch = getCurrentChannel();
          if (ch && ch.type === 'photos' && currentPhotoFile) {
            applyCaptionForPhoto(ch, currentPhotoFile, false);
          }
          showPill('Reloaded');
        }

        fetchWeather();
      });
    });
  }

  function reloadFrame() {
    loadFrameData(true, false);
  }

  // =========================================================
  // Keyboard & Numpad Handling (Direct browser/Safari testing)
  // =========================================================

  function onKeyDown(e) {
    // Let Cmd, Ctrl, and Alt shortcuts pass straight through to macOS / Safari
    if (e.metaKey || e.ctrlKey || e.altKey) {
      return;
    }

    var code = e.code || '';
    var key = e.key || '';
    var isNumpad = code.indexOf('Numpad') === 0 || (typeof e.location === 'number' && e.location === 3);

    // Close Shortcut Legend with Escape or ?
    if (key === '?') {
      e.preventDefault();
      toggleLegend();
      return;
    }
    if (key === 'Escape' || code === 'Escape') {
      if (isLegendOpen) {
        e.preventDefault();
        toggleLegend(false);
      }
      return;
    }

    // Channel 1-9 (top row or numpad)
    if (code.indexOf('Digit') === 0 && code.length === 6) {
      var d = parseInt(code.charAt(5), 10);
      if (d >= 1 && d <= 9) {
        e.preventDefault();
        switchChannelByIndex(d - 1);
        return;
      }
    }
    if (code.indexOf('Numpad') === 0 && code.length === 7) {
      var nd = parseInt(code.charAt(6), 10);
      if (nd >= 1 && nd <= 9) {
        e.preventDefault();
        switchChannelByIndex(nd - 1);
        return;
      }
    }
    if (key >= '1' && key <= '9' && !isNumpad) {
      e.preventDefault();
      switchChannelByIndex(parseInt(key, 10) - 1);
      return;
    }

    // Numpad 0 / H -> Toggle Clock
    if (code === 'Numpad0' || (isNumpad && key === '0') || key === 'h' || key === 'H') {
      e.preventDefault();
      toggleClock();
      return;
    }

    // Numpad Decimal ('.' or Swiss ',') / I -> Toggle Captions
    if (code === 'NumpadDecimal' || (isNumpad && (key === '.' || key === ',')) || key === 'i' || key === 'I') {
      e.preventDefault();
      toggleCaptions();
      return;
    }

    // Numpad + / ArrowRight -> Next Channel
    if (code === 'NumpadAdd' || code === 'ArrowRight' || key === 'ArrowRight' || (isNumpad && key === '+')) {
      e.preventDefault();
      nextChannel();
      return;
    }

    // Numpad - / ArrowLeft -> Prev Channel
    if (code === 'NumpadSubtract' || code === 'ArrowLeft' || key === 'ArrowLeft' || (isNumpad && key === '-')) {
      e.preventDefault();
      prevChannel();
      return;
    }

    // Numpad Enter / Space / ArrowDown -> Next Photo
    if (code === 'NumpadEnter' || code === 'Space' || code === 'ArrowDown' || key === ' ' || key === 'ArrowDown') {
      e.preventDefault();
      advancePhoto(true);
      return;
    }

    // Numpad / or ArrowUp -> Previous Photo
    if (code === 'NumpadDivide' || (isNumpad && key === '/') || code === 'ArrowUp' || key === 'ArrowUp') {
      e.preventDefault();
      previousPhoto();
      return;
    }

    // Numpad * or P -> Pause / Resume
    if (code === 'NumpadMultiply' || (isNumpad && key === '*') || key === 'p' || key === 'P') {
      e.preventDefault();
      togglePause();
      return;
    }

    // Clear / Z -> Pure Art / Restore
    if (code === 'NumLock' || key === 'Clear' || key === 'z' || key === 'Z') {
      e.preventDefault();
      togglePureArt();
      return;
    }

    // Numpad = / S -> Toggle Seconds
    if (code === 'NumpadEqual' || (isNumpad && key === '=') || key === 's' || key === 'S') {
      e.preventDefault();
      toggleSeconds();
      return;
    }

    // Backspace / R -> Reload Frame
    if (code === 'Backspace' || key === 'Backspace' || key === 'r' || key === 'R') {
      e.preventDefault();
      reloadFrame();
    }
  }

  // =========================================================
  // Touch Gestures (iPad mini 2) & Mouse Auto-Hide (Mac)
  // =========================================================

  function onTouchStart(e) {
    if (!e.touches || e.touches.length !== 1) return;
    var t = e.touches[0];
    touchStartX = t.clientX;
    touchStartY = t.clientY;
    touchStartTime = Date.now();
    touchMoved = false;
  }

  function onTouchMove(e) {
    // Prevent iOS 12 viewport rubber-band bounce while swiping
    e.preventDefault();
    if (!e.touches || e.touches.length !== 1) return;
    var t = e.touches[0];
    if (Math.abs(t.clientX - touchStartX) > 12 || Math.abs(t.clientY - touchStartY) > 12) {
      touchMoved = true;
    }
  }

  function onTouchEnd(e) {
    if (!e.changedTouches || !e.changedTouches.length) return;
    var t = e.changedTouches[0];
    var dx = t.clientX - touchStartX;
    var dy = t.clientY - touchStartY;
    var dt = Date.now() - touchStartTime;

    // Ignore taps inside the open control bar or legend overlay
    var target = e.target;
    if (elControlBar.contains(target) || elLegendOverlay.contains(target)) {
      if (isControlBarOpen) {
        resetControlBarTimer();
      }
      return;
    }

    // Horizontal swipe -> channel switch
    if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5 && dt < 700) {
      if (dx < 0) {
        nextChannel();
      } else {
        prevChannel();
      }
      return;
    }

    // Single quick tap handling
    if (!touchMoved && dt < 350) {
      // Corner tap zones (photo channels only)
      if (target === elTapLeft) {
        e.preventDefault();
        toggleClock();
        return;
      }
      if (target === elTapRight) {
        e.preventDefault();
        toggleCaptions();
        return;
      }

      // Double-tap center toggles control bar
      var now = Date.now();
      if (now - lastCenterTapTime < 350) {
        lastCenterTapTime = 0;
        e.preventDefault();
        toggleControlBar();
      } else {
        lastCenterTapTime = now;
      }
    }
  }

  function wakeCursor() {
    if (isIOS) return;
    removeClass(elApp, 'hide-cursor');
    if (cursorTimer) {
      clearTimeout(cursorTimer);
    }
    cursorTimer = setTimeout(function () {
      addClass(elApp, 'hide-cursor');
      cursorTimer = null;
    }, CURSOR_HIDE_MS);
  }

  // =========================================================
  // Wire Event Listeners & Init
  // =========================================================

  function bindEvents() {
    document.addEventListener('keydown', onKeyDown, false);
    document.addEventListener('mousemove', wakeCursor, false);
    document.addEventListener('mousedown', wakeCursor, false);

    // Touch listeners (passive: false so touchmove preventDefault stops bounce)
    elApp.addEventListener('touchstart', onTouchStart, false);
    elApp.addEventListener('touchmove', onTouchMove, { passive: false });
    elApp.addEventListener('touchend', onTouchEnd, false);

    // Desktop click fallback on invisible corner zones
    elTapLeft.addEventListener('click', function () {
      if (!isIOS) toggleClock();
    }, false);
    elTapRight.addEventListener('click', function () {
      if (!isIOS) toggleCaptions();
    }, false);

    // Legend close on backdrop tap/click
    elLegendOverlay.addEventListener('click', function () {
      toggleLegend(false);
    }, false);

    // Control bar buttons
    elBtnPrev.addEventListener('click', function (e) { e.stopPropagation(); previousPhoto(); resetControlBarTimer(); }, false);
    elBtnPause.addEventListener('click', function (e) { e.stopPropagation(); togglePause(); resetControlBarTimer(); }, false);
    elBtnNext.addEventListener('click', function (e) { e.stopPropagation(); advancePhoto(true); resetControlBarTimer(); }, false);
    elBtnClock.addEventListener('click', function (e) { e.stopPropagation(); toggleClock(); resetControlBarTimer(); }, false);
    elBtnCaptions.addEventListener('click', function (e) { e.stopPropagation(); toggleCaptions(); resetControlBarTimer(); }, false);
    elBtnPure.addEventListener('click', function (e) { e.stopPropagation(); togglePureArt(); resetControlBarTimer(); }, false);
    elBtnSeconds.addEventListener('click', function (e) { e.stopPropagation(); toggleSeconds(); resetControlBarTimer(); }, false);
    elBtnInterval.addEventListener('click', function (e) { e.stopPropagation(); cycleInterval(); resetControlBarTimer(); }, false);
    elBtnReload.addEventListener('click', function (e) { e.stopPropagation(); reloadFrame(); resetControlBarTimer(); }, false);

    // Support returning from Mac map channel to a specific #ch=<index>
    window.addEventListener('hashchange', function () {
      var hashIdx = getHashChannelIndex();
      if (hashIdx !== null && channels.length) {
        var resolved = resolveChannelIndex(hashIdx);
        if (resolved !== -1) {
          renderChannel(resolved, false);
        }
      }
    }, false);
  }

  function init() {
    bindEvents();
    syncFlipSecondsMode();
    syncOverlayVisibility();
    updateClocks();
    wakeCursor();

    clockTimer = setInterval(updateClocks, 1000);
    weatherTimer = setInterval(fetchWeather, WEATHER_INTERVAL_MS);
    shiftTimer = setInterval(applyPixelShift, PIXEL_SHIFT_MS);

    loadFrameData(false, true);
  }

  init();
})();
