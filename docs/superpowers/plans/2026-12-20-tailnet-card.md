# Merged Tailnet Card Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Tailnet map, Tailscale peers and Tailnet devices & policy cards with one card: network tree, machines table, policy strip and a slide-out panel.

**Architecture:** A pure model block inside `index.html` (between `// tn-model:start` and `// tn-model:end`) merges Tailscale peers with admin API devices; node tests extract and run it. All rendering stays in `index.html` with the existing helpers. A small Python server feeds the page sample data for headless-browser checks.

**Tech Stack:** Vanilla JS/CSS in one HTML file, no build step; `node --test` (Node 26); Python 3 stdlib; Edge headless.

**Spec:** [../specs/2026-12-20-tailnet-card-design.md](../specs/2026-12-20-tailnet-card-design.md)

## Global Constraints

- No change to `server.py`, anything in `host/`, or the API.
- No new dependency and no build step.
- `index.html` is CRLF in this working copy (`core.autocrlf=true`). Edit in place; never rewrite it with a script that changes line endings.
- Device, user and visitor strings reach the DOM only as text (`h(..., {text})` or `textContent`), never `innerHTML`.
- Colors only from the existing tokens (`--s1 --s3 --good --warning --critical --ink --ink-2 --axis --grid --border --wash --surface`); light and dark both work.
- The label for a device only the admin API knows is exactly `no grant`.
- The card keeps `data-card="tailnet"` and span 12.
- Work on `dev`. Commit per task; do not push; never push `main`. End each commit message with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

1. Tailscale socket not mounted but admin API working: devices still list, route reads `—`, never `no grant`. (Task 1 test)
2. Beszel agent down: no stale CPU or disk on the card. (Task 1 test)
3. A device disappears while its panel is open: the panel closes, no exception. (Task 1 test, used in Task 3)
4. Admin devices with no IPv4 or the same name stay separate entries. (Task 1 test)
5. A device name containing markup shows as text. (Task 2 fixture, Task 4 check)

## Preview checks

Used by Tasks 2 to 6. Run the server in the background, then:

```bash
EDGE="/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
OUT="<a scratch directory outside the repo, as a C:/ path>"
"$EDGE" --headless=new --disable-gpu --virtual-time-budget=8000 --window-size=1280,2400 --screenshot="$OUT/shot.png" "http://127.0.0.1:8766/#traffic"
"$EDGE" --headless=new --disable-gpu --virtual-time-budget=8000 --dump-dom "http://127.0.0.1:8766/#traffic" > "$OUT/dom.html"
```

Open each screenshot and look at it. A check passes only on what the screenshot or DOM shows.

---

### Task 1: Device model

**Files:**
- Create: `tests/tailnet.test.mjs`
- Modify: `dashboard/app/static/index.html` (new block just above the `// ---------- Tailnet map (hub` comment)

**Interfaces:**
- Produces, all self-contained (no globals, no DOM):
  - `tnModel({peers, admin, latency, audit, selfIp, now}) -> Device[]` in tree order. `peers`: `ts.peers` or `null` when Tailscale is unavailable. `admin`: `tsAdmin.devices` or `null`. `latency`: `{ip: {ms}}`. `audit`: `[{ip, unexpected}]`. `now`: ms epoch.
  - `Device = {key, ip, name, os, peer, admin, route, ms, trouble}`. `key` is the IPv4, else `'id:' + admin.id`. `route` is `'direct' | 'peer-relay' | 'derp' | 'idle' | 'offline' | 'nogrant' | 'unknown'`. `trouble` is `null` or `{rank, level: 'bad' | 'warn', text}`.
  - `tnTroubleFirst(devices) -> Device[]` (new array).
  - `tnBeszel(systems, device) -> {cpu, disk} | null`.
  - `tnSelValid(sel, devices, clients) -> sel | null`.

- [ ] **Step 1: Write the failing test**

```js
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const html = readFileSync(new URL('../dashboard/app/static/index.html', import.meta.url), 'utf8');
const m = /\/\/ tn-model:start\r?\n([\s\S]*?)\/\/ tn-model:end/.exec(html);
assert.ok(m, 'tn-model block not found in index.html');
const {tnModel, tnTroubleFirst, tnBeszel, tnSelValid} =
  new Function(m[1] + '\nreturn {tnModel, tnTroubleFirst, tnBeszel, tnSelValid};')();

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
```

- [ ] **Step 2: Run it to verify it fails**

Run: `node --test tests/tailnet.test.mjs`
Expected: FAIL with `tn-model block not found in index.html`

- [ ] **Step 3: Implement the four functions between the markers**

Key expiry comes from `admin.expires` when there is an admin device, else `peer.keyExpiry` / `peer.expired`. Days left are computed from `now`. Mobile OS is `ios` or `android`, compared in lower case (as `MOBILE_OS` in the collector). Offline trouble applies only to peers. Ties within a group sort by name.

- [ ] **Step 4: Run the tests**

Run: `node --test tests/tailnet.test.mjs`
Expected: 11 pass, 0 fail

- [ ] **Step 5: Show the check can fail**

Change the 14-day threshold to 15 and run again: `a key with 14 days or more left is not trouble` must fail. Restore 14 and rerun: all pass.

- [ ] **Step 6: Commit** `git add tests/tailnet.test.mjs dashboard/app/static/index.html` — "Add the merged tailnet device model"

---

### Task 2: Preview server

**Files:**
- Create: `tests/preview.py`

**Interfaces:**
- Produces: `python -I tests/preview.py [--port 8766] [--without tailscale|admin|beszel]... [--theme dark|light] [--click CSS_SELECTOR]`, binding `127.0.0.1` only.
  - `/` serves `dashboard/app/static/index.html`; other static files from the same folder.
  - `--theme` injects a script setting `localStorage.theme` before the page script; `--click` injects one that clicks the selector 3 s after load.
  - `/phone` serves a page with one 390 px by 2400 px iframe of `/#traffic`.
  - `/api/live`, `/api/tailnet`, `/api/tspolicy`, `/api/me`, `/api/timeline`, `/api/geo` return JSON built in the script, with times relative to now.

Shapes: copy the field names read by `_ts_peer` (`server.py:352`), `collect_tsadmin` (`vpsdash-hoststatus:1129`), `fetch_beszel` (`server.py:101`) and, for `internet.clients`, `tnRenderNet` (`index.html`). `/api/live` needs `at`, `beszel`, `tailscale`, `tailnet`, `internet`, `host.{ok,tsAdmin,netaudit,tailnet}`; other sources may be `{ok: false, error: "sample"}`.

Sample data (made up, no real names or addresses):

| Device | Peer | Admin | Notes |
| --- | --- | --- | --- |
| this VPS `my-vps` 100.64.0.1 | self, `Relay: nyc` | yes | Beszel system, `SITE_NAME` |
| desktop, homelab, macbook | direct, 3 / 4 / 5 ms | yes | homelab has a Beszel system |
| nas 100.64.0.4 | direct, 5 ms | yes | Beszel, disk 90; audit unexpected 8080; one `tsacct` service row |
| phone (iOS) | derp `nyc`, 46 ms | yes | |
| work-laptop | peer-relay, 75 ms | yes | key expires in 7.5 days |
| garage-pi | offline, last seen 3 h ago | yes | |
| family-ipad | none | yes | so `no grant` |
| `<img src=x onerror=alert(1)>` | direct, 9 ms | yes | proves names render as text |

Plus two `internet.clients`, one streaming, and a policy with one change.

- [ ] **Step 1: Write `tests/preview.py`**
- [ ] **Step 2: Check the data**

Run the server in the background, then:

```bash
curl -s http://127.0.0.1:8766/api/live | python -c "import json,sys; d=json.load(sys.stdin); print(len(d['tailscale']['peers']), len(d['host']['tsAdmin']['devices']), len(d['internet']['clients']))"
```

Expected: `8 10 2`

- [ ] **Step 3: Check the page as it is today**

Take a screenshot (see Preview checks). Expected: the three current cards, filled from the sample data. Keep it as the "before" picture.

- [ ] **Step 4: Commit** — "Add a sample-data preview server for the dashboard page"

---

### Task 3: Slide-out panel

**Files:**
- Modify: `dashboard/app/static/index.html`

**Interfaces:**
- Consumes: Task 1 functions.
- Produces:
  - `tnDevices() -> Device[]`: calls `tnModel` with `LIVE` / `HS()` data.
  - `tnSelect(key)`: opens the panel on `'self'`, `'internet'`, `'net:' + ip` or a device key.
  - `renderDrawer()`: fills the open panel; does nothing when closed.
  - `tnKeepFocus(container, render)`: runs `render`, then refocuses the element with the same `data-k`.

- [ ] **Step 1: Move `#tnPanel` into a `<dialog id="tnDrawer">`** outside `#root` (next to `#tip`), with a close button outside `#tnPanel`. Dock it right, full height, 420 px, 100% wide under 640 px. Open with `showModal()`; close on the button, Esc (native) and a backdrop click. On close set `tnSel = null` and focus the element that opened it, found again by `data-k`.

- [ ] **Step 2: Replace `tnRenderPanel(panel, ts, totals)` calls with `renderDrawer()`.** Remove the two "auto-select the first online device" lines (circle view and US view). Run the selection through `tnSelValid` on each render and close the panel when it returns `null`. `renderDrawer` must work when `ts` is not ok.

- [ ] **Step 3: Add the panel contents**
  - Device with a peer: today's content, then an **Admin** section from `device.admin`: owner or tags, OS and client version, update available, approval, routes, pending routes, exit node, shields up, shared in, date added, and `new · <ago>` when a `joined` event is under 7 days old. Show the peer's host name when it differs from its name.
  - Device without a peer: the warning, the Admin section, IP and last seen. No rates, chart or services.
  - `'internet'`: one button per visitor (name, location, rate) opening `'net:' + ip`; the visitor view gets a back button.

- [ ] **Step 4: Point the peers table row click at `tnSelect(p.ip)`** and make the circle map single-column.

- [ ] **Step 5: Verify**

`node --test tests/tailnet.test.mjs` passes. With `--click '#peers tbody tr'`, the screenshot shows the panel docked right with rates, path and an Admin section. Without `--click` no panel shows. With `--click '#peers tbody tr' --without admin` the panel shows no Admin section.

- [ ] **Step 6: Commit** — "Show tailnet device details in a slide-out panel"

---

### Task 4: Machines table and policy strip

**Files:**
- Modify: `dashboard/app/static/index.html`

**Interfaces:**
- Consumes: `tnDevices`, `tnTroubleFirst`, `tnSelect`, `tnKeepFocus`.
- Produces: `#tnTable`, `#tnPolicy` and the header summary `#tnSub`, all inside the `tailnet` card; `renderPolicy()` (replaces `renderTsAdmin`).

- [ ] **Step 1: Render the table** under the map, in both views, before any early return in `renderTailnet` (so it shows without Tailscale or with the tab hidden). Columns: Machine (name, OS, warning text) · Route · RTT · Last 10 min (sparkline of rx + tx) · Since start · Node key · Client · Owner. Order: `tnTroubleFirst`. Only here does the status dot use the `.status bad|warn` classes, so the tab badge counts each device once; offline phones use `.status off`. Rows open the panel by click, Enter or Space and carry `data-k`. Route cell: `direct`, `DERP nyc`, `peer relay`, `idle`, `offline`, `no grant`, or `—` for unknown. Under 640 px keep Machine, Route and RTT.

- [ ] **Step 2: Write the header summary** into `#tnSub`: tailnet name, devices, connected, needing attention, client updates, waiting for approval, key expiry (next one), MagicDNS, this server's state when not `Running`, admin check age. Remove the two other `setText('#tnSub', …)` calls; move the US view's GeoIP caveat into `#tnExtra`.

- [ ] **Step 3: Turn `renderTsAdmin` into `renderPolicy`** writing only the policy strip into `#tnPolicy`, keeping its `taKey` cache, setup instructions (not configured), failed-check line with data age, "View file" and "Changes".

- [ ] **Step 4: Delete** the `peers` and `tsadmin` cards, `renderPeers` and its callers, the `#peers` CSS (including the phone media rule), and both ids from `DEFAULT_LAYOUT` and `SPAN`.

- [ ] **Step 5: Verify**

`node --test tests/tailnet.test.mjs` passes. `grep -nE "renderPeers|renderTsAdmin|#peers|'tsadmin'" dashboard/app/static/index.html` prints nothing. Screenshot: one card, table with trouble on top in the order nas, work-laptop, garage-pi, and `family-ipad` reading `no grant`. The DOM dump contains `&lt;img src=x` and no `<img src="x"`. With `--without tailscale`: rows still listed, route `—`, no `no grant`. With `--without admin`: peers listed, the strip shows the setup instructions.

- [ ] **Step 6: Commit** — "Merge peers and devices into one machines table"

---

### Task 5: Network tree

**Files:**
- Modify: `dashboard/app/static/index.html`

**Interfaces:**
- Consumes: `tnDevices`, `tnBeszel`, `tnSelect`, `tnKeepFocus`.
- Produces: `renderTree()` into `#tnTree`, shown in the Devices view; `#tnFig` shows only in the US map view.

- [ ] **Step 1: Build the tree** as in the spec and mockup A.
  - Top: Internet (visitor count, streaming count; opens `'internet'`) and Home relay (`ts.self.relay`).
  - Hub: name, uptime (`dur(host.info.u)`), IP, CPU / memory / disk from `latest()`, total rate, load; opens `'self'`.
  - Device cards in `tnModel` order: status dot, name, OS and IP, or `trouble.text` in its color instead; then CPU and disk from `tnBeszel`, else `↓ ↑` following the Live rate / Since start toggle; offline shows last seen, `no grant` shows its admin connection state.
  - Connectors: solid for direct and idle, dashed for relays, dotted for offline, no grant and unknown; label is the route text plus `· N ms`. A legend names the three styles.
  - Cards are buttons with `data-k`. Four columns, fewer as the card narrows. Under 640 px hide the connectors and put the route on the card.
  - Without Tailscale, show the error above the tree and still draw admin devices.

- [ ] **Step 2: Delete the circle view** code in `renderTailnet`, plus `tnOrder`, `tnEpSeen`, `tnEpHost` and styles only it used. This also drops the "N devices share public IP" band and the "one device carries X% of the traffic" line; each device's endpoint and traffic share stay in the panel. Keep `tnPlace` / `tnAnimate` for the US map. Show the received / sent / path legend only in the US view. Rename "tailnet map" to "Tailnet card" in the footer and set the card title to "Tailnet".

- [ ] **Step 3: Verify**

`node --test tests/tailnet.test.mjs` passes. Screenshots, each opened and checked for overlap, clipping and unreadable text:
  - `--theme dark` and `--theme light` at 1280 wide: tree matches mockup A's structure; homelab and nas show CPU and disk, others traffic.
  - `/phone`: one column, no connector lines, route on each card, no sideways scroll.
  - `--without beszel`: no CPU or disk on any card, page otherwise complete.
  - `--without tailscale`: error shown, admin devices still drawn.
  - `--click '#tnView button[data-v="map"]'`: US map draws, table and policy strip stay below.

- [ ] **Step 4: Commit** — "Draw the tailnet as a network tree"

---

### Task 6: README, review and the server check

**Files:**
- Modify: `README.md` (feature table rows for the tailnet map and devices & policy; the "Tailnet devices & policy" section's first paragraph)

- [ ] **Step 1: Update the README** to describe one Tailnet card: tree, table, panel, policy strip, and that CPU and disk need a Beszel system with the device's name. Keep the OAuth setup steps.
- [ ] **Step 2: Run** `node --test tests/tailnet.test.mjs` (11 pass) and commit — "Describe the merged Tailnet card"
- [ ] **Step 3: Dispatch the `reviewer` agent** on `git diff b347d15..HEAD`, with the spec and the Review Focus list. Fix or reject each finding.
- [ ] **Step 4: Check on the VPS.** Needs the user: permission to push `dev`, then the path of the repo clone on the server. `server.py` reads `index.html` on every request, so copying that one file from `origin/dev` into `/opt/stacks/vps-dashboard/app/static/` is enough, and copying it from `origin/main` undoes it. One command block per message, each with what its output must show. The task stays open until the user confirms the card on the real data.
