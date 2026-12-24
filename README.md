# Nifty 300 Quant Paper-Trading Lab

An auditable, zero-lookahead **multi-strategy paper-trading laboratory** for Indian equities (**Nifty 300** + **200 NSE F&O stocks**), engineered for **disciplined hypothesis-driven iteration** and **cryptographically verifiable proof-of-work**.

> **Status:** Initialized **Live Forward Day 1 on `2026-12-24`** (`₹1,00,000` paper capital across 4 A/B strategies, `15` SHA-256 hash-chained records verified).  
> **Note:** NSE is closed on `2026-12-25` (Christmas); the next 6 trading days run `2026-12-28 → 2027-01-05`.

---

## Why This Exists (Quant Proof-of-Work)

Instead of cherry-picked backtests, this lab enforces **four institutional research standards**:

1. **Zero-Lookahead Execution:** Signals on date `t` use strictly causal bars `<= t`.
2. **Exact Indian NSE Fee & Microstructure Model (`src/fees.py`):** Models brokerage, STT, stamp duty, NSE transaction charge, SEBI turnover fee, 18% GST, **CDSL's fixed ₹15.93 DP charge per scrip sell on CNC**, and **5 bps slippage per side**.
3. **Cryptographic Immutability (`src/ledger.py`):** Every `OPEN`, `CLOSE`, and `DAILY_MTM` event is appended to `state/ledger.jsonl` with a **SHA-256 hash chain** (`prev_hash → hash`). Combined with GitHub Actions timestamps, no trade can be retroactively edited.
4. **Scientific A/B Experimentation:** 4 frozen strategies compete side-by-side (`₹25,000` each) to isolate the exact effect of **triggers**, **stop-losses (Kaminski & Lo, 2014)**, and **fee drag**.

---

## Live NSE Fee Microstructure Discovery (`src/fees.py`)

| Position Size | CNC Break-Even % | Total CNC Fees (incl. ₹15.93 DP) | MIS Break-Even % | Stock FUT Break-Even % |
|---:|---:|---:|---:|---:|
| ₹100 | **16.25%** | ₹16.25 | 0.21% | 0.20% |
| ₹500 | **3.51%** | ₹17.54 | 0.21% | 0.20% |
| ₹1,000 | **1.92%** | ₹19.15 | 0.21% | 0.20% |
| ₹5,000 | **0.64%** | ₹32.04 | 0.21% | 0.20% |
| ₹10,000 | **0.48%** | ₹48.15 | 0.21% | 0.20% |
| ₹25,000 | **0.39%** | ₹96.49 | 0.21% | 0.20% |
| ₹50,000 | **0.35%** | ₹177.05 | 0.21% | 0.20% |

*Key insight:* Naive flat-fee backtests hide how CDSL's flat ₹15.93 DP charge makes small retail CNC trades mathematically unprofitable.

---

## The 4 Competing Frozen Strategies (`₹25,000` each)

| ID | Mode | Entry Rule | Target / Stop / Max Hold | Research Purpose |
|---|---|---|---|---|
| `S1_MOM_SWING_v1` | CNC | `Nifty>200DMA & Stock>200DMA & 6M>+10%` (Top 4) | `+3%` / None / `20d` | Baseline regime+momentum swing |
| `S2_MOM_TRIGGER_v1` | CNC | Same Meta-Filter + (`Vol≥1.5×` \| `20d Hi` \| `BB Squeeze`) | `+4%` / None / `20d` | Tests entry timing & lower turnover |
| `S3_MOM_SL_CTRL_v1` | CNC | Identical to `S1` | `+3%` / **`-5% SL`** / `20d` | Live A/B test of Kaminski & Lo (2014) |
| `S4_FO_DUAL_v1` | FUT | Proven/coiling NSE F&O stocks (Long + Short) | `±5% SL` / `Trail 10%` / `60d` | Long-volatility breakout vs whipsaw |

---

## 7-Day Sandbox Replay Results (`2026-12-15 → 2026-12-23`, Isolated)

*Separate from the live forward ledger (`state/sandbox_replay/`):*
- Equity: **`₹100,000.00 → ₹101,143.09`** (**`+1.14%` net in 7 trading days**)
- Hash chain: `53` records verified
- **Key Post-Mortem Finding:** Cumulative fees (`₹541.38`) ate **30.3% of gross profit**! `S3` (with `-5%` SL) generated **10 closed trades and ₹338.19 in fees**, compared to just **1 closed trade and ₹36.18** in `S2` — demonstrating live turnover & DP drag!

---

## Quick Start & Verification

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Verify cryptographic integrity of the live ledger
python src/ledger.py state/ledger.jsonl

# 3. Inspect exact NSE fee breakdown by position size
python src/fees.py

# 4. Run today's live paper-trading step (after NSE close)
python src/engine.py --live --refresh

# 5. Re-run isolated 7-day dry-run replay
python src/engine.py --replay-days 7
```

## Automated Daily Cloud Run (GitHub Actions)

This repo includes `.github/workflows/daily_paper_run.yml`, scheduled **Mon–Fri at `10:45 UTC` (`4:15 PM IST`)** to:
1. Fetch fresh adjusted NSE OHLCV prices (`data_fetch.py`),
2. Run `src/engine.py --live --refresh`,
3. Verify the SHA-256 chain (`src/ledger.py`),
4. Commit the updated `state/ledger.jsonl`, `state/portfolio.json`, and `journal/YYYY-MM-DD.md` with immutable git timestamps.

---

## Project Structure

```text
nifty300-quant-lab/
├── src/
│   ├── fees.py          # Exact NSE CNC/MIS/FUT taxes, ₹15.93 DP & slippage
│   ├── ledger.py        # SHA-256 append-only hash-chained ledger + verifier
│   ├── data_fetch.py    # Persistent HTTP/2 Yahoo Finance NSE OHLCV updater
│   └── engine.py        # Daily A/B runner, MTM, post-mortem journal generator
├── data/                # Nifty 300 constituents, F&O lot sizes, cached OHLCV
├── state/
│   ├── ledger.jsonl     # Live immutable forward trade ledger (Day 1 started)
│   ├── portfolio.json   # Live portfolio state
│   └── sandbox_replay/  # Isolated 7-day dry-run replay (never mixed with live)
├── journal/             # Live daily post-mortem markdown logs (YYYY-MM-DD.md)
├── reports/             # Sandbox replay journals
└── .github/workflows/
    └── daily_paper_run.yml
```

## Academic Grounding
- Kaminski & Lo (2014), *When do stop-loss rules stop losses?* — `J. Financial Markets`
- Arratia & Dorador (2019), *On the efficacy of stop-loss rules in the presence of overnight gaps* — `Quantitative Finance`
- Novy-Marx & Velikov (2016), *A Taxonomy of Anomalies and Their Trading Costs* — `RFS`
- Bailey, Borwein, López de Prado & Zhu (2014), *Pseudo-Mathematics and Financial Charlatanism* — `Notices of the AMS`
- Pardo (2008), *The Evaluation and Optimization of Trading Strategies* — Wiley
- López de Prado (2018), *Advances in Financial Machine Learning* — Wiley
- Agarwalla, Jacob & Varma (2013/2014), *Four Factor Model in Indian Equities Market* — IIMA

---
*Educational & research paper-trading environment only. Not investment advice.*
