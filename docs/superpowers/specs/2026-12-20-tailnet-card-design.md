# Merged Tailnet card

Date: 2026-12-20. Status: approved.

## Intent

Three cards on the Traffic & network tab (Tailnet map, Tailscale peers, Tailnet devices &
policy) describe the same devices three ways. Replace them with one card in the layout of
Bield's network view: a network tree, a machines table under it, and a slide-out panel for
one machine.

Mockup (option A): https://claude.ai/artifact/4k3GYwDDkSaYrecP7mg73S

## Goals

- One card, one list of devices, one place to look for a device's details.
- Trouble is visible without clicking.
- Everything the three cards show today is still reachable, except what is listed under
  "Removed on purpose".

## Non-goals

- No new collection. `server.py`, the collector and the API stay as they are.
- The grant audit, Traffic path and Activity cards do not change.
- No actions on devices. The card stays read-only.

## Anti-goals

- The card going blank because one source is missing (admin API not set up, Beszel down,
  Tailscale socket not mounted).
- Showing CPU or disk for a machine that does not report it.

## Approaches

| | What | Trade-off |
| --- | --- | --- |
| **A, picked** | Network tree, machines table, slide-out panel | Closest to Bield; tallest; devices appear twice |
| B | Network tree with a permanent side panel | No side-by-side comparison |
| C | One table with route lines | Densest; loses the map |

## The card

It keeps the id `tailnet` and full width, so a saved layout keeps its position. The `peers`
and `tsadmin` cards are deleted; saved layouts already skip unknown ids.

Top to bottom:

1. **Header.** Title, counts (devices, connected, needing attention), key expiry summary,
   admin API check time. Toggles: Devices / US map, Live rate / Since start.
2. **Network tree** (Devices view), or the existing **US map** (US map view).
3. **Machines table.**
4. **Policy file strip.**

### Device list

The union of Tailscale peers and admin API devices, matched on the Tailscale IPv4 address.
A device only the admin API knows is **no grant**. Without the admin API, the list is the
peers alone, with no owner, client version or "no grant" entries.

### Network tree

- Top: **Internet** (count of web visitors to the NPM sites) and **Home relay** (this
  server's DERP region).
- Middle: **this VPS**: name, uptime, Tailscale IP, CPU, memory, disk, total traffic, load.
- Below: one card per device, nearest first by ping time. No ping time sorts after those
  with one, then no grant, then offline.
- Connector line: solid = direct, dashed = relay (peer relay or DERP), dotted = offline or
  no grant. A connected device with no recent traffic has no current path: solid line,
  labelled "idle". The label gives the path and ping time.
- A device card shows name, OS, IP, or its worst warning in place of OS and IP. Under that:
  CPU and disk if a Beszel system has the same name (ignoring case), else traffic.
- All devices are shown. Narrow screens use fewer columns; on a phone the lines go and the
  route is written on the card.

### Machines table

- Columns: Machine, Route, RTT, Last 10 min (traffic sparkline), Since start, Node key,
  Client, Owner. Phones show fewer.
- Trouble first: needs approval, unexpected port, expired key, key expiring within 14 days,
  offline; then by ping time.
- Offline phones and tablets (iOS, Android) are not trouble: they sleep. They are shown
  muted rather than red.

### Slide-out panel

A native `<dialog>` docked to the right (full width on a phone). Opened from a tree card, a
table row or a US map marker, by mouse or keyboard; closed by the button, Esc or a click
outside. It keeps updating while open without jumping its scroll position.

Contents:

- **A device:** what the map's side panel shows today (rates, 10 min chart, path, handshake,
  node key, location, latency, totals, ports the VPS may reach, traffic by service), plus
  from the admin API: owner or tags, client version and update, approval, routes and
  pending routes, exit node, shields up, shared in, date added.
- **This VPS:** today's all-peers-combined view.
- **Internet:** the list of visitors, each opening today's visitor detail.

### Policy file strip

Line count, last change and hash. "View file" and "Changes" expand in place as they do now.
When the admin API is not set up, the strip carries today's setup instructions. When the
last check failed, it says so and how old the data is.

## Removed on purpose

- The circular map and its dots. (Dots along the tree connectors were added later; see below.)
- Separate on-map icons for web visitors in the Devices view (they are in the panel; the US
  map still draws them).

## Files

- `dashboard/app/static/index.html`
- `README.md`: the feature table and the devices & policy section.

## Verification

- The merge-and-sort logic (device union, "no grant", warning rank, order) is a pure
  function with a small assert-based check, shown to fail when the logic is broken.
- A local preview fed sample `/api/live` data, checked at desktop and phone widths, in dark
  and light, including: no admin API, no Beszel, no Tailscale.
- On the VPS, running `dev`, before anything goes to `main`.

## Left to the builder

How the connector lines are drawn, the column counts and breakpoints, and the wording of
the warnings.

## Added after first use: moving dots

Live traffic on the Devices view, asked for once the card ran on real data. Blue dots move up to
this VPS (received), green down to the device (sent), along the whole path: hub, trunk, bus, drop.
More traffic means more and faster dots; an idle or offline link has none; rates are the 5 s live
ones in both label modes. No dots where the lines are hidden (phone width) or with reduced motion.

The path also lights up: a translucent band in the colour of the larger direction, wider when
faster, with the busiest device on top of the shared stretch. It stays with reduced motion.

Approaches: whole path (picked; reads as traffic between two machines, dots overlap on the shared
trunk) or only the drop above each card (unambiguous, but little to see).

## Added after first use: visitor cards

A stream through NPM only raised the count on the Internet card, which reads as not connected.
Each web visitor now has a card in the top row, between Internet and Home relay: device name,
what is playing, server and state, and rate. It has its own line to this VPS, lit with green dots
while the rate is above zero. Up to four cards, streams first, never likely bots; all visitors
stay listed in the Internet panel. On phone widths the cards stack and the lines go.

Approaches: a card per visitor (picked) or names inside the Internet card (no connections).
