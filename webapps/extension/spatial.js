// Pure navigation logic of the PolarisOS extension (no DOM access; tested with node).
'use strict';

(function (root) {
  const DIRECTIONS = { ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'up', ArrowDown: 'down' };

  const centre = (r) => ({ x: (r.left + r.right) / 2, y: (r.top + r.bottom) / 2 });

  // Cost of moving from rectangle `a` to `b`, or null if `b` is not that way.
  function cost(a, b, dir) {
    const ca = centre(a);
    const cb = centre(b);
    const horizontal = dir === 'left' || dir === 'right';
    const sign = dir === 'right' || dir === 'down' ? 1 : -1;
    const along = sign * (horizontal ? cb.x - ca.x : cb.y - ca.y);
    const farEdge = {
      left: a.left - b.left, right: b.right - a.right,
      up: a.top - b.top, down: b.bottom - a.bottom,
    }[dir];
    if (along <= 1 || farEdge <= 0) return null;
    const gap = Math.max(0, {
      left: a.left - b.right, right: b.left - a.right,
      up: a.top - b.bottom, down: b.top - a.bottom,
    }[dir]);
    const aside = Math.max(0, horizontal
      ? Math.max(b.top - a.bottom, a.top - b.bottom)
      : Math.max(b.left - a.right, a.left - b.right));
    // Left/right must not jump to a clearly different row.
    if (horizontal && aside > along / 2) return null;
    const offset = Math.abs(horizontal ? cb.y - ca.y : cb.x - ca.x);
    // In a row, anything on the same line beats a neighbour from another one.
    const otherLine = horizontal && aside > 0 ? 10000 : 0;
    return otherLine + gap + aside * 4 + offset * 0.3;
  }

  // Indices of the candidates lying in direction `dir`, best first.
  function rank(from, rects, dir) {
    return rects
      .map((r, i) => [cost(from, r, dir), i])
      .filter(([c]) => c !== null)
      .sort((x, y) => x[0] - y[0] || x[1] - y[1])
      .map(([, i]) => i);
  }

  function findNext(from, rects, dir) {
    const order = rank(from, rects, dir);
    return order.length ? order[0] : -1;
  }

  // First element in reading order that is inside the viewport.
  function initial(rects, view) {
    let best = -1;
    let bestScore = Infinity;
    rects.forEach((r, i) => {
      if (r.top < 0 || r.left < 0 || r.top >= view.height || r.left >= view.width) return;
      const score = Math.round(r.top / 20) * view.width + r.left;
      if (score < bestScore) { best = i; bestScore = score; }
    });
    return best;
  }

  function caretAtEdge(field, dir) {
    if (field.start === null || field.start === undefined) return false;
    if (field.start !== field.end) return false;
    return dir === 'left' || dir === 'up' ? field.start === 0 : field.end >= field.length;
  }

  // What to do with a key. `state` describes the page at the moment of the press.
  function decide(state, key) {
    if (!state.spatialNav || state.pointerLock) return 'pass';
    const dir = DIRECTIONS[key];
    if (key === 'F2') return 'cursor-toggle';
    if (key === 'Escape') {
      if (state.editable) return 'blur';
      if (state.cursor) return 'cursor-off';
      if (state.fullscreen || state.modal || !state.backKey) return 'pass';
      return 'back';
    }
    if (state.cursor) {
      if (dir) return 'cursor-move';
      return key === 'Enter' ? 'select' : 'pass';
    }
    if (key === 'Enter') {
      if (state.editable) return 'pass';
      return state.playerActive ? 'play-pause' : 'select';
    }
    if (!dir || state.playerActive) return 'pass';
    const field = state.editable;
    if (!field) return 'move';
    const horizontal = dir === 'left' || dir === 'right';
    if (field.type === 'select' || field.type === 'range') return horizontal ? 'pass' : 'move';
    if (field.type === 'multiline') return caretAtEdge(field, dir) ? 'move' : 'pass';
    if (!horizontal) return 'move';
    return caretAtEdge(field, dir) ? 'move' : 'pass';
  }

  // New virtual cursor position; at the border the page scrolls instead.
  function cursorStep(pos, dir, repeats, view) {
    const step = Math.round(Math.min(14 + repeats * 6, 80) * Math.max(1, view.width / 1280));
    const dx = dir === 'left' ? -step : dir === 'right' ? step : 0;
    const dy = dir === 'up' ? -step : dir === 'down' ? step : 0;
    const clamp = (v, max) => Math.min(Math.max(v, 0), max - 1);
    const x = clamp(pos.x + dx, view.width);
    const y = clamp(pos.y + dy, view.height);
    const stuck = x === pos.x && y === pos.y;
    return { x, y, scroll: { x: stuck ? dx * 4 : 0, y: stuck ? dy * 4 : 0 } };
  }

  const api = { DIRECTIONS, rank, findNext, initial, decide, cursorStep };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.PolarisNav = api;
})(globalThis);
