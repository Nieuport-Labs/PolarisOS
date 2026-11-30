// Runs in the page's own world before any site script: report codecs without
// hardware decoding as unsupported so that players choose H.264.
'use strict';

(function (root) {
  const PATTERNS = { av1: /^av01/, vp9: /^(vp09|vp9)/ };

  function isBlocked(type, blocked) {
    const match = /codecs\s*=\s*("[^"]*"|'[^']*'|[^;]*)/i.exec(String(type || ''));
    if (!match) return false;
    return match[1].replace(/["']/g, '').toLowerCase().split(',')
      .some((c) => blocked.some((b) => PATTERNS[b] && PATTERNS[b].test(c.trim())));
  }

  function install(win, blocked) {
    for (const name of ['MediaSource', 'ManagedMediaSource', 'WebKitMediaSource']) {
      const source = win[name];
      if (!source || !source.isTypeSupported) continue;
      const original = source.isTypeSupported;
      source.isTypeSupported = function isTypeSupported(type) {
        return !isBlocked(type, blocked) && original.call(source, type);
      };
    }
    const media = win.HTMLMediaElement && win.HTMLMediaElement.prototype;
    if (media) {
      const original = media.canPlayType;
      media.canPlayType = function canPlayType(type) {
        return isBlocked(type, blocked) ? '' : original.call(this, type);
      };
    }
    const capabilities = win.navigator && win.navigator.mediaCapabilities;
    if (capabilities && capabilities.decodingInfo) {
      const original = capabilities.decodingInfo.bind(capabilities);
      capabilities.decodingInfo = function decodingInfo(config) {
        const video = config && config.video;
        if (video && isBlocked(video.contentType, blocked)) {
          return Promise.resolve({
            supported: false, smooth: false, powerEfficient: false, keySystemAccess: null,
          });
        }
        return original(config);
      };
    }
  }

  const api = { isBlocked, install };
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
    return;
  }
  const config = root.__polarisConfig;
  delete root.__polarisConfig; // do not leave a fingerprint on the page
  if (config && Array.isArray(config.blockCodecs) && config.blockCodecs.length) {
    install(root, config.blockCodecs);
  }
})(globalThis);
