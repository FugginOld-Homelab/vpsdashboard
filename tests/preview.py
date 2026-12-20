"""Serve the dashboard page with made-up data, to check it in a browser without a VPS.

python -I tests/preview.py [--port 8766] [--without tailscale|admin|beszel]... [--theme dark|light] [--click CSS_SELECTOR]
"""
import argparse, json, os, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dashboard", "app", "static")
NAME = "my-vps"
TYPES = {".json": "application/json", ".webmanifest": "application/manifest+json", ".svg": "image/svg+xml", ".png": "image/png"}
XSS = "<img src=x onerror=alert(1)>"   # a device name that must render as text
# name, ip, os, path, latency ms, public IP, (lat, lon, place), rx, tx
DEVICES = [
    ("desktop", "100.64.0.2", "windows", "direct", 3, "203.0.113.10", (41.9, -87.6, "Chicago, IL"), 4e9, 9e9),
    ("homelab", "100.64.0.3", "linux", "direct", 4, "203.0.113.10", (41.9, -87.6, "Chicago, IL"), 3e10, 8e10),
    ("macbook", "100.64.0.5", "macOS", "direct", 5, "203.0.113.10", (41.9, -87.6, "Chicago, IL"), 7e8, 2e9),
    ("nas", "100.64.0.4", "linux", "direct", 5, "203.0.113.10", (41.9, -87.6, "Chicago, IL"), 2e10, 1e9),
    ("phone", "100.64.0.6", "iOS", "derp", 46, "198.51.100.20", (39.7, -105.0, "Denver, CO"), 2e8, 9e8),
    ("work-laptop", "100.64.0.7", "windows", "peer-relay", 75, "198.51.100.30", (47.6, -122.3, "Seattle, WA"), 5e8, 6e8),
    ("garage-pi", "100.64.0.8", "linux", "offline", None, None, None, 1e8, 5e7),
    ("family-ipad", "100.64.0.9", "iOS", None, None, None, None, 0, 0),   # no grant: admin knows it, this VPS has no peer
    (XSS, "100.64.0.10", "linux", "direct", 9, "198.51.100.40", (33.7, -84.4, "Atlanta, GA"), 3e7, 4e7),
]
SELF_IP = "100.64.0.1"


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def peer(now, name, ip, osname, path, pub, rx, tx):
    """The shape of server.py's _ts_peer."""
    online = path != "offline"
    path = path if online else None
    return {"name": name, "host": name, "ip": ip, "os": osname, "online": online,
            "conn": {"direct": "direct", "peer-relay": "peer relay", "derp": "relay nyc", None: "idle"}[path], "rx": int(rx), "tx": int(tx),
            "endpoint": f"{pub}:41641" if path == "direct" else None, "relay": "nyc", "path": path,
            "peerRelay": "203.0.113.10:40000" if path == "peer-relay" else None,
            "lastHandshake": iso(now - 40) if online else None, "lastSeen": None if online else iso(now - 3 * 3600),
            "exitNode": False, "keyExpiry": iso(now + 7.5 * 86400) if name == "work-laptop" else None, "expired": False, "tags": []}


def tailscale(now):
    peers = [peer(now, n, ip, o, path, pub, rx, tx) for n, ip, o, path, _, pub, _, rx, tx in DEVICES if path]
    peers.sort(key=lambda p: (not p["online"], p["name"].lower()))
    me = {**peer(now, NAME, SELF_IP, "linux", None, None, 0, 0), "lastHandshake": None}
    return {"ok": True, "state": "Running", "tailnet": "example.ts.net", "magicDNS": True, "self": me, "peers": peers}


def rates(now):
    return {ip: [[round(now - 5 * (59 - i), 1), (n + 1) * (2000 + i % 7 * 900), (n + 1) * (5000 + i % 5 * 1500)] for i in range(60)]
            for n, (_, ip, _, path, *_) in enumerate(DEVICES) if path not in (None, "offline")}


def internet(now):
    def client(ip, name, app, rate, sessions, loc, domain):
        return {"ip": ip, "home": False, "requests": 42, "bytes": rate * 300, "lastSeen": now - 15, "rateOut": rate,
                "rateSource": "stream bitrate" if sessions else "NPM log", "name": name, "client": app,
                "sites": [{"domain": domain, "upstream": "100.64.0.3", "requests": 42, "bytes": rate * 300, "last": now - 15}],
                "sessions": sessions, "loc": [*loc, "US"], "org": "Example ISP"}
    stream = {"server": "Jellyfin", "title": "Sample Movie", "state": "playing", "kbps": 8000, "method": "direct play",
              "quality": "1080p", "user": "sample", "guessed": False}
    return {"ok": True, "window": 600, "more": 0, "clients": [
        client("198.51.100.77", "Living room TV", "Jellyfin", 1000000, [stream], (30.3, -97.7, "Austin, TX"), "jellyfin.example.com"),
        client("203.0.113.88", "Firefox on Linux", "", 12000, [], (42.4, -71.1, "Boston, MA"), "files.example.com")]}


def ts_admin(now):
    """The shape of vpsdash-hoststatus's collect_tsadmin."""
    devices = []
    for name, ip, osname, path in [(NAME, SELF_IP, "linux", "direct")] + [d[:4] for d in DEVICES]:
        online = path != "offline"
        devices.append({"id": "n" + ip.rsplit(".", 1)[1], "name": name, "host": name, "ip": ip, "os": osname,
                        "user": "sample@example.com", "tags": [], "version": "1.90.1", "updateAvailable": name == "homelab",
                        "created": iso(now - 200 * 86400), "lastSeen": iso(now - (30 if online else 3 * 3600)), "connected": online,
                        "authorized": True, "keyExpiryDisabled": name != "work-laptop",
                        "expires": iso(now + 7.5 * 86400) if name == "work-laptop" else None, "external": False,
                        "blocksIncoming": False, "exitNode": False, "routes": [], "routesPending": []})
    change = {"t": now - 2 * 86400, "hash": "bbbbbbbbbbbb", "first": False, "added": 1, "removed": 1}
    first = {"t": now - 30 * 86400, "hash": "aaaaaaaaaaaa", "first": True, "added": 0, "removed": 0}
    return {"configured": True, "ok": True, "checkedAt": now - 120, "scopes": "devices:core:read policy_file:read", "devices": devices,
            "policy": {"ok": True, "hash": change["hash"], "lines": 6, "changedAt": change["t"], "firstSeen": first["t"], "versions": [change, first]},
            "events": [{"t": change["t"], "kind": "policy", "name": "policy file", "detail": "+1 / -1 lines", "hash": change["hash"]}]}


def tspolicy(now):
    p = ts_admin(now)["policy"]
    text = '{\n  "grants": [\n    {"src": ["autogroup:member"], "dst": ["tag:vps"], "ip": ["tcp:22", "tcp:443"]},\n  ],\n  "tagOwners": {"tag:vps": ["autogroup:admin"]},\n}'
    diff = ["@@ -2,3 +2,3 @@", '   "grants": [', '-    {"src": ["autogroup:member"], "dst": ["tag:vps"], "ip": ["tcp:22"]},',
            '+    {"src": ["autogroup:member"], "dst": ["tag:vps"], "ip": ["tcp:22", "tcp:443"]},', "   ],"]
    change, first = p["versions"]
    return {"current": {"t": change["t"], "hash": change["hash"], "text": text}, "versions": [{**change, "diff": diff}, {**first, "diff": []}]}


def host(now, without):
    online = [d for d in DEVICES if d[3] not in (None, "offline")]
    lat = {d[1]: {"ms": d[4], "via": "DERP(nyc)" if d[3] == "derp" else d[3], "at": round(now - 30),
                  "hist": [[round(now - 60 * (10 - i)), d[4] + i % 3] for i in range(10)]} for d in online}
    geo = {"self": {"lat": 39.0, "lon": -77.5, "place": "Ashburn, VA", "cc": "US"}, "home": {"lat": 41.9, "lon": -87.6},
           "peers": {d[1]: {"lat": d[6][0], "lon": d[6][1], "place": d[6][2], "cc": "US", "home": d[5] == "203.0.113.10",
                            "ip": d[5], "src": "direct", "at": round(now)} for d in online}}
    nas = [{"proto": "tcp", "port": 8000, "side": "c", "rx": 2000000000, "tx": 90000000, "rxRate": 52000, "txRate": 3000}]

    def audit(name, ip, expected, unexpected):
        return {"name": name, "ip": ip, "online": True, "expected": expected, "unexpected": unexpected, "expectedDown": [],
                "reachable": [{"port": p, "state": "open", "peerapi": False} for p in expected + unexpected]}

    return {"ok": True, "ageSec": 12,
            "tsAdmin": {"configured": False, "error": "sample: admin API off"} if "admin" in without else ts_admin(now),
            "netaudit": {"ok": True, "finishedAt": now - 3600, "ageSec": 3600, "durationSec": 41, "scanned": 2, "drift": 1,
                         "peers": [audit("homelab", "100.64.0.3", [22, 443], []), audit("nas", "100.64.0.4", [22], [8080])]},
            "tailnet": {"ok": True, "collectedAt": iso(now - 12), "accounting": True, "sampleSec": 60,
                        "services": {"100.64.0.4": nas}, "other": {}, "latency": lat, "geo": geo}}


def beszel(now):
    def system(i, name, cpu, disk):
        hist = [{"t": iso(now - 60 * (29 - n)), "cpu": cpu + n % 4, "m": 8, "mu": 3, "mp": 37.5, "d": 100, "du": disk, "dp": disk} for n in range(30)]
        return {"id": f"s{i}", "name": name, "status": "up", "info": {"h": name, "k": "6.12.0", "u": 900000, "cpu": cpu, "la": [0.2, 0.3, 0.3]},
                "updated": iso(now - 20), "history": hist, "containers": [], "containersAt": None}
    return {"ok": True, "systems": [system(1, NAME, 7, 31), system(2, "homelab", 22, 54), system(3, "nas", 4, 90)]}


def api(path, without):
    now = time.time()
    off = {"ok": False, "error": "sample"}
    ts = off if "tailscale" in without else tailscale(now)
    tailnet = {"ok": True, "at": now, "interval": 5, "rates": rates(now)}
    if path == "/api/live":
        return {"at": now, "beszel": off if "beszel" in without else beszel(now), "tailscale": ts, "tailnet": tailnet,
                "internet": internet(now), "host": host(now, without),
                **{k: off for k in ("kuma", "traffic", "crowdsec", "backup", "longHistory", "bandwidth", "plex", "jellyfin")}}
    if path == "/api/tailnet":
        return {**tailnet, "tailscale": ts, "internet": internet(now)}
    if path == "/api/tspolicy":
        return tspolicy(now)
    if path == "/api/me":
        return {"login": "sample@example.com", "name": "Sample", "admin": True, "adminsSet": True}
    if path in ("/api/timeline", "/api/geo"):
        return off
    return None


class Handler(BaseHTTPRequestHandler):
    def _send(self, body, ctype="text/html; charset=utf-8", code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        args = self.server.args
        if (data := api(path, args.without)) is not None:
            return self._send(json.dumps(data).encode(), "application/json")
        if path == "/phone":
            return self._send(b'<!doctype html><body style="margin:0"><iframe src="/#traffic" style="width:390px;height:2400px;border:0"></iframe>')
        name = "index.html" if path == "/" else path[1:]
        if name not in os.listdir(STATIC):   # allow-list: no path from the request reaches open()
            return self._send(b"not found", "text/plain", 404)
        with open(os.path.join(STATIC, name), "rb") as f:
            body = f.read()
        body = body.replace(b"__SITE_NAME__", NAME.encode())
        if name == "index.html":
            body = body.replace(b"/*SITE_CONFIG*/{}", json.dumps({"name": NAME, "services": []}).encode(), 1)
            inject = ""
            if args.theme:
                inject += f"localStorage.setItem('theme',{json.dumps(args.theme)});"
            if args.click:   # dispatchEvent, not .click(): SVG elements have no click()
                sel = json.dumps(args.click).replace("<", "\\u003c")
                inject += f"addEventListener('load',()=>setTimeout(()=>document.querySelector({sel})?.dispatchEvent(new MouseEvent('click',{{bubbles:true}})),3000));"
            if inject:
                body = body.replace(b"<script>", f"<script>{inject}</script>\n<script>".encode(), 1)
        self._send(body, TYPES.get(os.path.splitext(name)[1], "text/html; charset=utf-8"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--without", action="append", default=[], choices=["tailscale", "admin", "beszel"])
    ap.add_argument("--theme", choices=["dark", "light"])
    ap.add_argument("--click", metavar="CSS_SELECTOR")
    server = ThreadingHTTPServer(("127.0.0.1", (args := ap.parse_args()).port), Handler)
    server.args = args
    print(f"http://127.0.0.1:{args.port}/#traffic", flush=True)
    server.serve_forever()
