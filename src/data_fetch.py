"""
Live NSE OHLCV fetcher for Nifty 300 + Nifty 50 (^NSEI) via Yahoo Finance.
Uses persistent curl_cffi HTTP/2 sessions across 4 workers with split/dividend adjustment.
"""

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np
import pandas as pd
from curl_cffi import requests

_local = threading.local()


def _session():
    if not hasattr(_local, "s"):
        _local.s = requests.Session(impersonate="chrome")
    return _local.s


def _fetch_one(ticker: str, idx: int, rng: str = "2y"):
    s = _session()
    hosts = ["query2.finance.yahoo.com", "query1.finance.yahoo.com"]
    for attempt in range(4):
        host = hosts[(idx + attempt) % 2]
        url = f"https://{host}/v8/finance/chart/{ticker}?range={rng}&interval=1d&events=div%2Csplits"
        try:
            r = s.get(url, timeout=20)
            if r.status_code == 200:
                res = r.json().get("chart", {}).get("result")
                if not res:
                    return ticker, None
                d = res[0]
                ts = d.get("timestamp")
                if not ts:
                    return ticker, None
                q = d["indicators"]["quote"][0]
                adj_list = d["indicators"].get("adjclose", [{}])
                adj = adj_list[0].get("adjclose") if adj_list else None
                dates = pd.to_datetime(ts, unit="s", utc=True).tz_convert("Asia/Kolkata").normalize().tz_localize(None)
                df = pd.DataFrame({
                    "Open": q.get("open"),
                    "High": q.get("high"),
                    "Low": q.get("low"),
                    "Close": q.get("close"),
                    "Volume": q.get("volume"),
                }, index=dates)
                if adj is not None and len(adj) == len(df):
                    adj_s = pd.Series(adj, index=dates, dtype="float64")
                    ratio = (adj_s / df["Close"].astype("float64")).replace([np.inf, -np.inf], np.nan)
                    valid = ratio.notna() & (ratio > 0)
                    for col in ["Open", "High", "Low", "Close"]:
                        df[col] = np.where(valid, df[col].astype("float64") * ratio, df[col])
                df = df[~df.index.duplicated(keep="last")].dropna(subset=["Close", "High", "Low"])
                return ticker, df
            elif r.status_code in (429, 500, 502, 503, 504):
                time.sleep(0.8 * (attempt + 1))
            else:
                return ticker, None
        except Exception:
            time.sleep(0.6 * (attempt + 1))
    return ticker, None


def refresh_market_data(data_dir: str, rng: str = "2y") -> str:
    """Refresh local OHLCV pickles and return latest trading date (YYYY-MM-DD)."""
    meta = pd.read_csv(os.path.join(data_dir, "nifty300_meta.csv"))
    tickers = meta["Ticker"].tolist()
    o, h, l, c, v = {}, {}, {}, {}, {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(_fetch_one, t, i, rng): t for i, t in enumerate(tickers)}
        for fut in as_completed(futs):
            tk, df = fut.result()
            if df is not None and len(df) > 0:
                o[tk], h[tk], l[tk], c[tk], v[tk] = df["Open"], df["High"], df["Low"], df["Close"], df["Volume"]

    _, n_df = _fetch_one("^NSEI", 0, rng)
    if n_df is not None and len(n_df) > 0:
        n_df.sort_index().to_pickle(os.path.join(data_dir, "nifty50.pkl"))

    for name, dct in [("open", o), ("high", h), ("low", l), ("close", c), ("vol", v)]:
        if dct:
            pd.DataFrame(dct).sort_index().to_pickle(os.path.join(data_dir, f"{name}.pkl"))

    latest = max(df.index.max() for df in c.values())
    return str(latest.date())


if __name__ == "__main__":
    dt = refresh_market_data(os.path.join(os.path.dirname(__file__), "..", "data"), rng="2y")
    print("Refreshed market data up to:", dt)
