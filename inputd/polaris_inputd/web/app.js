"use strict";

const STRINGS = {
  cs: {
    title: "PolarisOS ovladač", connecting: "Připojuji…", connected: "Připojeno", offline: "Nepřipojeno",
    unpaired: "Nespárováno",
    pairTitle: "Spárovat telefon", pairHint: "Zadejte šestimístný PIN, který vidíte na televizi.",
    pair: "Spárovat", lanNote: "Spojení není šifrované. Používejte jen v domácí síti, které věříte.",
    badPin: "Nesprávný PIN. Zkontrolujte číslo na televizi.", shortPin: "PIN má šest číslic.",
    locked: "Příliš mnoho pokusů. Zkuste to znovu za {s} s.", noServer: "Televize neodpovídá.",
    back: "Zpět", home: "Domů", menu: "Nabídka", pointer: "Režim kurzoru",
    up: "Nahoru", down: "Dolů", left: "Doleva", right: "Doprava",
    volDown: "Ztlumit o stupeň", volUp: "Zesílit", mute: "Vypnout zvuk",
    prev: "Předchozí", play: "Přehrát nebo pozastavit", next: "Další",
    touchpad: "Dotyková plocha",
    touchHint: "Tažením pohybujete kurzorem. Klepnutí je klik, dva prsty posouvají, klepnutí dvěma prsty je pravé tlačítko.",
    leftClick: "Levé tlačítko", rightClick: "Pravé tlačítko",
    typeLabel: "Text se napíše do aktivního pole na televizi.", typePlaceholder: "Napište text…",
    andEnter: "Po odeslání stisknout Enter", send: "Odeslat", sending: "Píšu…", sent: "Napsáno",
    typeFailed: "Text se nepodařilo napsat.", backspace: "Smazat znak",
    tabPad: "Ovladač", tabTouch: "Touchpad", tabType: "Klávesnice",
  },
  en: {
    title: "PolarisOS remote", connecting: "Connecting…", connected: "Connected", offline: "Not connected",
    unpaired: "Not paired",
    pairTitle: "Pair your phone", pairHint: "Enter the six-digit PIN shown on the TV.",
    pair: "Pair", lanNote: "The connection is not encrypted. Use it only on a home network you trust.",
    badPin: "Wrong PIN. Check the number on the TV.", shortPin: "The PIN has six digits.",
    locked: "Too many attempts. Try again in {s} s.", noServer: "The TV is not responding.",
    back: "Back", home: "Home", menu: "Menu", pointer: "Cursor mode",
    up: "Up", down: "Down", left: "Left", right: "Right",
    volDown: "Volume down", volUp: "Volume up", mute: "Mute",
    prev: "Previous", play: "Play or pause", next: "Next",
    touchpad: "Touchpad",
    touchHint: "Drag to move the cursor. Tap to click, use two fingers to scroll, tap with two fingers to right-click.",
    leftClick: "Left button", rightClick: "Right button",
    typeLabel: "The text is typed into the focused field on the TV.", typePlaceholder: "Type here…",
    andEnter: "Press Enter after sending", send: "Send", sending: "Typing…", sent: "Typed",
    typeFailed: "The text could not be typed.", backspace: "Delete",
    tabPad: "Remote", tabTouch: "Touchpad", tabType: "Keyboard",
  },
};

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => Array.from(document.querySelectorAll(selector));

// localStorage may be unavailable (private browsing).
const store = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch { /* ignore */ } },
  remove(key) { try { localStorage.removeItem(key); } catch { /* ignore */ } },
};

let language = store.get("polaris.lang") || "cs";
let token = store.get("polaris.token");
let socket = null;
let online = false;
let retry = 500;
let retryTimer = 0;
let statusKey = "connecting";
let pairMessage = null;     // [key, seconds]
let typeMessage = null;     // [key, isError]
let enterAfter = false;
const repeats = new Map();

const t = (key) => (STRINGS[language] || STRINGS.cs)[key] || key;

function render() {
  document.documentElement.lang = language;
  document.title = t("title");
  $$("[data-i]").forEach((el) => { el.textContent = t(el.dataset.i); });
  $$("[data-label]").forEach((el) => { el.setAttribute("aria-label", t(el.dataset.label)); });
  $$("[data-placeholder]").forEach((el) => { el.placeholder = t(el.dataset.placeholder); });
  $("#lang").textContent = language === "cs" ? "EN" : "CS";
  $("#status span").textContent = t(statusKey);
  $("#status").classList.toggle("on", online);
  $("#pairError").textContent = pairMessage ? t(pairMessage[0]).replace("{s}", pairMessage[1]) : "";
  $("#typeResult").textContent = typeMessage ? t(typeMessage[0]) : "";
  $("#typeResult").classList.toggle("error", Boolean(typeMessage && typeMessage[1]));
}

function show(view) {
  $("#pairing").hidden = view !== "pairing";
  $("#remote").hidden = view !== "remote";
  $("#tabs").hidden = view !== "remote";
}

function setStatus(key, isOnline) {
  statusKey = key;
  online = isOnline;
  document.body.classList.toggle("offline", !isOnline);
  render();
}

// ---- connection -----------------------------------------------------------

function send(message) {
  if (online && socket && socket.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify(message));
    return true;
  }
  return false;
}

function connect() {
  clearTimeout(retryTimer);
  if (!token) { showPairing(); return; }
  if (socket && socket.readyState <= WebSocket.OPEN) return;
  show("remote");                      // dimmed until the server says "ready"
  const ws = new WebSocket(`ws://${location.host}/ws`);
  socket = ws;
  ws.addEventListener("open", () => ws.send(JSON.stringify({ t: "auth", token })));
  ws.addEventListener("message", (event) => {
    if (ws !== socket) return;
    const message = JSON.parse(event.data);
    if (message.t === "ready") {
      retry = 500;
      if (!store.get("polaris.lang")) language = message.language === "en" ? "en" : "cs";
      if (/^#[0-9a-f]{6}$/i.test(message.accent)) {
        document.documentElement.style.setProperty("--accent", message.accent);
      }
      setPointer(message.pointer);
      show("remote");
      setStatus("connected", true);
    } else if (message.t === "mode") {
      setPointer(message.pointer);
    } else if (message.t === "typed") {
      $("#send").disabled = false;
      $("#text").value = "";
      typeMessage = ["sent", false];
      if (enterAfter) send({ t: "key", k: "enter" });
      render();
    } else if (message.t === "error") {
      $("#send").disabled = false;
      typeMessage = ["typeFailed", true];
      render();
    }
  });
  ws.addEventListener("close", (event) => {
    if (ws !== socket) return;
    socket = null;
    stopAllRepeats();
    $("#send").disabled = false;
    if (event.code === 4401) {         // token revoked or unknown
      token = null;
      store.remove("polaris.token");
      showPairing();
      return;
    }
    setStatus("offline", false);
    retryTimer = setTimeout(connect, retry);
    retry = Math.min(retry * 2, 8000);
  });
}

function showPairing() {
  show("pairing");
  setStatus("unpaired", false);
}

// ---- pairing ----------------------------------------------------------------

let countdown = 0;

function lockFor(seconds) {
  clearInterval(countdown);
  let left = seconds;
  const step = () => {
    $("#pairButton").disabled = left > 0;
    pairMessage = left > 0 ? ["locked", left] : null;
    if (left <= 0) clearInterval(countdown);
    left -= 1;
    render();
  };
  countdown = setInterval(step, 1000);
  step();
}

async function pair() {
  const pin = $("#pin").value.trim();
  if ($("#pairButton").disabled) return;
  if (!/^[0-9]{6}$/.test(pin)) { pairMessage = ["shortPin"]; render(); return; }
  $("#pairButton").disabled = true;
  try {
    const response = await fetch("/api/pair", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pin }),
    });
    const body = await response.json();
    $("#pairButton").disabled = false;
    if (response.ok) {
      token = body.token;
      store.set("polaris.token", token);
      pairMessage = null;
      $("#pin").value = "";
      setStatus("connecting", false);
      connect();
    } else if (response.status === 429) {
      lockFor(body.retryAfter);
    } else {
      pairMessage = ["badPin"];
      $("#pin").select();
      render();
    }
  } catch {
    $("#pairButton").disabled = false;
    pairMessage = ["noServer"];
    render();
  }
}

// ---- keys -------------------------------------------------------------------

function vibrate() { if (navigator.vibrate) navigator.vibrate(12); }

function stopRepeat(button) {
  button.classList.remove("down-state");
  clearTimeout(repeats.get(button));
  repeats.delete(button);
}

function stopAllRepeats() { Array.from(repeats.keys()).forEach(stopRepeat); }

function activate(button) {
  if (button.dataset.click) send({ t: "click", b: button.dataset.click });
  else send({ t: "key", k: button.dataset.k });
}

function bindButton(button) {
  button.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    stopRepeat(button);
    button.classList.add("down-state");
    vibrate();
    activate(button);
    // Repeat is driven by the phone, so a lost connection can never leave a key stuck.
    const again = (delay) => {
      repeats.set(button, setTimeout(() => { activate(button); again(110); }, delay));
    };
    if ("repeat" in button.dataset) again(420);
    else repeats.set(button, 0);
  });
  ["pointerup", "pointercancel", "pointerleave"].forEach((name) =>
    button.addEventListener(name, () => stopRepeat(button)));
  // Keyboard and screen-reader activation produce a click without a pointer.
  button.addEventListener("click", (event) => { if (event.detail === 0) activate(button); });
  button.addEventListener("contextmenu", (event) => event.preventDefault());
}

function setPointer(enabled) {
  $("#pointer").setAttribute("aria-pressed", String(Boolean(enabled)));
}

// ---- touchpad ---------------------------------------------------------------

function bindTouchpad(surface) {
  const fingers = new Map();
  let gesture = null;
  const pending = { x: 0, y: 0, sx: 0, sy: 0 };
  let frame = 0;
  const NOTCH = 28;
  const clamp = (value, limit) => Math.max(-limit, Math.min(limit, value));

  function flush() {
    frame = 0;
    const dx = clamp(Math.trunc(pending.x), 500);
    const dy = clamp(Math.trunc(pending.y), 500);
    pending.x -= Math.trunc(pending.x);
    pending.y -= Math.trunc(pending.y);
    if (dx || dy) send({ t: "move", dx, dy });
    const sx = clamp(Math.trunc(pending.sx / NOTCH), 20);
    const sy = clamp(Math.trunc(pending.sy / NOTCH), 20);
    pending.sx -= Math.trunc(pending.sx / NOTCH) * NOTCH;
    pending.sy -= Math.trunc(pending.sy / NOTCH) * NOTCH;
    if (sx || sy) send({ t: "scroll", dx: sx, dy: sy });
  }

  surface.addEventListener("pointerdown", (event) => {
    surface.setPointerCapture(event.pointerId);
    if (!fingers.size) gesture = { start: event.timeStamp, most: 0, travel: 0 };
    fingers.set(event.pointerId, { x: event.clientX, y: event.clientY, time: event.timeStamp });
    gesture.most = Math.max(gesture.most, fingers.size);
    surface.classList.add("down-state");
  });

  surface.addEventListener("pointermove", (event) => {
    const finger = fingers.get(event.pointerId);
    if (!finger) return;
    const dx = event.clientX - finger.x;
    const dy = event.clientY - finger.y;
    const dt = Math.max(8, event.timeStamp - finger.time);
    Object.assign(finger, { x: event.clientX, y: event.clientY, time: event.timeStamp });
    gesture.travel += Math.abs(dx) + Math.abs(dy);
    if (gesture.most === 1) {
      const gain = 1.2 + Math.min(2.2, Math.hypot(dx, dy) / dt * 1.6);
      pending.x += dx * gain;
      pending.y += dy * gain;
    } else if (fingers.size > 1) {
      // natural scrolling: the content follows the fingers
      pending.sx -= dx / fingers.size;
      pending.sy -= dy / fingers.size;
    }
    if (!frame) frame = requestAnimationFrame(flush);
  });

  function end(event) {
    if (!fingers.delete(event.pointerId) || fingers.size) return;
    surface.classList.remove("down-state");
    if (event.type === "pointerup" && event.timeStamp - gesture.start < 300 && gesture.travel < 12) {
      vibrate();
      send({ t: "click", b: gesture.most > 1 ? "right" : "left" });
    }
    pending.sx = pending.sy = 0;
  }
  surface.addEventListener("pointerup", end);
  surface.addEventListener("pointercancel", end);
  surface.addEventListener("contextmenu", (event) => event.preventDefault());
}

// ---- text ---------------------------------------------------------------------

function sendText() {
  // Line breaks and control characters are not typed; the server rejects them.
  const text = $("#text").value.replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]+/g, " ");
  // Array.from splits by code point; unpaired surrogates are dropped.
  const clipped = Array.from(text).filter((c) => c.length === 2 || c < "\ud800" || c > "\udfff")
    .slice(0, 500).join("");
  if (!clipped) return;
  enterAfter = $("#andEnter").checked;
  // A JSON-escaped message must stay under the server's 4096 byte limit.
  const message = { t: "text", text: clipped };
  if (new TextEncoder().encode(JSON.stringify(message)).length > 4000) {
    typeMessage = ["typeFailed", true];
  } else if (send(message)) {
    $("#send").disabled = true;
    typeMessage = ["sending", false];
  }
  render();
}

function selectTab(name) {
  stopAllRepeats();
  $$(".panel").forEach((panel) => { panel.hidden = panel.id !== `tab-${name}`; });
  $$("#tabs button").forEach((button) => {
    if (button.dataset.tab === name) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
}

// ---- start ----------------------------------------------------------------------

$$("[data-k], [data-click]").forEach(bindButton);
bindTouchpad($("#surface"));
$("#pointer").addEventListener("click", () => {
  vibrate();
  send({ t: "pointer", on: $("#pointer").getAttribute("aria-pressed") !== "true" });
});
$("#pairForm").addEventListener("submit", (event) => { event.preventDefault(); pair(); });
$("#pin").addEventListener("input", () => {
  $("#pin").value = $("#pin").value.replace(/[^0-9]/g, "").slice(0, 6);
  if ($("#pin").value.length === 6) pair();
});
$("#send").addEventListener("click", sendText);
$("#lang").addEventListener("click", () => {
  language = language === "cs" ? "en" : "cs";
  store.set("polaris.lang", language);
  render();
});
$$("#tabs button").forEach((button) =>
  button.addEventListener("click", () => selectTab(button.dataset.tab)));
document.addEventListener("visibilitychange", () => {
  stopAllRepeats();
  if (!document.hidden) { retry = 500; connect(); }
});
window.addEventListener("blur", stopAllRepeats);

render();
connect();
