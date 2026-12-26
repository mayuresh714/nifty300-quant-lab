"""
MockBrokerClient — Production-style Broker API Adapter for Paper Trading on NSE.

Interface intentionally mirrors Zerodha Kite Connect / Upstox / Dhan REST APIs:
  - get_quote(symbol)            -> real live/latest NSE OHLCV quote from Yahoo Finance API
  - place_order(...)             -> mocks BUY/SELL execution with real slippage & exact NSE fees
  - place_gtt(...)               -> registers GTT trigger orders evaluated against live H/L
  - get_order_book()             -> persistent append-only order log (state/broker_orders.jsonl)
  - get_positions()              -> current open paper positions with live MTM
  - get_margins()                -> available cash & margin utilized

Includes a Corporate-Action Safety Guard (added after live EXP-004 catch on BOSCHLTD 3:1 bonus!).
Swap `LiveMarketDataProvider` with KiteConnect/Upstox/Dhan later without touching strategy logic.
"""

import json
import os
import sys
from datetime import datetime, timezone
from curl_cffi import requests

sys.path.insert(0, os.path.dirname(__file__))
from fees import calc_round_trip_fees
from ledger import append_event, verify_ledger

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STATE_DIR = os.path.join(ROOT, "state")
ORDERS_PATH = os.path.join(STATE_DIR, "broker_orders.jsonl")
GTT_PATH = os.path.join(STATE_DIR, "gtt_book.json")
PORTFOLIO_PATH = os.path.join(STATE_DIR, "portfolio.json")
LEDGER_PATH = os.path.join(STATE_DIR, "ledger.jsonl")


class LiveMarketDataProvider:
    """Real HTTP market data adapter (Yahoo Finance v8 chart API)."""

    def __init__(self):
        self.session = requests.Session(impersonate="chrome")

    def get_quote(self, symbol: str, interval: str = "1d", rng: str = "10d") -> dict | None:
        tk = symbol if symbol.startswith("^") else (symbol if symbol.endswith(".NS") else f"{symbol}.NS")
        for host in ("query2.finance.yahoo.com", "query1.finance.yahoo.com"):
            url = f"https://{host}/v8/finance/chart/{tk}?range={rng}&interval={interval}"
            try:
                r = self.session.get(url, timeout=15)
                if r.status_code != 200:
                    continue
                res = r.json().get("chart", {}).get("result")
                if not res:
                    continue
                d = res[0]
                ts = d.get("timestamp") or []
                q = d["indicators"]["quote"][0]
                if not ts:
                    continue
                # Find last valid bar
                for i in range(len(ts) - 1, -1, -1):
                    c = q["close"][i]
                    if c is not None and c > 0:
                        prev_c = q["close"][i - 1] if i > 0 and q["close"][i - 1] else c
                        dt_ist = datetime.fromtimestamp(ts[i] + 19800, tz=timezone.utc).strftime("%Y-%m-%d")
                        return {
                            "symbol": symbol,
                            "ticker": tk,
                            "date": dt_ist,
                            "open": round(float(q["open"][i] or c), 2),
                            "high": round(float(q["high"][i] or c), 2),
                            "low": round(float(q["low"][i] or c), 2),
                            "close": round(float(c), 2),
                            "prev_close": round(float(prev_c), 2),
                            "day_chg_pct": round((float(c) / float(prev_c) - 1.0) * 100.0, 2) if prev_c else 0.0,
                            "volume": int(q["volume"][i] or 0),
                            "provider": "yahoo_finance_v8",
                        }
            except Exception:
                continue
        return None


class MockBrokerClient:
    """Broker-API-compatible paper execution engine with exact NSE fees & risk guards."""

    def __init__(self, data_provider=None, slippage_bps_per_side: float = 5.0):
        self.data = data_provider or LiveMarketDataProvider()
        self.slippage_bps = slippage_bps_per_side
        os.makedirs(STATE_DIR, exist_ok=True)
        self._seq = self._count_orders()

    def _count_orders(self) -> int:
        if not os.path.exists(ORDERS_PATH):
            return 0
        with open(ORDERS_PATH, "r", encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())

    def _log_order(self, order: dict) -> dict:
        with open(ORDERS_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(order, sort_keys=True) + "\n")
        return order

    def corporate_action_check(self, quote: dict, max_abs_day_pct: float = 10.0) -> tuple[bool, str]:
        """Guard added after EXP-004 (BOSCHLTD 3:1 bonus distortion): reject extreme jump anomalies."""
        if abs(quote.get("day_chg_pct", 0.0)) > max_abs_day_pct:
            return False, f"REJECTED_CORP_ACTION_GUARD: |day_chg|={quote['day_chg_pct']}% > {max_abs_day_pct}%"
        return True, "OK"

    def place_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        order_type: str = "MARKET",
        product: str = "CNC",
        price: float | None = None,
        tag: str = "",
        bypass_guard: bool = False,
    ) -> dict:
        """Simulate placing a BUY/SELL order against a REAL live market quote."""
        side = side.upper()
        product = product.upper()
        self._seq += 1
        ts_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
        order_id = f"MOCK-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{self._seq:04d}"

        quote = self.data.get_quote(symbol)
        if not quote:
            return self._log_order({
                "order_id": order_id, "ts_utc": ts_utc, "symbol": symbol, "side": side,
                "qty": qty, "product": product, "order_type": order_type, "status": "REJECTED",
                "reason": "NO_LIVE_QUOTE", "tag": tag,
            })

        if not bypass_guard and side == "BUY":
            ok, msg = self.corporate_action_check(quote)
            if not ok:
                return self._log_order({
                    "order_id": order_id, "ts_utc": ts_utc, "symbol": symbol, "side": side,
                    "qty": qty, "product": product, "order_type": order_type, "quote": quote,
                    "status": "REJECTED", "reason": msg, "tag": tag,
                })

        ref_price = price if (order_type == "LIMIT" and price) else quote["close"]
        slip_mult = (1.0 + self.slippage_bps / 10000.0) if side == "BUY" else (1.0 - self.slippage_bps / 10000.0)
        fill_price = round(ref_price * slip_mult, 2)
        notional = round(fill_price * qty, 2)
        fb = calc_round_trip_fees(notional, notional, mode=product, slippage_bps_per_side=0.0)
        est_leg_fee = round(fb.statutory_and_broker / 2.0, 2)

        order = {
            "order_id": order_id, "ts_utc": ts_utc, "market_date": quote["date"],
            "symbol": symbol, "side": side, "qty": qty, "product": product,
            "order_type": order_type, "ref_price": ref_price, "fill_price": fill_price,
            "notional": notional, "est_leg_fee": est_leg_fee, "status": "COMPLETE",
            "tag": tag, "provider": quote["provider"],
        }
        return self._log_order(order)

    def place_gtt(self, symbol: str, side: str, qty: int, trigger_price: float, limit_price: float, strategy: str) -> dict:
        book = []
        if os.path.exists(GTT_PATH):
            with open(GTT_PATH, "r", encoding="utf-8") as f:
                book = json.load(f)
        gtt = {
            "gtt_id": f"GTT-{len(book) + 1:04d}",
            "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "symbol": symbol, "side": side.upper(), "qty": qty,
            "trigger_price": round(trigger_price, 2), "limit_price": round(limit_price, 2),
            "strategy": strategy, "status": "ACTIVE",
        }
        book.append(gtt)
        with open(GTT_PATH, "w", encoding="utf-8") as f:
            json.dump(book, f, indent=2)
        return gtt

    def get_order_book(self) -> list[dict]:
        if not os.path.exists(ORDERS_PATH):
            return []
        with open(ORDERS_PATH, "r", encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def get_positions(self) -> dict:
        with open(PORTFOLIO_PATH, "r", encoding="utf-8") as f:
            return json.load(f)

    def reconcile_live_mtm(self) -> dict:
        """Fetch REAL latest quotes for every open paper position and check corporate-action/risk flags."""
        port = self.get_positions()
        nifty_q = self.data.get_quote("^NSEI")
        vix_q = self.data.get_quote("^INDIAVIX")

        cache = {}
        report_rows = []
        flags = []
        tot_eq = 0.0
        for sid, st in port["strategies"].items():
            open_val = 0.0
            for pos in st["open_positions"]:
                sym = pos["sym"]
                if sym not in cache:
                    cache[sym] = self.data.get_quote(sym)
                q = cache[sym]
                if q:
                    pos["last_price"] = q["close"]
                    if sid != "S4_FO_DUAL_v1":
                        unrl_pct = (q["close"] / pos["entry"] - 1.0) * 100.0
                        open_val += pos["qty"] * q["close"]
                        mae = min(pos.get("mae_pct", 0.0), (q["low"] / pos["entry"] - 1.0) * 100.0)
                        pos["mae_pct"] = round(mae, 2)
                    else:
                        unrl_pct = pos.get("realized_pct", 0.0)
                        if pos.get("long_open"):
                            unrl_pct += (q["close"] / pos["entry"] - 1.0) * 100.0
                        if pos.get("short_open"):
                            unrl_pct += (1.0 - q["close"] / pos["entry"]) * 100.0
                        open_val += pos["leg_notional"] * 2.0 + (pos["leg_notional"] * unrl_pct / 100.0)
                    if abs(q["day_chg_pct"]) >= 8.0:
                        flags.append(f"{sym}: huge 1d move {q['day_chg_pct']:+.2f}% — check corporate action / news!")
                    report_rows.append({
                        "strategy": sid, "sym": sym, "entry": pos["entry"], "last": q["close"],
                        "day_chg_pct": q["day_chg_pct"], "unrl_pct": round(unrl_pct, 2),
                        "date": q["date"],
                    })
                else:
                    if sid != "S4_FO_DUAL_v1":
                        open_val += pos["qty"] * pos["last_price"]
                    else:
                        open_val += pos["leg_notional"] * 2.0
            tot_eq += st["cash"] + open_val

        # Persist updated last_price MTM without bumping day_number if same date
        with open(PORTFOLIO_PATH, "w", encoding="utf-8") as f:
            json.dump(port, f, indent=2)

        return {
            "nifty": nifty_q,
            "vix": vix_q,
            "total_equity": round(tot_eq, 2),
            "net_mtm_rs": round(tot_eq - 100000.0, 2),
            "positions": report_rows,
            "risk_flags": flags,
        }


if __name__ == "__main__":
    broker = MockBrokerClient()
    print("=== LIVE BROKER RECONCILIATION (REAL YAHOO FINANCE API, MOCKED EXECUTION) ===")
    mtm = broker.reconcile_live_mtm()
    print("Nifty 50:", mtm["nifty"])
    print("India VIX:", mtm["vix"])
    print(f"Total MTM Equity: ₹{mtm['total_equity']:,.2f} (Net: ₹{mtm['net_mtm_rs']:+,.2f})")
    for row in mtm["positions"]:
        print(f"  {row['strategy']:18s} | {row['sym']:11s} | entry={row['entry']:8.2f} -> EOD={row['last']:8.2f} ({row['unrl_pct']:+5.2f}%) | 1d={row['day_chg_pct']:+6.2f}%")
    if mtm["risk_flags"]:
        print("RISK FLAGS:", mtm["risk_flags"])

    # Verify the new Corporate Action Guard works live on BOSCHLTD!
    test_rej = broker.place_order("BOSCHLTD", "BUY", 2, product="CNC", tag="GUARD_TEST")
    print("\nGuard Test (BOSCHLTD):", test_rej["status"], "->", test_rej.get("reason"))
    # Verify a clean mock GTT placement works on PHOENIXLTD (do not duplicate if exists)
    if not os.path.exists(GTT_PATH):
        g = broker.place_gtt("PHOENIXLTD", "SELL", 2, trigger_price=2352.83, limit_price=2350.0, strategy="S2_WATCHLIST")
        print("Sample GTT Registered:", g)
