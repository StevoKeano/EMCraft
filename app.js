// app.js — Value Entry Monitor for ticker_monitor.html
// Live prices: tries same-origin /prices proxy, then a public CORS proxy.
// Color logic: green = best entry, yellow = better, red = buy-now, gray = above.

const TICKERS = [
  // th: [bestEntry, betterEntry, buyNow]  (price <= best = green, etc.)
  { sym: "XOM", co: "Exxon Mobil", th: [95, 110, 125] },
  { sym: "HD",  co: "Home Depot",  th: [300, 340, 380] },
  { sym: "VZ",  co: "Verizon",     th: [38, 42, 46] },
  { sym: "MO",  co: "Altria",      th: [40, 45, 50] },
  { sym: "PFE", co: "Pfizer",      th: [24, 27, 30] },
  { sym: "KMI",   co: "Kinder Morgan",             th: [27, 31, 34] },
  { sym: "TSLA",  co: "Tesla",                     th: [340, 385, 425] },
  { sym: "WMB",   co: "Williams Cos.",             th: [58, 66, 72] },
  { sym: "VWEAX", co: "Vanguard Wellington (NAV)", th: [4.55, 4.80, 5.30] },
];

const grid = document.getElementById("grid");
const statusEl = document.getElementById("status");

function zoneClass(price, th) {
  const [best, better, buyNow] = th;
  if (price <= best) return "green";
  if (price <= better) return "yellow";
  if (price <= buyNow) return "red";
  return "over";
}
function zoneLabel(cls) {
  return { green: "Best entry", yellow: "Better entry",
           red: "Buy-now level", over: "Above buy-now" }[cls];
}
function fmt(n) {
  return (typeof n === "number" && isFinite(n)) ? n.toFixed(2) : "—";
}

function buildCard(t) {
  const card = document.createElement("div");
  card.className = "card over";
  card.dataset.sym = t.sym;
  card.innerHTML = `
    <div class="ticker"><span>${t.sym}</span><span class="zone"></span></div>
    <div class="co">${t.co}</div>
    <div class="price">—</div>
    <div class="th">Best ≤ ${t.th[0]} · Better ≤ ${t.th[1]} · Buy ≤ ${t.th[2]}</div>
    <div class="entry">
      <input type="number" step="0.01" placeholder="Enter price" />
      <button type="button">Set</button>
    </div>`;
  const input = card.querySelector("input");
  const btn = card.querySelector("button");
  btn.addEventListener("click", () => {
    const v = parseFloat(input.value);
    if (isFinite(v)) applyPrice(t, v, "manual");
  });
  grid.appendChild(card);
  return card;
}

function applyPrice(t, price, source) {
  const card = grid.querySelector(`.card[data-sym="${t.sym}"]`);
  if (!card) return;
  const cls = zoneClass(price, t.th);
  card.className = "card " + cls;
  card.querySelector(".price").textContent = "$" + fmt(price);
  card.querySelector(".zone").textContent = zoneLabel(cls);
  card.dataset.source = source;
}

// ---- Source 1: same-origin proxy (works on 8091) ----
async function viaLocalProxy(syms) {
  const r = await fetch(`/prices?symbols=${encodeURIComponent(syms)}`, { cache: "no-store" });
  if (!r.ok) throw new Error("proxy " + r.status);
  return await r.json();
}

// ---- Source 2: public CORS proxy wrapping Yahoo (works from any origin) ----
async function viaPublicProxy(sym) {
  const yahoo = `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(sym)}?interval=1d&range=1d`;
  const url = `https://api.allorigins.win/raw?url=${encodeURIComponent(yahoo)}`;
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) throw new Error("public " + r.status);
  const j = await r.json();
  const p = j?.chart?.result?.[0]?.meta?.regularMarketPrice;
  if (!isFinite(p)) throw new Error("no price");
  return p;
}

async function refreshAll() {
  let ok = 0, mode = "";
  const syms = TICKERS.map(t => t.sym).join(",");
  // Try local proxy first.
  try {
    const data = await viaLocalProxy(syms);
    for (const t of TICKERS) {
      const e = data[t.sym];
      if (e && e.price != null) { applyPrice(t, e.price, e.src); ok++; }
    }
    mode = "local proxy";
  } catch (err) {
    // Fall back to public CORS proxy, one ticker at a time.
    for (const t of TICKERS) {
      try { const p = await viaPublicProxy(t.sym); applyPrice(t, p, "yahoo"); ok++; }
      catch (e) { /* leave manual */ }
    }
    mode = "public proxy";
  }
  const now = new Date().toLocaleTimeString();
  if (ok === 0) {
    statusEl.textContent = `Live prices unavailable. Using manual entry. Last attempt ${now}.`;
  } else {
    statusEl.textContent = `Updated ${ok}/${TICKERS.length} tickers via ${mode} at ${now}. Auto-refresh in 60s.`;
  }
}

// ---- Init ----
TICKERS.forEach(buildCard);
refreshAll();
setInterval(refreshAll, 60000);
