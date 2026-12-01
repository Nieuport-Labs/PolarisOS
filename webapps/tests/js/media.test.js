'use strict';

const test = require('node:test');
const assert = require('node:assert');
const { belongs, seed, resumeButton } = require('../../extension/media.js');

function storage(initial = {}) {
  const data = { ...initial };
  return {
    data,
    getItem: (k) => (k in data ? data[k] : null),
    setItem: (k, v) => { data[k] = String(v); },
  };
}
const emby = {
  type: 'emby', url: 'https://tv.example', name: 'Home', token: 't1', userId: 'u1',
  serverId: 's1', generation: 'g1',
};
const jellyfin = { ...emby, type: 'jellyfin' };
const stored = (s, key) => JSON.parse(s.data[key]).Servers;

test('the server is recognised by its address only', () => {
  assert.ok(belongs(emby, 'https://tv.example/web/index.html'));
  assert.ok(!belongs(emby, 'https://tv.example.evil/web/index.html'));
  assert.ok(!belongs({ ...emby, url: 'https://tv.example/media' }, 'https://tv.example/web/'));
});

test('an empty Emby client is signed in', () => {
  const s = storage();
  assert.ok(seed(s, emby, 1000));
  const [entry] = stored(s, 'servercredentials3');
  assert.strictEqual(entry.Id, 's1');
  assert.strictEqual(entry.ManualAddress, 'https://tv.example');
  assert.strictEqual(entry.UserId, 'u1');
  assert.deepStrictEqual(entry.Users, [{ UserId: 'u1', AccessToken: 't1' }]);
});

test('an empty Jellyfin client is signed in', () => {
  const s = storage();
  assert.ok(seed(s, jellyfin, 1000));
  const [entry] = stored(s, 'jellyfin_credentials');
  assert.strictEqual(entry.AccessToken, 't1');
  assert.strictEqual(entry.UserId, 'u1');
});

test('signing out in the web client is respected until a new sign-in', () => {
  const s = storage();
  seed(s, emby, 1000);
  s.data.servercredentials3 = JSON.stringify({ Servers: [{ Id: 's1', Users: [] }] });
  assert.ok(!seed(s, emby, 2000));
  assert.ok(seed(s, { ...emby, generation: 'g2', token: 't2' }, 3000));
  assert.strictEqual(stored(s, 'servercredentials3')[0].Users[0].AccessToken, 't2');
});

test('an account chosen in the web client and other servers are left alone', () => {
  const other = { Id: 'x', AccessToken: 'keep' };
  const mine = { Id: 's1', UserId: 'u9', Users: [{ UserId: 'u9', AccessToken: 'theirs' }] };
  const s = storage({ servercredentials3: JSON.stringify({ Servers: [other, mine] }) });
  assert.ok(!seed(s, emby, 1000));
  assert.deepStrictEqual(stored(s, 'servercredentials3'), [other, mine]);
});

test('damaged data of the client is not overwritten', () => {
  const s = storage({ servercredentials3: '{' });
  assert.ok(!seed(s, emby, 1000));
  assert.strictEqual(s.data.servercredentials3, '{');
});

test('only the visible resume button of the chosen title is pressed', () => {
  const hidden = { checkVisibility: () => false };
  const shown = { checkVisibility: () => true };
  const asked = [];
  const doc = { querySelectorAll: (q) => { asked.push(q); return [hidden, shown]; } };
  const play = { item: '12', nonce: 'n' };
  const page = 'https://tv.example/web/index.html#!/item?id=';
  assert.strictEqual(resumeButton(emby, play, `${page}12&serverId=s1`, doc), shown);
  assert.strictEqual(resumeButton(emby, play, `${page}123&serverId=s1`, doc), null);
  assert.deepStrictEqual(asked, ['.btnResume:not(.hide)']);
});
