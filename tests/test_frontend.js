const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const sourcePath = path.join(__dirname, '..', 'web', 'js', 'frame-photo-queue.js');
const context = {
  window: {},
  Math: {
    random: function () {
      return 0.99;
    },
    floor: Math.floor
  }
};

vm.runInNewContext(fs.readFileSync(sourcePath, 'utf8'), context);

const queue = context.window.FramePhotoQueue;
const channel = { id: 'paintings', files: ['a.jpg', 'b.jpg', 'c.jpg'] };
const states = {};
const state = queue.getChannelState(states, channel);

assert.strictEqual(queue.getChannelState(states, channel), state);
const firstPass = [
  queue.drawNext(states, channel),
  queue.drawNext(states, channel),
  queue.drawNext(states, channel)
];
assert.deepStrictEqual(firstPass.slice().sort(), channel.files.slice().sort());

state.history = ['c.jpg'];
state.historyIndex = 0;
const next = queue.drawNext(states, channel);
assert.notStrictEqual(next, 'c.jpg');

console.log('Frontend photo queue checks passed.');
