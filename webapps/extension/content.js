// DOM side of the PolarisOS extension: spatial navigation, focus ring, virtual
// cursor and back behaviour. Runs in the isolated world.
'use strict';

(function () {
  const config = globalThis.__polarisConfig || {};
  const nav = globalThis.PolarisNav;
  if (!config.spatialNav || !nav) return; // the site has its own TV interface

  const HOLD_MS = 700;
  const SELECTOR = [
    'a[href]', 'button', 'input:not([type=hidden])', 'select', 'textarea', 'summary', 'iframe',
    'video[controls]', 'audio[controls]', '[tabindex]:not([tabindex="-1"])', '[onclick]',
    '[contenteditable=""]', '[contenteditable="true"]', '[role=button]', '[role=link]',
    '[role=menuitem]', '[role=tab]', '[role=option]', '[role=checkbox]', '[role=radio]',
    '[role=switch]',
  ].join(',');
  const TEXT_TYPES = ['text', 'search', 'email', 'url', 'tel', 'password', 'number', 'date',
    'time', 'datetime-local', 'month', 'week'];

  const cursor = { on: false, x: 0, y: 0, node: null, repeats: 0 };
  let ring = null;
  let ringUntil = 0;
  let ringTarget = null;
  let held = null; // pending Enter: {target, timer, action}

  const view = () => ({ width: window.innerWidth, height: window.innerHeight });

  function activeElement() {
    let el = document.activeElement;
    while (el && el.shadowRoot && el.shadowRoot.activeElement) el = el.shadowRoot.activeElement;
    return el && el !== document.body && el !== document.documentElement ? el : null;
  }

  function editableInfo(el) {
    if (!el) return null;
    if (el.isContentEditable) {
      const sel = window.getSelection();
      const length = el.textContent.length;
      let start = null;
      if (sel && sel.rangeCount && el.contains(sel.anchorNode)) {
        const range = document.createRange();
        range.selectNodeContents(el);
        range.setEnd(sel.anchorNode, sel.anchorOffset);
        start = range.toString().length;
      } else if (!length) start = 0;
      return { type: 'multiline', start, end: sel && !sel.isCollapsed ? -1 : start, length };
    }
    const tag = el.localName;
    if (tag === 'select') return { type: 'select' };
    if (tag === 'input' && el.type === 'range') return { type: 'range' };
    if (tag === 'textarea' || (tag === 'input' && TEXT_TYPES.includes(el.type))) {
      return {
        type: tag === 'textarea' ? 'multiline' : 'text',
        start: el.selectionStart, end: el.selectionEnd, length: el.value.length,
      };
    }
    return null;
  }

  // A video filling most of the screen is a player: it keeps the arrow keys,
  // unless the user is already moving through other controls.
  function playingVideo() {
    const { width, height } = view();
    const focus = activeElement();
    for (const video of document.querySelectorAll('video')) {
      if (video.paused || video.ended) continue;
      const r = video.getBoundingClientRect();
      const w = Math.min(r.right, width) - Math.max(r.left, 0);
      const h = Math.min(r.bottom, height) - Math.max(r.top, 0);
      if (w <= 0 || h <= 0 || (w * h) / (width * height) < 0.75) continue;
      if (!focus || focus === video || focus.contains(video)) return video;
    }
    return null;
  }

  function modalOpen() {
    return [...document.querySelectorAll('dialog[open], [aria-modal="true"]')].some(visible)
      || Boolean(activeElement()?.closest('[aria-expanded="true"]'));
  }

  function visible(el) {
    const r = el.getBoundingClientRect();
    return r.width >= 4 && r.height >= 4
      && el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  }

  function collect(scope, out) {
    for (const el of scope.querySelectorAll('*')) {
      if (el.matches(SELECTOR)) out.push(el);
      if (el.shadowRoot) collect(el.shadowRoot, out);
    }
    return out;
  }

  // Focusable elements within one screen of the viewport.
  function candidates() {
    const { width, height } = view();
    const list = [];
    for (const el of collect(document, [])) {
      const r = el.getBoundingClientRect();
      if (r.bottom < -height || r.top > 2 * height || r.right < -width || r.left > 2 * width) continue;
      if (el.disabled || el.closest('[inert]') || !visible(el)) continue;
      list.push({ el, rect: r });
    }
    return list;
  }

  // Is the element hidden behind something else (a dialog, a sticky bar)?
  function covered({ el, rect }) {
    const x = (rect.left + rect.right) / 2;
    const y = (rect.top + rect.bottom) / 2;
    const { width, height } = view();
    if (x < 0 || y < 0 || x >= width || y >= height) return false;
    const hit = deepElementAt(x, y);
    if (!hit) return false;
    if (el.contains(hit) || hit.contains(el) || el.shadowRoot?.contains(hit)) return false;
    return !(el.labels && [...el.labels].some((l) => l.contains(hit)));
  }

  function deepElementAt(x, y) {
    let el = document.elementFromPoint(x, y);
    while (el && el.shadowRoot) {
      const inner = el.shadowRoot.elementFromPoint(x, y);
      if (!inner || inner === el) break;
      el = inner;
    }
    return el;
  }

  function focus(el) {
    if (!el.matches('a[href],button,input,select,textarea,iframe,summary,[tabindex],[contenteditable]')) {
      el.setAttribute('tabindex', '-1');
    }
    el.focus({ preventScroll: true });
    el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    const r = el.getBoundingClientRect();
    const margin = view().height * 0.12;
    if (r.top < margin || r.bottom > view().height - margin) {
      el.scrollIntoView({ block: 'center', inline: 'nearest' });
    }
    showRing(el);
  }

  function move(dir) {
    const list = candidates();
    let from = activeElement();
    if (from) {
      const r = from.getBoundingClientRect();
      const { width, height } = view();
      if (!r.width || r.bottom < 0 || r.top > height || r.right < 0 || r.left > width) from = null;
    }
    let order;
    if (from) {
      const others = list.filter(({ el }) => el !== from && !el.contains(from) && !from.contains(el));
      order = nav.rank(from.getBoundingClientRect(), others.map((c) => c.rect), dir).map((i) => others[i]);
    } else {
      const shown = list.filter((c) => !covered(c));
      const first = nav.initial(shown.map((c) => c.rect), view());
      order = first >= 0 ? [shown[first]] : [];
    }
    const next = order.find((c) => !covered(c));
    if (next) focus(next.el);
    else scrollFrom(from, dir);
  }

  function scrollFrom(el, dir) {
    const horizontal = dir === 'left' || dir === 'right';
    const sign = dir === 'right' || dir === 'down' ? 1 : -1;
    const amount = sign * (horizontal ? view().width : view().height) * 0.6;
    const options = { left: horizontal ? amount : 0, top: horizontal ? 0 : amount };
    for (let node = el; node && node !== document.body; node = node.parentElement) {
      const style = getComputedStyle(node);
      const overflow = horizontal ? style.overflowX : style.overflowY;
      const room = horizontal ? node.scrollWidth - node.clientWidth : node.scrollHeight - node.clientHeight;
      if (room > 1 && /auto|scroll/.test(overflow)) return node.scrollBy(options);
    }
    return window.scrollBy(options);
  }

  // --- overlays --------------------------------------------------------------

  function overlay(css) {
    const node = document.createElement('div');
    node.setAttribute('aria-hidden', 'true');
    node.style.cssText = `position:fixed;pointer-events:none;z-index:2147483647;display:none;${css}`;
    return node;
  }

  // Only the full screen element's subtree is painted in full screen.
  function attach(node) {
    const host = document.fullscreenElement && document.fullscreenElement.localName !== 'video'
      ? document.fullscreenElement : document.documentElement;
    if (node.parentNode !== host) host.appendChild(node);
  }

  function showRing(el) {
    if (!ring) {
      ring = overlay('box-sizing:border-box;border:4px solid #4f8cff;border-radius:8px;'
        + 'box-shadow:0 0 0 2px #fff,0 0 18px 4px rgba(79,140,255,.75);margin:0;padding:0;');
      ring.id = 'polaris-focus-ring';
    }
    ringTarget = el;
    const running = ringUntil > performance.now();
    ringUntil = performance.now() + 700; // follow smooth scrolling and animations
    attach(ring);
    placeRing();
    if (!running) requestAnimationFrame(followRing);
  }

  function placeRing() {
    if (!ring) return;
    const el = ringTarget;
    if (!el || !el.isConnected || cursor.on || activeElement() !== el) {
      ring.style.display = 'none';
      return;
    }
    const r = el.getBoundingClientRect();
    Object.assign(ring.style, {
      display: 'block', left: `${r.left - 6}px`, top: `${r.top - 6}px`,
      width: `${r.width + 12}px`, height: `${r.height + 12}px`,
    });
  }

  function followRing() {
    placeRing();
    if (performance.now() < ringUntil) requestAnimationFrame(followRing);
  }

  function setCursor(on) {
    cursor.on = on;
    if (!cursor.node) {
      cursor.node = overlay('width:28px;height:28px;margin:-14px 0 0 -14px;border-radius:50%;'
        + 'box-sizing:border-box;border:4px solid #fff;background:rgba(79,140,255,.85);'
        + 'box-shadow:0 0 10px 2px rgba(0,0,0,.65);');
      cursor.node.id = 'polaris-cursor';
      cursor.x = Math.round(view().width / 2);
      cursor.y = Math.round(view().height / 2);
    }
    attach(cursor.node);
    Object.assign(cursor.node.style, {
      display: on ? 'block' : 'none', left: `${cursor.x}px`, top: `${cursor.y}px`,
    });
    placeRing();
  }

  function mouse(target, type, extra = {}) {
    const Type = type.startsWith('pointer') ? PointerEvent : MouseEvent;
    target.dispatchEvent(new Type(type, {
      bubbles: true, cancelable: true, composed: true, view: window,
      clientX: cursor.x, clientY: cursor.y, button: 0, pointerType: 'mouse', isPrimary: true, ...extra,
    }));
  }

  function moveCursor(dir, repeat) {
    cursor.repeats = repeat ? cursor.repeats + 1 : 0;
    const next = nav.cursorStep(cursor, dir, cursor.repeats, view());
    cursor.x = next.x;
    cursor.y = next.y;
    setCursor(true);
    const target = deepElementAt(cursor.x, cursor.y);
    if (next.scroll.x || next.scroll.y) {
      scrollFrom(target, dir);
    } else if (target) {
      for (const type of ['pointerover', 'mouseover', 'pointermove', 'mousemove']) mouse(target, type);
    }
  }

  function clickAtCursor() {
    const target = deepElementAt(cursor.x, cursor.y);
    if (!target) return;
    mouse(target, 'pointerdown', { buttons: 1 });
    mouse(target, 'mousedown', { buttons: 1 });
    const focusable = target.closest(SELECTOR);
    if (focusable) focusable.focus({ preventScroll: true });
    mouse(target, 'pointerup');
    mouse(target, 'mouseup');
    if (typeof target.click === 'function') target.click();
    else mouse(target, 'click');
  }

  // --- keys ------------------------------------------------------------------

  function pageState() {
    const el = activeElement();
    return {
      spatialNav: true,
      backKey: config.backKey !== false && window === window.top,
      cursor: cursor.on,
      editable: editableInfo(el),
      fullscreen: Boolean(document.fullscreenElement),
      pointerLock: Boolean(document.pointerLockElement),
      playerActive: Boolean(playingVideo()),
      modal: false,
    };
  }

  function consume(event) {
    event.preventDefault();
    event.stopImmediatePropagation();
  }

  function goBack() {
    const can = window.navigation ? window.navigation.canGoBack : window.history.length > 1;
    if (can) window.history.back();
  }

  // Short press selects, holding Enter switches the virtual cursor.
  function pressEnter(action) {
    const target = activeElement();
    if (held) clearTimeout(held.timer);
    held = {
      target,
      action,
      timer: setTimeout(() => { held = null; setCursor(!cursor.on); }, HOLD_MS),
    };
  }

  function releaseEnter() {
    const { target, action, timer } = held;
    clearTimeout(timer);
    held = null;
    if (action === 'select') {
      if (cursor.on) clickAtCursor();
      else if (target && target.isConnected) {
        if (target.localName === 'select') target.showPicker?.();
        else if (target.localName === 'iframe') target.focus();
        else target.click();
      }
    } else if (action === 'play-pause') {
      const video = playingVideo() || [...document.querySelectorAll('video')].find((v) => v.paused);
      if (video) {
        if (video.paused) video.play().catch(() => {});
        else video.pause();
      }
    }
  }

  const plain = (e) => e.isTrusted && !e.ctrlKey && !e.altKey && !e.metaKey && !e.isComposing;

  // First in line: the cursor and the held Enter must not leak into the page.
  window.addEventListener('keydown', (event) => {
    if (!plain(event)) return;
    if (event.key === 'Enter' && held) return consume(event); // auto repeat
    const state = pageState();
    const action = nav.decide(state, event.key);
    if (action === 'cursor-move') {
      consume(event);
      moveCursor(nav.DIRECTIONS[event.key], event.repeat);
    } else if (action === 'cursor-off' || action === 'cursor-toggle') {
      consume(event);
      setCursor(action === 'cursor-toggle' && !cursor.on);
    } else if (cursor.on && action === 'select') {
      consume(event);
      if (!event.repeat) pressEnter(action);
    } else {
      // Everything else waits until the site's own handlers have had their say:
      // a listener added now runs after all of them.
      state.modal = event.key === 'Escape' && modalOpen();
      window.addEventListener('keydown', (late) => {
        if (late === event && !late.defaultPrevented) handle(late, state);
      }, { once: true });
    }
    return undefined;
  }, true);

  function handle(event, state) {
    const action = nav.decide(state, event.key);
    if (action === 'move') {
      event.preventDefault();
      move(nav.DIRECTIONS[event.key]);
    } else if (action === 'select' || action === 'play-pause') {
      event.preventDefault();
      if (!event.repeat) pressEnter(action);
    } else if (action === 'blur') {
      event.preventDefault();
      const el = activeElement();
      el.blur();
    } else if (action === 'back') {
      const url = window.location.href;
      // Single page applications may react without calling preventDefault().
      setTimeout(() => { if (window.location.href === url) goBack(); }, 120);
    }
  }

  window.addEventListener('keyup', (event) => {
    if (event.key === 'Enter' && held) {
      consume(event);
      releaseEnter();
    }
  }, true);

  window.addEventListener('scroll', () => { if (ringTarget) showRing(ringTarget); }, { capture: true, passive: true });
  window.addEventListener('resize', placeRing, { passive: true });
  window.addEventListener('focusout', () => setTimeout(placeRing, 0), true);
  window.addEventListener('focusin', () => {
    const el = activeElement();
    if (ring && ring.style.display !== 'none' && el) showRing(el);
  }, true);
  window.addEventListener('mousedown', (e) => { if (e.isTrusted && ring) ring.style.display = 'none'; }, true);
  window.addEventListener('blur', () => { if (held) { clearTimeout(held.timer); held = null; } });
  document.addEventListener('fullscreenchange', () => {
    if (cursor.on) setCursor(true);
    if (ringTarget && ring && ring.style.display !== 'none') showRing(ringTarget);
  });
})();
