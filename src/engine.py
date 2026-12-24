"""
Daily A/B Paper-Trading Lab Engine for Nifty 300.

Runs 4 competing frozen strategies side-by-side (₹25,000 each = ₹1,00,000 total):
  1. S1_MOM_SWING_v1    : CNC Equity · Nifty>200 & Stock>200 & 6M>+10% · Top 5 · TP +3% / Q=20d · No SL
  2. S2_MOM_TRIGGER_v1  : CNC Equity · Same Meta-Filter + (Vol>=1.5x | 20d Hi | BB Squeeze) · TP +4% / Q=20d · No SL
  3. S3_MOM_SL_CTRL_v1  : CNC Equity · Control A/B test of S1 WITH fixed -5% SL (Kaminski & Lo 2014)
  4. S4_FO_DUAL_v1      : F&O Dual-SL (Long+Short) · SL=5%, Q=60d, Trail=10% on surviving leg · Proven/Coiling F&O

Features:
  - Zero lookahead: signals on date `t` use ONLY data <= date `t` (candle/vol patterns on full bar t)
  - Exact NSE fees (STT, brokerage, stamp, NSE txn, SEBI, GST, CDSL ₹15.93 DP on CNC, 5 bps slippage/side)
  - Append-only SHA-256 hash-chained ledger (`ledger.jsonl`)
  - Automated daily post-mortem research journal (`journal/YYYY-MM-DD.md`)
  - Supports both LIVE mode (`--live`) and SANDBOX replay mode (`--replay-days 7`)
"""

import argparse
import json
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from fees import calc_round_trip_fees
from ledger import append_event, verify_ledger
from data_fetch import refresh_market_data

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(ROOT, "data")

STRATEGIES = {
    "S1_MOM_SWING_v1": {
        "mode": "CNC", "capital": 25000.0, "max_slots": 4,  # ₹6,250/slot -> DP drag ~0.25%
        "tp_pct": 3.0, "sl_pct": None, "hold_days": 20, "desc": "Meta-Filter Top Momentum, +3%/20d, No SL",
    },
    "S2_MOM_TRIGGER_v1": {
        "mode": "CNC", "capital": 25000.0, "max_slots": 4,
        "tp_pct": 4.0, "sl_pct": None, "hold_days": 20, "desc": "Meta-Filter + Vol/Breakout/Squeeze, +4%/20d",
    },
    "S3_MOM_SL_CTRL_v1": {
        "mode": "CNC", "capital": 25000.0, "max_slots": 4,
        "tp_pct": 3.0, "sl_pct": 5.0, "hold_days": 20, "desc": "Control A/B of S1 WITH -5% fixed SL",
    },
    "S4_FO_DUAL_v1": {
        "mode": "FUT", "capital": 25000.0, "max_slots": 2,  # ₹12,500 notional/pair (each leg ₹6,250)
        "sl_pct": 5.0, "trail_pct": 10.0, "hold_days": 60, "desc": "F&O Dual-SL Long+Short, SL=5%/60d, Trail 10%",
    },
}

FO_PROVEN = {
    "INOXWIND", "SUZLON", "ANANDRATHI", "ADANIPOWER", "PAYTM", "DIXON",
    "GODFRYPHLP", "OFSS", "ETERNAL", "CUMMINSIND", "TRENT", "NATIONALUM",
    "RVNL", "IRFC", "HINDCOPPER", "ADANIENT", "POWERINDIA",
}


def load_market():
    meta = pd.read_csv(os.path.join(DATA_DIR, "nifty300_meta.csv"))
    o = pd.read_pickle(os.path.join(DATA_DIR, "open.pkl"))
    h = pd.read_pickle(os.path.join(DATA_DIR, "high.pkl"))
    l = pd.read_pickle(os.path.join(DATA_DIR, "low.pkl"))
    c = pd.read_pickle(os.path.join(DATA_DIR, "close.pkl"))
    v = pd.read_pickle(os.path.join(DATA_DIR, "vol.pkl"))
    nifty = pd.read_pickle(os.path.join(DATA_DIR, "nifty50.pkl"))
    fo_syms = set()
    fo_path = os.path.join(DATA_DIR, "fo_mktlots.csv")
    if os.path.exists(fo_path):
        with open(fo_path, "r", encoding="utf-8", errors="ignore") as f:
            started = False
            for line in f:
                if line.startswith("Derivatives on Individual Securities"):
                    started = True
                    continue
                if started:
                    parts = [p.strip() for p in line.split(",")]
                    if len(parts) >= 2 and parts[1]:
                        fo_syms.add(parts[1].upper())
    return meta, o, h, l, c, v, nifty, fo_syms


def init_state():
    return {
        "mode": "LIVE",
        "started_on": None,
        "last_run_date": None,
        "day_number": 0,
        "strategies": {
            sid: {
                "cash": cfg["capital"],
                "initial_capital": cfg["capital"],
                "open_positions": [],
                "closed_trades": [],
                "total_fees": 0.0,
                "total_gross_pnl": 0.0,
                "total_net_pnl": 0.0,
                "equity_curve": [],
            }
            for sid, cfg in STRATEGIES.items()
        },
        "lessons": [],
    }


def compute_signals_as_of(meta, o_df, h_df, l_df, c_df, v_df, nifty, fo_syms, as_of_ts):
    """Strictly causal snapshot using ONLY bars <= as_of_ts."""
    n_sub = nifty.loc[:as_of_ts, "Close"].dropna()
    if len(n_sub) < 205:
        return None, []
    n_close = float(n_sub.iloc[-1])
    n_sma200 = float(n_sub.rolling(200).mean().iloc[-1])
    n_sma50 = float(n_sub.rolling(50).mean().iloc[-1])
    nifty_info = {
        "close": round(n_close, 1),
        "sma50": round(n_sma50, 1),
        "sma200": round(n_sma200, 1),
        "bull": bool(n_close > n_sma200),
    }

    rows = []
    for _, r in meta.iterrows():
        tk = r["Ticker"]
        sym = r["Symbol"]
        if tk not in c_df.columns:
            continue
        c = c_df.loc[:as_of_ts, tk].dropna()
        if len(c) < 252:
            continue
        h = h_df.loc[c.index, tk]
        l = l_df.loc[c.index, tk]
        v = v_df.loc[c.index, tk]
        last = float(c.iloc[-1])
        sma200 = float(c.rolling(200).mean().iloc[-1])
        ret_6m = float((c.iloc[-1] / c.iloc[-127] - 1.0) * 100.0)
        ret_1m = float((c.iloc[-1] / c.iloc[-22] - 1.0) * 100.0)
        # Skip abnormal corporate-action jump (>18% single-day gap/move) until verified
        ret_1d = float((c.iloc[-1] / c.iloc[-2] - 1.0) * 100.0)
        if abs(ret_1d) > 18.0:
            continue
        ma20 = c.rolling(20).mean()
        sd20 = c.rolling(20).std()
        bbw_pct = float(((4 * sd20 / ma20).rolling(252, min_periods=120).rank(pct=True).iloc[-1]) * 100.0)
        rv20 = float(c.pct_change().rolling(20).std().iloc[-1] * np.sqrt(252) * 100.0)
        vol_ma20 = float(v.iloc[-21:-1].mean()) if len(v) > 21 else 0.0
        vol_x = float(v.iloc[-1] / vol_ma20) if vol_ma20 > 0 else 0.0
        hi20 = bool(c.iloc[-1] >= c.iloc[-21:-1].max())
        squeeze = bool(bbw_pct <= 25.0)
        vol_spk = bool(vol_x >= 1.5)
        above_200 = bool(last > sma200)
        pass_meta = bool(nifty_info["bull"] and above_200 and ret_6m > 10.0)

        rows.append({
            "sym": sym, "tk": tk, "bucket": r["Bucket"],
            "is_fo": sym.upper() in fo_syms,
            "fo_proven": sym.upper() in FO_PROVEN,
            "price": round(last, 2),
            "ret_1d": round(ret_1d, 2),
            "ret_1m": round(ret_1m, 1),
            "ret_6m": round(ret_6m, 1),
            "bbw_pct": round(bbw_pct, 1),
            "rv20": round(rv20, 1),
            "vol_x": round(vol_x, 2),
            "hi20": hi20,
            "squeeze": squeeze,
            "vol_spk": vol_spk,
            "pass_meta": pass_meta,
        })
    return nifty_info, rows


def process_day(state, ledger_path, journal_dir, meta, o_df, h_df, l_df, c_df, v_df, nifty, fo_syms, run_ts, mode_label="LIVE"):
    run_date = str(run_ts.date())
    if state["last_run_date"] == run_date:
        print(f"[{run_date}] Already processed — skipping duplicate run.")
        return None
    if state["started_on"] is None:
        state["started_on"] = run_date
    state["day_number"] += 1
    state["mode"] = mode_label
    day_num = state["day_number"]

    nifty_info, universe = compute_signals_as_of(meta, o_df, h_df, l_df, c_df, v_df, nifty, fo_syms, run_ts)
    if nifty_info is None:
        raise RuntimeError("Insufficient Nifty 50 history")

    price_map = {}
    for _, r in meta.iterrows():
        tk = r["Ticker"]
        if tk in c_df.columns and run_ts in c_df.index:
            op = float(o_df.loc[run_ts, tk]) if pd.notna(o_df.loc[run_ts, tk]) else None
            hi = float(h_df.loc[run_ts, tk]) if pd.notna(h_df.loc[run_ts, tk]) else None
            lo = float(l_df.loc[run_ts, tk]) if pd.notna(l_df.loc[run_ts, tk]) else None
            cl = float(c_df.loc[run_ts, tk]) if pd.notna(c_df.loc[run_ts, tk]) else None
            if cl and cl > 0:
                price_map[r["Symbol"]] = (op or cl, hi or cl, lo or cl, cl)

    closed_today = []
    opened_today = []

    # 1. UPDATE EXITS & MARK-TO-MARKET FOR ALL OPEN POSITIONS
    for sid, cfg in STRATEGIES.items():
        st = state["strategies"][sid]
        still_open = []
        for pos in st["open_positions"]:
            sym = pos["sym"]
            if sym not in price_map:
                still_open.append(pos)
                continue
            op, hi, lo, cl = price_map[sym]
            pos["days_held"] += 1
            pos["last_price"] = round(cl, 2)

            if sid != "S4_FO_DUAL_v1":
                # Track MAE (worst dip seen since entry)
                mae = (lo / pos["entry"] - 1.0) * 100.0
                pos["mae_pct"] = round(min(pos.get("mae_pct", 0.0), mae), 2)
                exit_p, reason = None, None
                if cfg["sl_pct"] is not None and lo <= pos["sl_price"]:
                    exit_p = min(pos["sl_price"], op) if op < pos["sl_price"] else pos["sl_price"]
                    reason = "SL_HIT"
                elif hi >= pos["tp_price"]:
                    exit_p = pos["tp_price"]
                    reason = "TP_HIT"
                elif pos["days_held"] >= cfg["hold_days"]:
                    exit_p = cl
                    reason = "TIME_EXIT"

                if exit_p is not None:
                    buy_val = pos["qty"] * pos["entry"]
                    sell_val = pos["qty"] * exit_p
                    fb = calc_round_trip_fees(buy_val, sell_val, mode="CNC", slippage_bps_per_side=5.0)
                    gross = sell_val - buy_val
                    net = gross - fb.total_cost
                    st["cash"] += sell_val - fb.total_cost
                    st["total_fees"] += fb.total_cost
                    st["total_gross_pnl"] += gross
                    st["total_net_pnl"] += net
                    rec = {
                        "strategy": sid, "sym": sym, "entry_date": pos["entry_date"], "exit_date": run_date,
                        "days_held": pos["days_held"], "entry": pos["entry"], "exit": round(exit_p, 2),
                        "qty": pos["qty"], "reason": reason, "mae_pct": pos["mae_pct"],
                        "gross_pnl": round(gross, 2), "fees": round(fb.total_cost, 2),
                        "fee_pct": round(fb.total_pct_of_buy, 3), "net_pnl": round(net, 2),
                        "net_pct": round(net / buy_val * 100.0, 2), "fee_detail": fb.to_dict(),
                    }
                    st["closed_trades"].append(rec)
                    closed_today.append(rec)
                    append_event(ledger_path, run_date, "CLOSE", rec)
                else:
                    still_open.append(pos)
            else:
                # Dual-SL F&O (Long + Short legs) with trailing stop on surviving leg
                e = pos["entry"]
                tr = cfg["trail_pct"] / 100.0
                if pos["long_open"] and pos["short_open"]:
                    hit_l = lo <= pos["sl_l"]
                    hit_s = hi >= pos["sl_s"]
                    if hit_l and hit_s:
                        el = min(pos["sl_l"], op) if op < pos["sl_l"] else pos["sl_l"]
                        es = max(pos["sl_s"], op) if op > pos["sl_s"] else pos["sl_s"]
                        pos["realized_pct"] += (el / e - 1.0) * 100.0 + (1.0 - es / e) * 100.0
                        pos["long_open"] = pos["short_open"] = False
                        pos["exit_reason"] = "DOUBLE_WHIPSAW"
                    elif hit_l:
                        el = min(pos["sl_l"], op) if op < pos["sl_l"] else pos["sl_l"]
                        pos["realized_pct"] += (el / e - 1.0) * 100.0
                        pos["long_open"] = False
                        pos["best_ext"] = min(e, lo)
                        pos["sl_s"] = round(min(pos["sl_s"], pos["best_ext"] * (1.0 + tr)), 2)
                    elif hit_s:
                        es = max(pos["sl_s"], op) if op > pos["sl_s"] else pos["sl_s"]
                        pos["realized_pct"] += (1.0 - es / e) * 100.0
                        pos["short_open"] = False
                        pos["best_ext"] = max(e, hi)
                        pos["sl_l"] = round(max(pos["sl_l"], pos["best_ext"] * (1.0 - tr)), 2)
                elif pos["long_open"]:
                    if lo <= pos["sl_l"]:
                        el = min(pos["sl_l"], op) if op < pos["sl_l"] else pos["sl_l"]
                        pos["realized_pct"] += (el / e - 1.0) * 100.0
                        pos["long_open"] = False
                        pos["exit_reason"] = "TRAIL_STOP_LONG"
                    else:
                        pos["best_ext"] = max(pos["best_ext"], hi)
                        pos["sl_l"] = round(max(pos["sl_l"], pos["best_ext"] * (1.0 - tr)), 2)
                elif pos["short_open"]:
                    if hi >= pos["sl_s"]:
                        es = max(pos["sl_s"], op) if op > pos["sl_s"] else pos["sl_s"]
                        pos["realized_pct"] += (1.0 - es / e) * 100.0
                        pos["short_open"] = False
                        pos["exit_reason"] = "TRAIL_STOP_SHORT"
                    else:
                        pos["best_ext"] = min(pos["best_ext"], lo)
                        pos["sl_s"] = round(min(pos["sl_s"], pos["best_ext"] * (1.0 + tr)), 2)

                if (not pos["long_open"] and not pos["short_open"]) or pos["days_held"] >= cfg["hold_days"]:
                    if pos["long_open"]:
                        pos["realized_pct"] += (cl / e - 1.0) * 100.0
                    if pos["short_open"]:
                        pos["realized_pct"] += (1.0 - cl / e) * 100.0
                    leg_notional = pos["leg_notional"]
                    fb_l = calc_round_trip_fees(leg_notional, leg_notional, mode="FUT", slippage_bps_per_side=5.0)
                    total_fees = fb_l.total_cost * 2.0  # both legs
                    gross = leg_notional * pos["realized_pct"] / 100.0
                    net = gross - total_fees
                    st["cash"] += (leg_notional * 2.0) + net
                    st["total_fees"] += total_fees
                    st["total_gross_pnl"] += gross
                    st["total_net_pnl"] += net
                    rec = {
                        "strategy": sid, "sym": sym, "entry_date": pos["entry_date"], "exit_date": run_date,
                        "days_held": pos["days_held"], "entry": e, "exit": round(cl, 2),
                        "qty": pos["leg_notional"], "reason": pos.get("exit_reason", "TIME_EXIT"),
                        "mae_pct": 0.0, "gross_pnl": round(gross, 2), "fees": round(total_fees, 2),
                        "fee_pct": round(total_fees / (leg_notional * 2.0) * 100.0, 3),
                        "net_pnl": round(net, 2), "net_pct": round(net / leg_notional * 100.0, 2),
                    }
                    st["closed_trades"].append(rec)
                    closed_today.append(rec)
                    append_event(ledger_path, run_date, "CLOSE", rec)
                else:
                    still_open.append(pos)
        st["open_positions"] = still_open

    # 2. GENERATE NEW ENTRIES (ONLY FOR AVAILABLE SLOTS)
    def pick_entries(sid, cands):
        cfg = STRATEGIES[sid]
        st = state["strategies"][sid]
        held = {p["sym"] for p in st["open_positions"]}
        free = cfg["max_slots"] - len(st["open_positions"])
        if free <= 0:
            return
        slot_budget = min(cfg["capital"] / cfg["max_slots"], st["cash"])
        for row in cands:
            if free <= 0:
                break
            if row["sym"] in held:
                continue
            slot_budget = min(cfg["capital"] / cfg["max_slots"], st["cash"])
            if sid != "S4_FO_DUAL_v1":
                qty = int(slot_budget // row["price"])
                if qty < 1:
                    continue
                buy_val = qty * row["price"]
                st["cash"] -= buy_val
                pos = {
                    "sym": row["sym"], "entry_date": run_date, "entry": row["price"],
                    "last_price": row["price"], "qty": qty, "days_held": 0, "mae_pct": 0.0,
                    "tp_price": round(row["price"] * (1.0 + cfg["tp_pct"] / 100.0), 2),
                    "sl_price": round(row["price"] * (1.0 - cfg["sl_pct"] / 100.0), 2) if cfg["sl_pct"] else None,
                    "rationale": f"6M={row['ret_6m']:+.1f}%, vol={row['vol_x']}x, bbw={row['bbw_pct']}p",
                }
                st["open_positions"].append(pos)
                opened_today.append({"strategy": sid, **pos})
                append_event(ledger_path, run_date, "OPEN", {"strategy": sid, **pos})
                held.add(row["sym"])
                free -= 1
            else:
                leg_n = slot_budget / 2.0
                if leg_n < 1000:
                    continue
                st["cash"] -= slot_budget
                e = row["price"]
                pos = {
                    "sym": row["sym"], "entry_date": run_date, "entry": e, "last_price": e,
                    "leg_notional": round(leg_n, 2), "days_held": 0,
                    "sl_l": round(e * (1.0 - cfg["sl_pct"] / 100.0), 2),
                    "sl_s": round(e * (1.0 + cfg["sl_pct"] / 100.0), 2),
                    "long_open": True, "short_open": True, "realized_pct": 0.0, "best_ext": e,
                    "rationale": f"F&O proven={row['fo_proven']}, sq={row['squeeze']}, rv20={row['rv20']}%",
                }
                st["open_positions"].append(pos)
                opened_today.append({"strategy": sid, **pos})
                append_event(ledger_path, run_date, "OPEN", {"strategy": sid, **pos})
                held.add(row["sym"])
                free -= 1

    meta_cands = sorted([r for r in universe if r["pass_meta"]], key=lambda x: x["ret_6m"], reverse=True)
    trig_cands = sorted(
        [r for r in universe if r["pass_meta"] and (r["vol_spk"] or r["hi20"] or r["squeeze"])],
        key=lambda x: (x["vol_spk"], x["hi20"], x["ret_6m"]), reverse=True,
    )
    fo_cands = sorted(
        [r for r in universe if r["is_fo"] and (r["fo_proven"] or r["squeeze"])],
        key=lambda x: (x["fo_proven"], x["squeeze"], -x["bbw_pct"]), reverse=True,
    )

    pick_entries("S1_MOM_SWING_v1", meta_cands)
    pick_entries("S2_MOM_TRIGGER_v1", trig_cands)
    pick_entries("S3_MOM_SL_CTRL_v1", meta_cands)
    pick_entries("S4_FO_DUAL_v1", fo_cands)

    # 3. COMPUTE MARK-TO-MARKET EQUITY & DAILY POST-MORTEM LESSONS
    total_eq = 0.0
    mtm_summary = {}
    for sid, cfg in STRATEGIES.items():
        st = state["strategies"][sid]
        open_val = 0.0
        for p in st["open_positions"]:
            if sid != "S4_FO_DUAL_v1":
                open_val += p["qty"] * p["last_price"]
            else:
                e = p["entry"]; cl = p["last_price"]
                unrl_pct = p["realized_pct"]
                if p["long_open"]:
                    unrl_pct += (cl / e - 1.0) * 100.0
                if p["short_open"]:
                    unrl_pct += (1.0 - cl / e) * 100.0
                open_val += (p["leg_notional"] * 2.0) + (p["leg_notional"] * unrl_pct / 100.0)
        eq = round(st["cash"] + open_val, 2)
        total_eq += eq
        st["equity_curve"].append({"date": run_date, "equity": eq})
        mtm_summary[sid] = {
            "equity": eq,
            "ret_pct": round((eq / cfg["capital"] - 1.0) * 100.0, 2),
            "open": len(st["open_positions"]),
            "closed": len(st["closed_trades"]),
            "fees": round(st["total_fees"], 2),
            "net_realized": round(st["total_net_pnl"], 2),
        }

    # Auto-generate diagnostic learning note
    lessons_today = []
    tot_gross = sum(state["strategies"][s]["total_gross_pnl"] for s in STRATEGIES)
    tot_fees = sum(state["strategies"][s]["total_fees"] for s in STRATEGIES)
    if closed_today:
        wins_t = [t for t in closed_today if t["net_pnl"] > 0]
        losses_t = [t for t in closed_today if t["net_pnl"] <= 0]
        if losses_t:
            worst = min(losses_t, key=lambda x: x["net_pnl"])
            lessons_today.append(
                f"LOSS POST-MORTEM: `{worst['sym']}` ({worst['strategy']}) lost ₹{abs(worst['net_pnl']):.2f} "
                f"via `{worst['reason']}` (fees=₹{worst['fees']:.2f}, {worst['fee_pct']:.2f}% drag)."
            )
        if tot_gross > 0 and (tot_fees / tot_gross) > 0.25:
            lessons_today.append(
                f"FEE DRAG ALERT: Cumulative fees (₹{tot_fees:.2f}) consume {tot_fees/tot_gross*100:.1f}% of gross profit! "
                "Consider larger slot size (reduces ₹15.93 DP share) or wider TP% (≥4%)."
            )
        if wins_t:
            avg_fee_w = np.mean([t["fee_pct"] for t in wins_t])
            lessons_today.append(f"WIN EFFICIENCY: {len(wins_t)} winning trade(s) today; avg fee drag = {avg_fee_w:.2f}%.")
    else:
        lessons_today.append(
            f"HOLDING/MONITORING: {sum(mtm_summary[s]['open'] for s in STRATEGIES)} active positions across 4 strategies. "
            f"Nifty regime={'BULL (>200DMA)' if nifty_info['bull'] else 'BEAR (<=200DMA)'}."
        )
    state["lessons"].extend([{"date": run_date, "note": x} for x in lessons_today])
    state["last_run_date"] = run_date

    append_event(ledger_path, run_date, "DAILY_MTM", {
        "day": day_num, "mode": mode_label, "nifty": nifty_info,
        "total_equity": round(total_eq, 2), "strategies": mtm_summary,
    })

    # Write Daily Research Journal Markdown
    os.makedirs(journal_dir, exist_ok=True)
    ok_chain, n_rec, chain_msg = verify_ledger(ledger_path)
    jpath = os.path.join(journal_dir, f"{run_date}.md")
    lines = [
        f"# Daily Quant Lab Journal — Day {day_num} ({run_date}) [`{mode_label}`]",
        "",
        f"- **Nifty 50:** `{nifty_info['close']}` | 50 DMA: `{nifty_info['sma50']}` | 200 DMA: `{nifty_info['sma200']}` | Regime: **{'BULL ON' if nifty_info['bull'] else 'BEAR OFF'}**",
        f"- **Total Portfolio Equity:** **`₹{total_eq:,.2f}`** (Start: `₹100,000.00` | Net: `₹{total_eq-100000:+,.2f}`, `{(total_eq/100000-1)*100:+.2f}%`)",
        f"- **Cumulative Fees Paid (STT+Tax+DP+Slip):** `₹{tot_fees:,.2f}`",
        f"- **Ledger Integrity (SHA-256):** `{chain_msg}`",
        "",
        "## 1. Strategy Scorecard (A/B Comparison)",
        "| Strategy | Equity (₹) | Total Ret % | Open | Closed | Fees Paid (₹) | Realized Net (₹) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for sid, m in mtm_summary.items():
        lines.append(f"| `{sid}` | {m['equity']:,.2f} | {m['ret_pct']:+.2f}% | {m['open']} | {m['closed']} | {m['fees']:.2f} | {m['net_realized']:+.2f} |")

    lines += ["", f"## 2. Trades Opened Today ({len(opened_today)})"]
    if opened_today:
        for t in opened_today:
            lines.append(f"- **`{t['strategy']}`** → **`{t['sym']}`** @ ₹{t['entry']} ({t['rationale']})")
    else:
        lines.append("- None (all slots full or regime off).")

    lines += ["", f"## 3. Trades Closed Today ({len(closed_today)})"]
    if closed_today:
        lines += ["| Strategy | Stock | Reason | Days | Entry | Exit | Gross (₹) | Fees (₹) | **Net (₹)** |", "|---|---|---|---:|---:|---:|---:|---:|---:|"]
        for t in closed_today:
            lines.append(f"| `{t['strategy']}` | `{t['sym']}` | `{t['reason']}` | {t['days_held']} | {t['entry']} | {t['exit']} | {t['gross_pnl']:+.2f} | {t['fees']:.2f} | **{t['net_pnl']:+.2f}** |")
    else:
        lines.append("- None closed today.")

    lines += ["", "## 4. Automated Post-Mortem & Learning Notes"]
    for note in lessons_today:
        lines.append(f"- {note}")

    lines += ["", "## 5. Active Open Positions"]
    for sid in STRATEGIES:
        for p in state["strategies"][sid]["open_positions"]:
            if sid != "S4_FO_DUAL_v1":
                ur = (p["last_price"] / p["entry"] - 1.0) * 100.0
                lines.append(f"- `{sid}` `{p['sym']}`: entry ₹{p['entry']}, last ₹{p['last_price']} ({ur:+.2f}%), MAE {p['mae_pct']}%, TP ₹{p['tp_price']}, day {p['days_held']}/{STRATEGIES[sid]['hold_days']}")
            else:
                lines.append(f"- `{sid}` `{p['sym']}`: entry ₹{p['entry']}, last ₹{p['last_price']}, L={p['long_open']} (SL {p['sl_l']}), S={p['short_open']} (SL {p['sl_s']}), day {p['days_held']}/{STRATEGIES[sid]['hold_days']}")

    with open(jpath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    return {"date": run_date, "total_eq": round(total_eq, 2), "opened": len(opened_today), "closed": len(closed_today), "journal": jpath}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="Run today's live forward paper step")
    ap.add_argument("--refresh", action="store_true", help="Fetch latest prices from Yahoo Finance first")
    ap.add_argument("--replay-days", type=int, default=0, help="Run N-day SANDBOX dry-run replay ending yesterday")
    args = ap.parse_args()

    if args.refresh:
        latest = refresh_market_data(DATA_DIR, rng="2y")
        print(f"Refreshed market data up to {latest}")

    meta, o_df, h_df, l_df, c_df, v_df, nifty, fo_syms = load_market()
    common_dates = c_df.index.intersection(nifty.index).sort_values()

    if args.replay_days > 0:
        # Isolated SANDBOX_REPLAY folder (never pollutes live ledger!)
        sb_dir = os.path.join(ROOT, "state", "sandbox_replay")
        sb_journal = os.path.join(ROOT, "reports", "sandbox_journal")
        os.makedirs(sb_dir, exist_ok=True)
        sb_ledger = os.path.join(sb_dir, "ledger.jsonl")
        sb_state_file = os.path.join(sb_dir, "portfolio.json")
        # Clear previous sandbox
        for fp in [sb_ledger, sb_state_file]:
            if os.path.exists(fp):
                os.remove(fp)
        state = init_state()
        # Use last `replay_days` completed EOD sessions (exclude final partial bar)
        dates_slice = common_dates[-(args.replay_days + 1):-1]
        print(f"=== RUNNING {len(dates_slice)}-DAY SANDBOX REPLAY ({dates_slice[0].date()} -> {dates_slice[-1].date()}) ===")
        for ts in dates_slice:
            res = process_day(state, sb_ledger, sb_journal, meta, o_df, h_df, l_df, c_df, v_df, nifty, fo_syms, ts, mode_label="SANDBOX_REPLAY")
            print(f"  {res['date']} | Eq: ₹{res['total_eq']:,.2f} | Opened: {res['opened']} | Closed: {res['closed']}")
        with open(sb_state_file, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
        ok, n, msg = verify_ledger(sb_ledger)
        print("Sandbox ledger verification:", msg)

    if args.live:
        state_file = os.path.join(ROOT, "state", "portfolio.json")
        ledger_path = os.path.join(ROOT, "state", "ledger.jsonl")
        journal_dir = os.path.join(ROOT, "journal")
        if os.path.exists(state_file):
            with open(state_file, "r", encoding="utf-8") as f:
                state = json.load(f)
        else:
            state = init_state()
        ts = common_dates[-1]
        res = process_day(state, ledger_path, journal_dir, meta, o_df, h_df, l_df, c_df, v_df, nifty, fo_syms, ts, mode_label="LIVE")
        if res:
            with open(state_file, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
            print(f"LIVE DAY {state['day_number']} ({res['date']}) | Eq: ₹{res['total_eq']:,.2f} | Opened: {res['opened']} | Closed: {res['closed']} | Journal: {res['journal']}")
            ok, n, msg = verify_ledger(ledger_path)
            print("Live ledger verification:", msg)


if __name__ == "__main__":
    main()
