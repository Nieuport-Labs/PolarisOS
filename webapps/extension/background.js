// Safety net for the first start with a freshly installed blocker: Chromium can
// drop the very first navigation and leave the application window blank.
'use strict';

importScripts('config.js');

const { startUrl } = globalThis.__polarisConfig;

async function recover() {
  for (const tab of await chrome.tabs.query({})) {
    const blank = !tab.url || tab.url === 'about:blank';
    if (blank && !tab.pendingUrl) chrome.tabs.update(tab.id, { url: startUrl });
  }
}

if (startUrl) {
  for (const delay of [1500, 4000, 7000]) setTimeout(recover, delay);
}
