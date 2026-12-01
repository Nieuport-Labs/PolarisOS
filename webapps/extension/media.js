// The web client of the user's own media server (Emby, Jellyfin): sign it in with the
// account connected in the settings, and press "Resume" for a title chosen on the home
// screen. Runs in the isolated world, only on the server's host.
'use strict';

(function (root) {
  const CLIENTS = {
    emby: { key: 'servercredentials3', resume: '.btnResume:not(.hide)' },
    jellyfin: { key: 'jellyfin_credentials', resume: '.btnPlay[data-action="resume"]:not(.hide)' },
  };
  const MANUAL = 2; // ConnectionMode.Manual of both clients
  const WAIT_MS = 500;
  const TRIES = 80;

  const trim = (url) => url.replace(/\/+$/, '').toLowerCase();
  const belongs = (server, href) => href.toLowerCase().startsWith(`${trim(server.url)}/`);

  function signedIn(entry) {
    return Boolean(entry.AccessToken || (entry.Users || []).some((u) => u.AccessToken));
  }

  // Returns true when the credentials were written. Once per sign-in: whoever signs out
  // in the web client stays signed out, and an account chosen there is left alone.
  function seed(storage, server, now) {
    const { key } = CLIENTS[server.type];
    const marker = `polaris.signin.${server.serverId}`;
    if (storage.getItem(marker) === server.generation) return false;
    let data;
    try {
      data = JSON.parse(storage.getItem(key) || '{}');
    } catch {
      return false;
    }
    if (!data || typeof data !== 'object') return false;
    if (!Array.isArray(data.Servers)) data.Servers = [];
    let entry = data.Servers.find((s) => s.Id === server.serverId);
    if (entry && signedIn(entry)) return false;
    if (!entry) {
      entry = { Id: server.serverId };
      data.Servers.push(entry);
    }
    Object.assign(entry, {
      Name: entry.Name || server.name,
      ManualAddress: server.url,
      LastConnectionMode: MANUAL,
      DateLastAccessed: now,
      UserId: server.userId,
    });
    if (server.type === 'emby') {
      delete entry.AccessToken;
      entry.Users = [...(entry.Users || []).filter((u) => u.UserId !== server.userId),
        { UserId: server.userId, AccessToken: server.token }];
    } else {
      entry.AccessToken = server.token;
    }
    storage.setItem(key, JSON.stringify(data));
    storage.setItem(marker, server.generation);
    return true;
  }

  // The visible resume button of the page of this title, or null.
  function resumeButton(server, play, href, doc) {
    if (!href.includes(`id=${play.item}&`) && !href.endsWith(`id=${play.item}`)) return null;
    return [...doc.querySelectorAll(CLIENTS[server.type].resume)]
      .find((b) => !b.disabled && b.checkVisibility()) || null;
  }

  function start(config) {
    const server = (config.servers || []).find((s) => CLIENTS[s.type] && belongs(s, location.href));
    if (!server) return;
    seed(localStorage, server, Date.now());
    const play = config.play;
    if (!play || sessionStorage.getItem('polaris.played') === play.nonce) return;
    let tries = 0;
    let previous = null;
    const timer = setInterval(() => {
      const button = resumeButton(server, play, location.href, document);
      // seen twice in a row: the client has had time to attach its handlers
      if (button && button === previous) {
        sessionStorage.setItem('polaris.played', play.nonce);
        button.click();
      }
      previous = button;
      tries += 1;
      if (tries >= TRIES || sessionStorage.getItem('polaris.played') === play.nonce) {
        clearInterval(timer);
      }
    }, WAIT_MS);
  }

  if (typeof module !== 'undefined') module.exports = { belongs, seed, resumeButton };
  else if (root.__polarisMedia) start(root.__polarisMedia);
})(globalThis);
