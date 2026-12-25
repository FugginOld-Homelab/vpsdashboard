# VPS Dashboard

A live, single-page dashboard for a self-hosted Docker VPS. It's a stdlib-only Python backend in a
read-only `python:3.13-alpine` container (uid 65534, no published ports), plus a few root
systemd timers that collect host facts the container isn't allowed to read itself.

Tabs: **Status**, **Security**, **Traffic & network**, **System**, under 6 pinned summary tiles.
You can drag cards between tabs (the layout is saved per browser). It works on phones and can be
installed as an app (PWA, needs HTTPS).

## What it shows and where the data comes from

| Card(s) | Source | Required setup |
|---|---|---|
| CPU / memory / disk, 7- and 30-day history, monthly bandwidth | [Beszel](https://beszel.dev) hub (PocketBase API) | verified **read-only** Beszel user in `.env`. The system whose name matches `SITE_NAME` is used |
| Monitors | [Uptime Kuma](https://uptime.kuma.pet) `/metrics` | API key |
| Requests by host, internet clients, scanners | Nginx Proxy Manager access logs (mounted read-only) | NPM data dir |
| Bans, alerts | CrowdSec LAPI | `cscli bouncers add vps-dashboard` |
| Tailnet card: network tree (lines styled by path: direct, through a relay, offline or no grant), machines table and a panel per device with per-service traffic, latency and node key expiry. CPU and disk on the tree need a Beszel system with the device's name | Tailscale LocalAPI socket (read-only GET) + `tsacct` nft counters; CPU and disk from Beszel | Tailscale |
| Tailnet card, admin API part: every device as the admin console sees it (owner, client version and updates, last seen, key expiry, approval, routes) and the policy file with a diff per change | Tailscale API (read-only OAuth client), in the collector every 10 min → `status.json` + `tspolicy.json` | `/etc/vpsdash-tsapi/env`, see below |
| Now playing | Plex `/status/sessions`, Jellyfin `/Sessions` | token / API key |
| Maintenance, reboot-required, apt, unattended-upgrades, SSH logins, public exposure check, Dockwatch, post-quantum check | `vpsdash-hoststatus` (root, every minute) → `/var/lib/vpsdash-hoststatus/status.json` | installed by `install.sh` |
| Where traffic comes from (world map) | same collector, every 10 min → `geo.json` | `python3-maxminddb` + CrowdSec's GeoLite2 DBs |
| Tailnet card **US map** view (devices and web visitors placed by GeoIP of their public address; home at `HOME_LATLON`, else GeoIP of `HOME_IP`) | same collector: `tailnet.geo` every minute, visitor locations in `geo.json` | as above. State outlines: US Census Bureau (public domain) via [us-atlas](https://github.com/topojson/us-atlas) 3.0.1, simplified, in `static/us-states.json` |
| Tailnet grant audit | `vpsdash-netaudit` (root, nmap over `tailscale0`, every 6 h) | `--netaudit` |
| Backups | `/var/lib/vpsdash-backup/status.json` | `--backup` (restic), or any job that writes that file |
| Update button (Maintenance card) | `vpsdash-upgrade` (root, on request) | `--update-button` |
| Reboot button (Maintenance card, only when a reboot is needed) | `vpsdash-reboot` (root, on request) | `--reboot-button` |
| Services table status, health, restarts; crash/unhealthy alerts | `docker inspect` in the collector (every minute) | Docker |
| Docker disk (images, build cache, volumes, logs) | `docker system df -v` in the collector (every 10 min) | Docker |
| Activity (7-day timeline: updates, reboots, bans, crashes, backups, logins, alerts) | collector, every 2 min → `timeline.json` | none |
| Dockwatch **Check now** | Dockwatch HTTP API (`/v1/update`) | `DOCKWATCH_API_TOKEN` in `.env` |
| Restore test row (Backups card) | `vpsdash-restore-test` (root, monthly) | `--restore-test` (needs `--backup`) |
| Dashboard code (Maintenance card): repo updates / local changes | collector: GitHub API every 6 h, file hashes every 10 min | none (`install.sh` records the commit) |
| Dashboard code buttons: **Update dashboard**, **Check GitHub now** | `vpsdash-dashupdate` → `vpsdash-dashboard-update` (root, on request) | `--dashboard-update-button` |
| Push alerts to your phone | `vpsdash-alerts` (every minute) → ntfy | `--alerts`, see `extras/ntfy/README.md` |

Every source is optional. When a source isn't configured, its card says so.

## Assumed stack

Debian/Ubuntu, Docker Engine + Compose v2, stacks in `/opt/stacks/<name>` (works with Dockge),
Nginx Proxy Manager, Beszel hub + agent, Uptime Kuma v2, CrowdSec + firewall bouncer, Tailscale.
Admin UIs bind to `127.0.0.1` and are published on the tailnet with `tailscale serve`.

## Install

```bash
apt install python3 nftables python3-maxminddb      # do NOT enable nftables.service
git clone https://github.com/FugginOld-Homelab/vpsdashboard && cd vpsdashboard
./install.sh                    # options: --netaudit --backup --update-button --reboot-button --alerts --restore-test --heartbeat --dashboard-update-button
```

`install.sh` copies the stack to `/opt/stacks/vps-dashboard` (override with `STACK_DIR=`). It
installs the host scripts and units and starts everything. It never overwrites existing config.
Then:

1. **`/opt/stacks/vps-dashboard/.env`**: site name, Beszel/Kuma/CrowdSec/Plex/Jellyfin credentials,
   home IP and bandwidth cap. Keep it `chmod 600`. Apply with `docker compose up -d`.
2. **`/opt/stacks/vps-dashboard/services.json`**: the services table on the System tab (container
   name, image, exposure, URL, stack dir). Start from `dashboard/services.example.json`.
3. **`/etc/vpsdash/vpsdash.env`**: collector settings: home IP, home map marker (`lat,lon`),
   expected public ports, extra post-quantum targets.
4. Publish on the tailnet only:
   ```bash
   tailscale serve --bg --http=8095 http://127.0.0.1:8095
   tailscale serve --bg --https=8443 http://127.0.0.1:8095   # HTTPS, for installing as a phone app
   ```
5. Optional, with `--netaudit`: put the ports this server's tag may reach on each peer in
   `/etc/vpsdash-netaudit/expected.json`, and update it whenever a grant changes.
6. Optional, with `--backup`: fill in `/etc/vpsdash-backup/env` (restic repo + password).

### Update button (optional)

With `--update-button`, the Maintenance card shows **Install N updates** whenever apt has pending
updates. A click (after a confirm dialog) runs `apt-get update` and
`apt-get -y --with-new-pkgs upgrade` as root (noninteractive, keeps your config files) and never
reboots; the Reboot row tells you when one is needed. Docker, CrowdSec and Tailscale upgrades
restart those services, so the page and tailnet connections may drop for a minute.

How it stays unprivileged: the container's only writable mount is `/var/lib/vpsdash-actions`
(uid 65534). `POST /api/update` (needs the `X-Dashboard-Action: upgrade` header and same-origin
`Origin`/`Sec-Fetch-Site`, so other sites can't trigger it) creates `upgrade.request` there. The root
unit `vpsdash-upgrade.path` sees it and starts the fixed job `vpsdash-upgrade`, which ignores the file's
contents apart from the `Tailscale-User-Login` of whoever clicked. Status: `/var/lib/vpsdash-hoststatus/upgrade.json`,
full output: `/var/log/vpsdash-upgrade.log` (root only).

Only the logins in `ADMIN_LOGINS` can press it (see [Who can press the buttons](#who-can-press-the-buttons)).
Without `--update-button` the button stays hidden.

### Who can press the buttons

The dashboard has no password. Every action (`POST /api/update`, `/api/reboot`, `/api/dockwatch`,
`/api/dashupdate`) is refused with 403 unless the request's `Tailscale-User-Login` is listed in
`ADMIN_LOGINS` in `.env` (comma-separated). `tailscale serve` deletes any `Tailscale-User-Login` a
client sends and sets it from its own WhoIs, and only for devices owned by a user, so:

- tagged devices, `curl` on the server and SSH tunnels to `127.0.0.1:8095` can look but not act;
- an empty `ADMIN_LOGINS` means nobody can act (it fails closed). **After updating from an older
  version, add your login there and run `docker compose up -d`, or the buttons stay greyed out;**
- only a process on the server itself could forge the header, since the dashboard binds to
  `127.0.0.1`.

`GET /api/me` says who you are and whether you're an admin; the page greys the buttons out for
everyone else, with a tooltip saying why. Everyone the tailnet lets in can still read every card.

### Tailnet card (Tailscale API optional)

One read-only card (Traffic & network tab), top to bottom:

- **Network tree:** Internet, a card for each web visitor to the NPM sites (up to four: who,
  what is playing, rate) and the home relay, then this VPS, then one card per device. A solid line is direct or idle, dashed goes through a relay, dotted is
  offline or no grant. A busy device's line lights up and dots move along it: blue toward this VPS,
  green toward the device (no lines on phone widths; no dots with reduced motion). CPU and disk show for a device only if a Beszel system has its name
  (ignoring case); otherwise it shows traffic. A **US map** toggle swaps the tree for the map.
- **Machines table:** route, ping time, last 10 min of traffic, total since tailscaled started,
  node key, client version and owner. Devices in trouble come first (waiting for approval,
  unexpected port, key expired or under 14 days, offline; a sleeping phone or tablet is not trouble).
- **Panel:** click a tree card, table row or map marker for one device's details.
- **Policy file strip:** line count, last change, hash, the file and a diff for every change it
  notices (the last 20 versions are kept).

The Tailscale API adds every device on the tailnet, including ones this server has no grant to,
with owner or tags, client version and whether an update is available, approval state, exit node
and routes (including routes waiting for approval), plus the policy file. Without it the card shows
the peers the server sees itself, and the policy strip shows these setup steps:

1. Admin console → Settings → OAuth clients → **Generate**, with only **Devices: Core → Read** and
   **Policy File → Read**.
2. `install -d -m 700 /etc/vpsdash-tsapi && install -m 600 host/etc/tsapi.env.example /etc/vpsdash-tsapi/env`,
   then fill in the ID and secret.

The collector picks it up within a minute (`vpsdash-hoststatus --tsadmin` forces a run). The secret
stays in that root-only file; the container only sees the result. Everyone who can open the
dashboard can read the policy text (`/api/tspolicy`). The first run only records what exists; after
that, a new device, a removed device and a policy change go to the Activity timeline, and with
`--alerts` you get a push for a new device, a device waiting for approval, a policy change, and the
API check failing for 30 minutes. Node key expiry alerts (under 14 days, or expired) use this
device list when it's set up, otherwise the peers the server sees itself.

### Reboot button (optional)

With `--reboot-button`, a **Reboot now** button appears under the Maintenance card's Reboot/Kernel
rows, but only when a reboot is required or a newer kernel is installed. It works like the Update
button (`POST /api/reboot`, header `X-Dashboard-Action: reboot`, `reboot.request` →
`vpsdash-reboot.path`). The root job refuses when the machine has been up for less than 5 minutes
(so it can never loop) or while an update, apt job or backup is running. With `--alerts` your phone
gets a message before the reboot and another when the server is back. Test it with the path unit
stopped: a valid request really reboots.

### Push alerts (optional)

`--alerts` installs `vpsdash-alerts`, which runs every minute (as a systemd DynamicUser that may only
talk to localhost). It reads the dashboard's own `/api/live` and sends the same problems the page
banner shows to [ntfy](https://ntfy.sh): data sources down, firewall or CrowdSec bouncer problems,
unexpected public ports, tailnet grant drift, stopped key units, a failing post-quantum check,
failing containers, disk over 85 %, the bandwidth cap, Uptime Kuma monitors down or certificates
under 14 days, backup or restore-test problems, new commits in this repo, Tailscale node keys
expiring within 14 days, tailnet devices joining or waiting for approval, policy file changes, and
the dashboard itself being unreachable. One message per problem,
a reminder every 24 h, "Resolved" after two clean runs, at most 8 messages per run. SSH logins from
outside the tailnet alert immediately at top priority. Set it up with `extras/ntfy/README.md`
(private ntfy server reachable only over the tailnet), then put the token in
`/etc/vpsdash-alerts/env` and run the `--test` command shown there.

### Heartbeat: alerts when the whole VPS goes down (optional)

Push alerts run on the VPS, so they can't tell you the VPS itself is down. `--heartbeat` pings an
outside monitor every 2 minutes ([healthchecks.io](https://healthchecks.io), free tier, or a
self-hosted Healthchecks elsewhere); when the pings stop, it notifies you (email, Telegram, Signal,
ntfy.sh, ...). It sends `/fail` instead when the dashboard doesn't answer. Create a check with period
2 min and grace 5 min, put its ping URL in `/etc/vpsdash-heartbeat/env` as `HC_URL`, then
`systemctl start vpsdash-heartbeat` and watch the check turn green.

Each run also writes a 4 KB test file to disk and reads it back. If that fails, returns different data or takes
over 15 s, the check gets a failure ping with the reason, because a VPS can keep answering while its disk is broken.

### Container health

The collector inspects every container each minute. The services table shows each one's state,
Docker healthcheck, uptime and restarts in the last 24 h; containers missing from `services.json`
are added as "not in list". A container counts as a problem when it is restarting or restarted 3+
times in an hour, is dead, is unhealthy, or stopped on its own (OOM or an exit code other than
0/137/143) despite a restart policy. Problems show in the banner, on the timeline and as alerts.
Name throwaway test containers `zz-test-*`; the timeline ignores them.

### Dockwatch Check now (optional)

If you run [Dockwatch](https://github.com/FugginOld-Homelab/dockwatch), the Dockwatch card can start a scan.
Give Dockwatch `--http-api-update --http-api-periodic-polls` (without the second flag the API
turns the schedule off), a token in `DOCKWATCH_HTTP_API_TOKEN`, and publish its port 8080 on
`127.0.0.1:8097`. Put the same token in the dashboard's `.env` as `DOCKWATCH_API_TOKEN`. A scan
updates anything stale, exactly like the scheduled run.

Containers labelled `com.centurylinklabs.dockwatch.monitor-only: "true"` are checked but never
updated by Dockwatch. A newer image for one shows as **Update waiting** on the card (and one
low-priority push), until you update that stack by hand, for example with Dockge's Update button.
Worth doing for the reverse proxy, which every public site depends on.

### Restore test (optional)

`--restore-test` runs `vpsdash-restore-test` on the 1st of each month at 04:30 (server time). It restores
from the newest snapshot into a private temp dir, which is deleted afterwards: the backup's staging
folder (database copies), the paths in `RESTORE_TEST_PATHS` (backup env) and 25 random files,
with `restic restore --verify`. Each SQLite copy must pass `PRAGMA integrity_check` and the Uptime
Kuma dump must be complete. The result shows on the Backups card and the timeline, and alerts when it
fails or is over 40 days old. Run it now: `systemctl start vpsdash-restore-test`.

### Dashboard code check

`install.sh` records the commit you installed from (`vpsdash-dashboard-synced`, file
`/etc/vpsdash/sync.json`, which also holds a hash of every installed file). The Maintenance card then
shows newer commits on GitHub (checked every 6 h, unauthenticated API) and installed files you have
changed since. For a fork, run `vpsdash-dashboard-synced <commit> --repo you/yourfork`.

### Updating

Keep the checkout you installed from: `install.sh` writes its path (`REPO_DIR`) to
`/etc/vpsdash/vpsdash.env`. To bring in new commits, run as root:

```bash
vpsdash-dashboard-update            # shows the new commits, asks, then updates (--check: only show)
```

It fetches `origin/main` and 3-way merges every file that changed since the recorded commit into the
installed copy, so your own edits to `server.py`, `index.html` or the host scripts stay. If a file
changed both in the repo and on your server, nothing is changed and the merged copies (with
`<<<<<<<` marks) go to `/var/lib/vpsdash-update/`; fix the installed file by hand, then run
`vpsdash-dashboard-synced <commit>`. If the commits came from your own server (you ported them),
`--keep-local` keeps the installed version of the conflicting files. Replaced files are saved in
`/var/lib/vpsdash-update/` and put back if the dashboard isn't healthy within 90 s. New optional
units are copied but not enabled, and config (`.env`, `services.json`, `/etc/vpsdash*`) and the host
firewall are never touched. Running `install.sh` again also works, but it overwrites local edits.

Pending features listed under "Not in repo yet" (`vpsdash-dashboard-synced <commit> --pending "…"`)
are asked about after each update, and each one has an **In repo now** button when the buttons below
are installed.

**Buttons (optional).** With `--dashboard-update-button`, the Dashboard code section gets **Update
dashboard (N commits)** when GitHub has newer commits, **Check GitHub now**, and after a conflict
**Keep this server's version and update the rest**. Same pattern as the Update button: the page
asks the backend to drop a request in `/var/lib/vpsdash-actions`, and the root unit
`vpsdash-dashupdate.path` runs `vpsdash-dashboard-update --yes`. Status in
`/var/lib/vpsdash-hoststatus/dashupdate.json`, full output in `/var/log/vpsdash-dashupdate.log`.
Only `ADMIN_LOGINS` can press it, and it runs whatever is on your repo's `main` as root, so only use
it with a repo you control.

### Host firewall (optional, careful)

The **Public exposure** card reads the `inet hostfw` table. `host/etc/nftables-hostfw.nft` +
`host/systemd/hostfw.service` are the firewall this was built with. Its input policy is drop and
it allows 22/80/443 and UDP 41641 from the internet and everything from `tailscale0`, `lo` and
Docker bridges. It is **not** installed automatically. Before loading it on a remote box, arm a
rollback:

```bash
systemd-run --on-active=180 nft delete table inet hostfw
install -m 644 host/etc/nftables-hostfw.nft /etc/ && install -m 644 host/systemd/hostfw.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now hostfw
```

Never enable `nftables.service`: the stock `/etc/nftables.conf` starts with `flush ruleset` and
would wipe the Docker, Tailscale and CrowdSec rules.

### Post-quantum check (optional)

The collector runs `/usr/local/lib/pqcheck/pqcheck`
([serversathome/pqcheck](https://github.com/serversathome/pqcheck), built from reviewed source)
as uid 65534. It checks sshd, every NPM `server_name` and `PQ_EXTRA_TARGETS`. It runs weekly, and
again when NPM's image, `openssh-server` or `tailscale` changes. Without the binary the card just
reports that it is missing.

## Layout

```
dashboard/            -> /opt/stacks/vps-dashboard
  compose.yaml, .env.example, services.example.json
  app/server.py       backend (stdlib only)
  app/static/         index.html (whole UI), PWA manifest + icons, world map
host/
  sbin/               vpsdash-hoststatus, -netaudit, -backup, -upgrade, -reboot, -alerts,
                      -restore-test, -dashboard-synced, -dashboard-update, -dashupdate
  systemd/            their units/timers/paths, tsacct.service, hostfw.service
  etc/                nftables-tsacct.nft (counters only), nftables-hostfw.nft, config examples
                      (tsapi.env.example: Tailscale API for the Tailnet card)
extras/ntfy/          private ntfy server for push alerts
install.sh
```

## Notes

- Adding a card: give it a `data-card` id and add it to `DEFAULT_LAYOUT`/`SPAN` in `index.html`.
- The container's static files come from a fixed allow-list in `server.py`, so new static files
  need an entry there.
- Uptime Kuma checks (UA `Uptime-Kuma/`) are left out of the traffic counts.
- Proxied Plex sessions report the proxy's tailnet address, so the internet clients card matches
  public clients to sessions by device ID in request URLs, or by timing.
- Headless test: run a throwaway `louislam/uptime-kuma:2` container, which ships Chromium and
  `playwright-core`.
