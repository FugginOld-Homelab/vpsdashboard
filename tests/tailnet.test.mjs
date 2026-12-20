import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const html = readFileSync(new URL('../dashboard/app/static/index.html', import.meta.url), 'utf8');
const m = /\/\/ tn-model:start\r?\n([\s\S]*?)\/\/ tn-model:end/.exec(html);
assert.ok(m, 'tn-model block not found in index.html');
const {tnModel, tnTroubleFirst, tnBeszel, tnSelValid, tnAlong, tnVisitorCards} =
  new Function(m[1] + '\nreturn {tnModel, tnTroubleFirst, tnBeszel, tnSelValid, tnAlong, tnVisitorCards};')();

const NOW = Date.parse('2026-12-20T12:00:00Z');
const inDays = d => new Date(NOW + d * 86400e3).toISOString();
const peer = (name, ip, o = {}) => ({name, host: name, ip, os: 'linux', online: true, path: 'direct', relay: null, keyExpiry: null, expired: false, ...o});
const adm = (name, ip, o = {}) => ({id: name, name, host: name, ip, os: 'linux', connected: true, authorized: true, expires: null, ...o});
const run = o => tnModel({peers: [], admin: null, latency: {}, audit: [], selfIp: '100.0.0.1', now: NOW, ...o});
const col = (list, k) => list.map(d => d[k]);

test('union of peers and admin devices, this server left out', () => {
  const out = run({peers: [peer('a', '100.0.0.2')], admin: [adm('vps', '100.0.0.1'), adm('a', '100.0.0.2'), adm('ipad', '100.0.0.3')]});
  assert.deepEqual(col(out, 'name'), ['a', 'ipad']);
  assert.deepEqual(col(out, 'route'), ['direct', 'nogrant']);
  assert.equal(out[0].admin.name, 'a');
  assert.equal(out[1].peer, null);
});

test('without Tailscale the route is unknown, never no grant', () => {
  assert.deepEqual(col(run({peers: null, selfIp: null, admin: [adm('a', '100.0.0.2')]}), 'route'), ['unknown']);
});

test('a peer with an empty name and no admin record is named by its IP', () => {
  assert.deepEqual(col(run({peers: [peer('', '100.0.0.2')]}), 'name'), ['100.0.0.2']);
});

test('without the admin API the peers still list', () => {
  const out = run({peers: [peer('a', '100.0.0.2')]});
  assert.deepEqual(col(out, 'name'), ['a']);
  assert.equal(out[0].admin, null);
});

test('nearest first, then no ping time, then no grant, then offline', () => {
  const out = run({
    peers: [peer('gone', '100.0.0.9', {online: false}), peer('silent', '100.0.0.8'), peer('far', '100.0.0.7'), peer('near', '100.0.0.6')],
    admin: [adm('ipad', '100.0.0.3')],
    latency: {'100.0.0.7': {ms: 40}, '100.0.0.6': {ms: 2}},
  });
  assert.deepEqual(col(out, 'name'), ['near', 'far', 'silent', 'ipad', 'gone']);
  assert.deepEqual(col(out, 'ms'), [2, 40, null, null, null]);
});

test('route kinds', () => {
  const out = run({peers: [
    peer('a', '100.0.0.2', {path: 'derp'}), peer('b', '100.0.0.3', {path: 'peer-relay'}),
    peer('c', '100.0.0.4', {path: null}), peer('d', '100.0.0.5', {online: false, path: null})]});
  assert.deepEqual(col(out, 'route'), ['derp', 'peer-relay', 'idle', 'offline']);
});

test('trouble first: approval, port, expired, expiring, offline, rest', () => {
  const out = tnTroubleFirst(run({
    peers: [peer('fine', '100.0.0.2'), peer('off', '100.0.0.3', {online: false}), peer('soon', '100.0.0.4'),
      peer('old', '100.0.0.5'), peer('port', '100.0.0.6'), peer('new', '100.0.0.7')],
    admin: [adm('soon', '100.0.0.4', {expires: inDays(7.5)}), adm('old', '100.0.0.5', {expires: inDays(-1)}),
      adm('new', '100.0.0.7', {authorized: false})],
    audit: [{ip: '100.0.0.6', unexpected: [{port: 8080}]}],
  }));
  assert.deepEqual(col(out, 'name'), ['new', 'port', 'old', 'soon', 'off', 'fine']);
  assert.deepEqual(out.map(d => d.trouble?.level ?? null), ['bad', 'bad', 'bad', 'warn', 'bad', null]);
  assert.deepEqual(out.map(d => d.trouble?.text ?? null),
    ['Needs approval', 'Unexpected port 8080', 'Key expired', 'Key expires in 7 days', 'Offline', null]);
});

test('a sleeping phone is not trouble', () => {
  const out = run({peers: [peer('i', '100.0.0.2', {os: 'iOS', online: false}), peer('a', '100.0.0.3', {os: 'android', online: false})]});
  assert.deepEqual(col(out, 'trouble'), [null, null]);
});

test('a key with 14 days or more left is not trouble', () => {
  assert.equal(run({peers: [peer('a', '100.0.0.2', {keyExpiry: inDays(14.5)})]})[0].trouble, null);
  assert.equal(run({peers: [peer('a', '100.0.0.2', {keyExpiry: inDays(13.5)})]})[0].trouble.level, 'warn');
});

test('admin devices without IPv4 stay separate', () => {
  const out = run({admin: [adm('x', null, {id: '1'}), adm('x', null, {id: '2'})]});
  assert.deepEqual(col(out, 'key'), ['id:1', 'id:2']);
});

test('CPU and disk only from a Beszel system that is up and has the same name', () => {
  const sys = status => [{name: 'NAS', status, history: [{cpu: 1, dp: 2}, {cpu: 23, dp: 90}]}];
  const d = {name: 'nas', peer: null, admin: null};
  assert.deepEqual(tnBeszel(sys('up'), d), {cpu: 23, disk: 90});
  assert.equal(tnBeszel(sys('down'), d), null);
  assert.equal(tnBeszel(sys('up'), {...d, name: 'other'}), null);
  assert.deepEqual(tnBeszel(sys('up'), {name: 'other', peer: {host: 'Nas'}, admin: null}), {cpu: 23, disk: 90});
});

test('a selection that no longer exists is dropped', () => {
  const devs = [{key: '100.0.0.2'}], clients = [{ip: '203.0.113.5'}];
  for (const sel of ['self', 'internet', '100.0.0.2', 'net:203.0.113.5']) assert.equal(tnSelValid(sel, devs, clients), sel);
  for (const sel of ['100.0.0.9', 'net:203.0.113.9', null]) assert.equal(tnSelValid(sel, devs, clients), null);
});

test('a point along a bent connector, with the sideways direction for its lane', () => {
  const pts = [[0, 0], [0, 10], [30, 10]];   // 40 long
  const at = f => { const q = tnAlong(pts, f); return [q.x, q.y]; };
  assert.deepEqual([at(0), at(0.25), at(0.625), at(1)], [[0, 0], [0, 10], [15, 10], [30, 10]]);
  const q = tnAlong(pts, 0.625);
  assert.deepEqual([q.nx + 0, q.ny], [0, 1]);   // + 0 turns -0 into 0
  const straight = tnAlong([[5, 0], [5, 0], [5, 8]], 0.5);   // the device sits right under the trunk
  assert.deepEqual([straight.x, straight.y], [5, 4]);
});

test('web visitors get a card each, up to four, never likely bots', () => {
  const c = (name, dc) => ({name, dc});
  assert.deepEqual(col(tnVisitorCards([c('a'), c('bot', 'Hetzner'), c('b'), c('c'), c('d'), c('e')]), 'name'), ['a', 'b', 'c', 'd']);
  assert.deepEqual(tnVisitorCards(undefined), []);
});
