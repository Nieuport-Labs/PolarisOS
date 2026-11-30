'use strict';
const test = require('node:test');
const assert = require('node:assert');
const nav = require('../../extension/spatial.js');
const codecs = require('../../extension/codecs.js');

const box = (left, top, width = 100, height = 50) =>
  ({ left, top, right: left + width, bottom: top + height });

// 3 columns x 3 rows, index = row * 3 + column
const grid = [];
for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) grid.push(box(c * 120, r * 70));

test('moves to the direct neighbour in a grid', () => {
  assert.strictEqual(nav.findNext(grid[4], grid, 'left'), 3);
  assert.strictEqual(nav.findNext(grid[4], grid, 'right'), 5);
  assert.strictEqual(nav.findNext(grid[4], grid, 'up'), 1);
  assert.strictEqual(nav.findNext(grid[4], grid, 'down'), 7);
});

test('returns -1 at the edge instead of wrapping or jumping rows', () => {
  assert.strictEqual(nav.findNext(grid[0], grid, 'left'), -1);
  assert.strictEqual(nav.findNext(grid[0], grid, 'up'), -1);
  assert.strictEqual(nav.findNext(grid[5], grid, 'right'), -1);
});

test('prefers an aligned element over a nearer diagonal one', () => {
  const from = box(0, 0);
  const list = [box(110, 80), box(300, 0)];
  assert.strictEqual(nav.findNext(from, list, 'right'), 1);
});

test('goes down to a shorter row without overlap', () => {
  const from = box(600, 0);
  assert.strictEqual(nav.findNext(from, [box(0, 100), box(120, 100)], 'down'), 1);
});

test('handles touching and slightly overlapping boxes', () => {
  const from = box(0, 0);
  assert.strictEqual(nav.findNext(from, [box(98, 0)], 'right'), 0);
  assert.strictEqual(nav.findNext(from, [box(0, 0)], 'right'), -1);
});

test('ranking lists every candidate in the direction, best first', () => {
  assert.deepStrictEqual(nav.rank(grid[3], grid, 'right').slice(0, 2), [4, 5]);
});

test('initial focus is the first visible element in reading order', () => {
  const view = { width: 800, height: 600 };
  const list = [box(0, -200), box(300, 20), box(20, 22), box(0, 300)];
  assert.strictEqual(nav.initial(list, view), 2);
  assert.strictEqual(nav.initial([box(0, 900)], view), -1);
});

const state = (over = {}) => ({
  spatialNav: true, backKey: true, cursor: false, editable: null, fullscreen: false,
  pointerLock: false, playerActive: false, modal: false, ...over,
});

test('arrows move focus on ordinary pages', () => {
  assert.strictEqual(nav.decide(state(), 'ArrowLeft'), 'move');
});

test('a playing full screen video keeps the arrows', () => {
  assert.strictEqual(nav.decide(state({ playerActive: true }), 'ArrowLeft'), 'pass');
  assert.strictEqual(nav.decide(state({ playerActive: true }), 'Enter'), 'play-pause');
});

test('nothing is touched without spatial navigation or with pointer lock', () => {
  for (const s of [state({ spatialNav: false }), state({ pointerLock: true })]) {
    for (const key of ['ArrowUp', 'Enter', 'Escape', 'F2']) {
      assert.strictEqual(nav.decide(s, key), 'pass', key);
    }
  }
});

test('text fields keep caret movement until the caret is at the edge', () => {
  const field = (start, end = start) => ({ type: 'text', start, end, length: 5 });
  assert.strictEqual(nav.decide(state({ editable: field(2) }), 'ArrowLeft'), 'pass');
  assert.strictEqual(nav.decide(state({ editable: field(0) }), 'ArrowLeft'), 'move');
  assert.strictEqual(nav.decide(state({ editable: field(5) }), 'ArrowRight'), 'move');
  assert.strictEqual(nav.decide(state({ editable: field(2) }), 'ArrowDown'), 'move');
  assert.strictEqual(nav.decide(state({ editable: field(0, 5) }), 'ArrowLeft'), 'pass');
  assert.strictEqual(nav.decide(state({ editable: field(2) }), 'Enter'), 'pass');
});

test('multi line fields, selects and sliders', () => {
  const area = { type: 'multiline', start: 2, end: 2, length: 5 };
  assert.strictEqual(nav.decide(state({ editable: area }), 'ArrowDown'), 'pass');
  assert.strictEqual(nav.decide(state({ editable: { ...area, start: 5, end: 5 } }), 'ArrowDown'), 'move');
  for (const type of ['select', 'range']) {
    assert.strictEqual(nav.decide(state({ editable: { type } }), 'ArrowRight'), 'pass');
    assert.strictEqual(nav.decide(state({ editable: { type } }), 'ArrowUp'), 'move');
  }
  // e-mail fields expose no caret position: never trap, never steal left/right
  const mail = { type: 'text', start: null, end: null, length: 3 };
  assert.strictEqual(nav.decide(state({ editable: mail }), 'ArrowLeft'), 'pass');
  assert.strictEqual(nav.decide(state({ editable: mail }), 'ArrowUp'), 'move');
});

test('escape: leave field, leave cursor, respect site UI, otherwise go back', () => {
  const field = { type: 'text', start: 0, end: 0, length: 0 };
  assert.strictEqual(nav.decide(state({ editable: field }), 'Escape'), 'blur');
  assert.strictEqual(nav.decide(state({ cursor: true }), 'Escape'), 'cursor-off');
  assert.strictEqual(nav.decide(state({ fullscreen: true }), 'Escape'), 'pass');
  assert.strictEqual(nav.decide(state({ modal: true }), 'Escape'), 'pass');
  assert.strictEqual(nav.decide(state({ backKey: false }), 'Escape'), 'pass');
  assert.strictEqual(nav.decide(state(), 'Escape'), 'back');
});

test('virtual cursor captures arrows and enter', () => {
  const s = state({ cursor: true, playerActive: true });
  assert.strictEqual(nav.decide(s, 'ArrowUp'), 'cursor-move');
  assert.strictEqual(nav.decide(s, 'Enter'), 'select');
  assert.strictEqual(nav.decide(state(), 'F2'), 'cursor-toggle');
  assert.strictEqual(nav.decide(state(), 'a'), 'pass');
});

test('cursor accelerates, stays inside and scrolls at the edge', () => {
  const view = { width: 800, height: 600 };
  const slow = nav.cursorStep({ x: 400, y: 300 }, 'right', 0, view);
  const fast = nav.cursorStep({ x: 400, y: 300 }, 'right', 10, view);
  assert.ok(slow.x > 400 && fast.x - 400 > slow.x - 400);
  assert.deepStrictEqual(slow.scroll, { x: 0, y: 0 });
  const edge = nav.cursorStep({ x: 400, y: 599 }, 'down', 0, view);
  assert.strictEqual(edge.y, 599);
  assert.ok(edge.scroll.y > 0 && edge.scroll.x === 0);
  assert.ok(nav.cursorStep({ x: 1, y: 0 }, 'up', 100, view).scroll.y < 0);
});

test('codec filter blocks only the requested families', () => {
  const both = ['av1', 'vp9'];
  assert.ok(codecs.isBlocked('video/mp4; codecs="av01.0.05M.08"', both));
  assert.ok(codecs.isBlocked('video/webm; codecs="vp9"', both));
  assert.ok(codecs.isBlocked('video/webm;codecs=vp09.00.10.08', both));
  assert.ok(codecs.isBlocked('video/mp4; codecs="vp09.00.40.08, opus"', ['vp9']));
  assert.ok(!codecs.isBlocked('video/mp4; codecs="avc1.640028"', both));
  assert.ok(!codecs.isBlocked('audio/webm; codecs="opus"', both));
  assert.ok(!codecs.isBlocked('video/webm; codecs="vp8"', both));
  assert.ok(!codecs.isBlocked('video/webm', both));
  assert.ok(!codecs.isBlocked('video/mp4; codecs="av01.0.05M.08"', ['vp9']));
  assert.ok(!codecs.isBlocked(undefined, both));
});

test('install patches the media APIs of a window-like object', async () => {
  class MediaSource { static isTypeSupported() { return true; } }
  class HTMLMediaElement { canPlayType() { return 'probably'; } }
  const mediaCapabilities = {
    decodingInfo: async () => ({ supported: true, smooth: true, powerEfficient: true }),
  };
  const win = { MediaSource, HTMLMediaElement, navigator: { mediaCapabilities } };
  codecs.install(win, ['av1']);
  const av1 = 'video/mp4; codecs="av01.0.05M.08"';
  assert.strictEqual(win.MediaSource.isTypeSupported(av1), false);
  assert.strictEqual(win.MediaSource.isTypeSupported('video/webm; codecs="vp9"'), true);
  assert.strictEqual(new HTMLMediaElement().canPlayType(av1), '');
  const info = await mediaCapabilities.decodingInfo({ video: { contentType: av1 } });
  assert.strictEqual(info.supported, false);
  const ok = await mediaCapabilities.decodingInfo({ audio: { contentType: 'audio/mp4' } });
  assert.strictEqual(ok.supported, true);
});
