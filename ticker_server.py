#!/usr/bin/env python3
"""Serves ticker_monitor.html + static files and proxies live prices
server-side to avoid browser CORS errors.

Robustness (in order of attempt):
  1. Nasdaq quote API  (no key, real-time, reachable from this box)
  2. Yahoo direct      (fast, but often 429-rate-limited)
  3. Stooq             (fallback)
Plus a last-good cache: if ALL live sources fail, return the most recent
good price (src="cache") instead of null, so the page never goes blank.

Run:  python3 ticker_server.py 8090
Open: http://192.168.137.252:8090/ticker_monitor.html
"""
import sys
import json
import time
import urllib.request
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8090
UA = {
    "User-Agent": ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}
TIMEOUT = 10  # hard per-source timeout (seconds)
DEFAULT_SYMS = ["XOM", "HD", "VZ", "MO", "PFE",
                "KMI", "WMB", "TSLA", "VWEAX"]

CACHE = {}  # sym -> (price, unix_ts)


def _get(url, extra=None):
    headers = dict(UA)
    if extra:
        headers.update(extra)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read().decode("utf-8", "replace")


def fetch_nasdaq(sym):
    """No-key real-time quote. Returns float price or raises."""
    url = (f"https://api.nasdaq.com/api/quote/{urllib.parse.quote(sym)}"
           f"/info?assetclass=stocks")
    j = json.loads(_get(url, extra={"Referer": "https://www.nasdaq.com/"}))
    price = j["data"]["primaryData"]["lastSalePrice"]
    return float(str(price).replace("$", "").replace(",", ""))


def fetch_yahoo(sym):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/"
           f"{urllib.parse.quote(sym)}?interval=1d&range=1d")
    j = json.loads(_get(url))
    p = j["chart"]["result"][0]["meta"].get("regularMarketPrice")
    if p is None:
        raise ValueError("no price")
    return float(p)


def fetch_stooq(sym):
    url = f"https://stooq.com/q/l/?s={urllib.parse.quote(sym.lower())}&f=sd2t2c&h&e=csv"
    txt = _get(url)
    lines = txt.strip().splitlines()
    if len(lines) < 2:
        raise ValueError("empty")
    return float(lines[1].split(",")[2])


def fetch_yahoo_proxy(sym):
    """Yahoo chart API through allorigins.win (different egress IP, so it
    survives local Yahoo 429 rate-limits). Also quotes mutual funds
    (e.g. VWEAX) via their once-daily NAV. Tries /raw then /get."""
    yahoo = (f"https://query1.finance.yahoo.com/v8/finance/chart/"
             f"{urllib.parse.quote(sym)}?interval=1d&range=1d")
    e = urllib.parse.quote(yahoo, safe="")
    modes = (("raw", lambda txt: json.loads(txt)),
             ("get", lambda txt: json.loads(json.loads(txt)["contents"])))
    last = None
    for mode, parse in modes:
        try:
            url = f"https://api.allorigins.win/{mode}?url={e}"
            headers = dict(UA)
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=20) as r:
                j = parse(r.read().decode("utf-8", "replace"))
            p = j["chart"]["result"][0]["meta"].get("regularMarketPrice")
            if p is None:
                raise ValueError("no price")
            return float(p)
        except Exception as exc:
            last = exc
            continue
    raise last


def get_price(sym):
    """Try each source; cache the first good price. Return dict."""
    for name, fn in (("nasdaq", fetch_nasdaq),
                     ("yahoo", fetch_yahoo),
                     ("yahoo-proxy", fetch_yahoo_proxy),
                     ("stooq", fetch_stooq)):
        try:
            p = fn(sym)
            CACHE[sym] = (p, time.time())
            return {"price": p, "src": name, "ts": time.time()}
        except Exception:
            continue
    if sym in CACHE:
        p, ts = CACHE[sym]
        return {"price": p, "src": "cache", "ts": ts}
    return {"price": None, "src": "none", "ts": None}


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/prices":
            qs = urllib.parse.parse_qs(parsed.query)
            syms = [s.strip() for part in qs.get("symbols", [])
                    for s in part.split(",") if s.strip()]
            if not syms:
                syms = DEFAULT_SYMS
            with ThreadPoolExecutor(max_workers=len(syms)) as ex:
                results = list(ex.map(get_price, syms))
            out = dict(zip(syms, results))
            body = json.dumps(out).encode("utf-8")
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except BrokenPipeError:
                pass  # client (browser refresh) went away mid-response
            return
        # otherwise serve static files from the workspace
        return SimpleHTTPRequestHandler.do_GET(self)


if __name__ == "__main__":
    for s in DEFAULT_SYMS:
        for fn in (fetch_nasdaq, fetch_yahoo, fetch_yahoo_proxy):
            try:
                CACHE[s] = (fn(s), time.time())
                break
            except Exception:
                continue
    warmed = {s: CACHE[s][0] for s in DEFAULT_SYMS if s in CACHE}
    print(f"Serving on 0.0.0.0:{PORT}  ->  "
          f"http://192.168.137.252:{PORT}/ticker_monitor.html")
    print(f"Cache warm-up: {warmed if warmed else 'NO live prices at startup'}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
