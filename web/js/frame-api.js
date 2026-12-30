(function (global) {
  'use strict';

  function getJson(url, timeoutMs, callback) {
    var xhr = new XMLHttpRequest();
    var done = false;
    xhr.open('GET', url, true);
    xhr.timeout = timeoutMs || 8000;
    xhr.onreadystatechange = function () {
      if (xhr.readyState !== 4 || done) return;
      done = true;
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          callback(null, JSON.parse(xhr.responseText));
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

  global.FrameApi = {
    getJson: getJson
  };
})(window);
