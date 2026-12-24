const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

function toIstDate(unixSec) {
  // Shift UTC epoch by +05:30 to extract IST YYYY-MM-DD
  const d = new Date((unixSec + 19800) * 1000);
  return d.toISOString().slice(0, 10);
}

export async function fetchChart(ticker, range = "2y", hostIdx = 0) {
  const hosts = ["query2.finance.yahoo.com", "query1.finance.yahoo.com"];
  for (let attempt = 0; attempt < 2; attempt++) {
    const host = hosts[(hostIdx + attempt) % 2];
    const url = `https://${host}/v8/finance/chart/${encodeURIComponent(ticker)}?range=${range}&interval=1d&events=div%2Csplits`;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 7000);
    try {
      const res = await fetch(url, { headers: { "User-Agent": UA }, signal: ctrl.signal });
      clearTimeout(timer);
      if (!res.ok) continue;
      const json = await res.json();
      const result = json?.chart?.result?.[0];
      if (!result?.timestamp?.length) return null;
      const ts = result.timestamp;
      const q = result.indicators?.quote?.[0];
      const adj = result.indicators?.adjclose?.[0]?.adjclose;
      const byDate = new Map();
      for (let i = 0; i < ts.length; i++) {
        const c = q.close?.[i];
        const h = q.high?.[i];
        const l = q.low?.[i];
        const o = q.open?.[i];
        const v = q.volume?.[i] ?? 0;
        if (c == null || h == null || l == null || c <= 0) continue;
        const ac = adj?.[i];
        const ratio = ac != null && ac > 0 ? ac / c : 1;
        byDate.set(toIstDate(ts[i]), {
          date: toIstDate(ts[i]),
          open: (o ?? c) * ratio,
          high: h * ratio,
          low: l * ratio,
          close: c * ratio,
          volume: v,
        });
      }
      const bars = Array.from(byDate.values()).sort((a, b) => a.date.localeCompare(b.date));
      return bars.length ? bars : null;
    } catch {
      clearTimeout(timer);
    }
  }
  return null;
}

export async function fetchAllMarketData(universe, concurrency = 12) {
  const niftyBars = await fetchChart("^NSEI", "2y", 0);
  if (!niftyBars || niftyBars.length < 205) {
    throw new Error("Failed to fetch Nifty 50 (^NSEI) data from Yahoo Finance");
  }
  const map = new Map();
  let idx = 0;
  async function worker() {
    while (idx < universe.length) {
      const i = idx++;
      const item = universe[i];
      const bars = await fetchChart(item.tk, "2y", i);
      if (bars && bars.length > 0) map.set(item.sym, bars);
    }
  }
  await Promise.all(Array.from({ length: Math.min(concurrency, universe.length) }, worker));
  return { niftyBars, stockBars: map };
}
