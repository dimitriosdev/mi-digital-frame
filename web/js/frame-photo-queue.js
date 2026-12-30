(function (global) {
  'use strict';

  function shuffle(items) {
    var shuffled = items.slice();
    var i;
    var j;
    var temp;
    for (i = shuffled.length - 1; i > 0; i--) {
      j = Math.floor(Math.random() * (i + 1));
      temp = shuffled[i];
      shuffled[i] = shuffled[j];
      shuffled[j] = temp;
    }
    return shuffled;
  }

  function getChannelState(channelStates, channel) {
    if (!channelStates[channel.id]) {
      channelStates[channel.id] = {
        bag: [],
        history: [],
        historyIndex: -1
      };
    }
    return channelStates[channel.id];
  }

  function drawNext(channelStates, channel) {
    var state = getChannelState(channelStates, channel);
    var files = channel.files || [];
    if (!files.length) return '';
    if (!state.bag.length) {
      state.bag = shuffle(files);
      if (
        state.bag.length > 1 &&
        state.historyIndex >= 0 &&
        state.bag[state.bag.length - 1] === state.history[state.historyIndex]
      ) {
        var temp = state.bag[0];
        state.bag[0] = state.bag[state.bag.length - 1];
        state.bag[state.bag.length - 1] = temp;
      }
    }
    return state.bag.pop();
  }

  global.FramePhotoQueue = {
    getChannelState: getChannelState,
    drawNext: drawNext
  };
})(window);
