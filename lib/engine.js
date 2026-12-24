import { calcRoundTripFees } from "./fees.js";
import { appendLedgerLines, verifyLedgerText } from "./ledger.js";
import { fetchAllMarketData } from "./market.js";
import {
  loadPortfolio,
  savePortfolio,
  loadLedgerText,
  saveLedgerText,
  loadUniverse,
} from "./storage.js";

const STRATEGIES = {
  S1_MOM_SWING_v1: { mode: "CNC", capital: 25000, max_slots: 4, tp_pct: 3.0, sl_pct: null, hold_days: 20 },
  S2_MOM_TRIGGER_v1: { mode: "CNC", capital: 25000, max_slots: 4, tp_pct: 4.0, sl_pct: null, hold_days: 20 },
  S3_MOM_SL_CTRL_v1: { mode: "CNC", capital: 25000, max_slots: 4, tp_pct: 3.0, sl_pct: 5.0, hold_days: 20 },
  S4_FO_DUAL_v1: { mode: "FUT", capital: 25000, max_slots: 2, sl_pct: 5.0, trail_pct: 10.0, hold_days: 60 },
};

const r2 = (x) => Math.round(x * 100) / 100;
const mean = (arr) => arr.reduce((a, b) => a + b, 0) / arr.length;
const std = (arr) => {
  const m = mean(arr);
  return Math.sqrt(arr.reduce((s, x) => s + (x - m) ** 2, 0) / Math.max(1, arr.length - 1));
};

function computeSignals(universe, niftyBars, stockBars) {
  const nCloses = niftyBars.map((b) => b.close);
  const nLast = nCloses[nCloses.length - 1];
  const nSma50 = mean(nCloses.slice(-50));
  const nSma200 = mean(nCloses.slice(-200));
  const niftyInfo = { close: r2(nLast), sma50: r2(nSma50), sma200: r2(nSma200), bull: nLast > nSma200 };
  const runDate = niftyBars[niftyBars.length - 1].date;

  const rows = [];
  for (const u of universe) {
    const bars = stockBars.get(u.sym);
    if (!bars || bars.length < 252) continue;
    const lastBar = bars[bars.length - 1];
    const closes = bars.map((b) => b.close);
    const vols = bars.map((b) => b.volume);
    const last = lastBar.close;
    const prev = closes[closes.length - 2];
    const ret1d = ((last / prev) - 1) * 100;
    if (Math.abs(ret1d) > 18) continue; // skip abnormal corporate action jump

    const sma200 = mean(closes.slice(-200));
    const ret6m = ((last / closes[closes.length - 127]) - 1) * 100;
    const volMa20 = mean(vols.slice(-21, -1));
    const volX = volMa20 > 0 ? vols[vols.length - 1] / volMa20 : 0;
    const hi20 = last >= Math.max(...closes.slice(-21, -1));

    // BB Width percentile over past 252 bars
    const bbws = [];
    for (let i = Math.max(20, bars.length - 252); i < bars.length; i++) {
      const sl = closes.slice(i - 19, i + 1);
      const m = mean(sl);
      const s = std(sl);
      bbws.push((4 * s) / m);
    }
    const curBbw = bbws[bbws.length - 1];
    const bbwPct = (bbws.filter((x) => x <= curBbw).length / bbws.length) * 100;

    // 20d annualized realized volatility
    const rets = [];
    for (let i = bars.length - 20; i < bars.length; i++) {
      rets.push(closes[i] / closes[i - 1] - 1);
    }
    const rv20 = std(rets) * Math.sqrt(252) * 100;
    const squeeze = bbwPct <= 25;
    const volSpk = volX >= 1.5;
    const passMeta = niftyInfo.bull && last > sma200 && ret6m > 10;

    rows.push({
      ...u,
      price: r2(last),
      ret_6m: Math.round(ret6m * 10) / 10,
      bbw_pct: Math.round(bbwPct * 10) / 10,
      rv20: Math.round(rv20 * 10) / 10,
      vol_x: r2(volX),
      hi20,
      squeeze,
      vol_spk: volSpk,
      pass_meta: passMeta,
    });
  }
  return { runDate, niftyInfo, rows };
}

export async function executeDailyRun({ force = false, trigger = "schedule" } = {}) {
  const [{ data: state }, { text: initialLedger }] = await Promise.all([loadPortfolio(), loadLedgerText()]);
  let ledgerText = initialLedger;

  const universe = loadUniverse();
  const { niftyBars, stockBars } = await fetchAllMarketData(universe, 12);
  const { runDate, niftyInfo, rows } = computeSignals(universe, niftyBars, stockBars);

  if (!force && state.last_run_date === runDate) {
    return {
      skipped: true,
      reason: `Date ${runDate} already processed (idempotent skip; holiday or duplicate trigger).`,
      run_date: runDate,
      nifty: niftyInfo,
      day_number: state.day_number,
    };
  }

  state.day_number = (state.day_number || 0) + 1;
  state.last_run_date = runDate;
  state.last_trigger = trigger;

  const priceMap = new Map();
  for (const [sym, bars] of stockBars.entries()) {
    const b = bars[bars.length - 1];
    if (b && b.close > 0) priceMap.set(sym, b);
  }

  const closedToday = [];
  const openedToday = [];
  const append = (event, payload) => {
    const res = appendLedgerLines(ledgerText, runDate, event, payload);
    ledgerText = res.jsonl;
  };

  // 1. Update open positions & process exits
  for (const [sid, cfg] of Object.entries(STRATEGIES)) {
    const st = state.strategies[sid];
    const stillOpen = [];
    for (const pos of st.open_positions) {
      const bar = priceMap.get(pos.sym);
      if (!bar) {
        stillOpen.push(pos);
        continue;
      }
      pos.days_held = (pos.days_held || 0) + 1;
      pos.last_price = r2(bar.close);

      if (sid !== "S4_FO_DUAL_v1") {
        const mae = ((bar.low / pos.entry) - 1) * 100;
        pos.mae_pct = r2(Math.min(pos.mae_pct ?? 0, mae));
        let exitP = null, reason = null;
        if (cfg.sl_pct !== null && bar.low <= pos.sl_price) {
          exitP = bar.open < pos.sl_price ? bar.open : pos.sl_price;
          reason = "SL_HIT";
        } else if (bar.high >= pos.tp_price) {
          exitP = pos.tp_price;
          reason = "TP_HIT";
        } else if (pos.days_held >= cfg.hold_days) {
          exitP = bar.close;
          reason = "TIME_EXIT";
        }
        if (exitP !== null) {
          const buyVal = pos.qty * pos.entry;
          const sellVal = pos.qty * exitP;
          const fb = calcRoundTripFees(buyVal, sellVal, "CNC", 5.0);
          const gross = sellVal - buyVal;
          const net = gross - fb.total_cost;
          st.cash += sellVal - fb.total_cost;
          st.total_fees += fb.total_cost;
          st.total_gross_pnl += gross;
          st.total_net_pnl += net;
          const rec = {
            strategy: sid, sym: pos.sym, entry_date: pos.entry_date, exit_date: runDate,
            days_held: pos.days_held, entry: pos.entry, exit: r2(exitP), qty: pos.qty,
            reason, mae_pct: pos.mae_pct, gross_pnl: r2(gross), fees: r2(fb.total_cost),
            fee_pct: Math.round(fb.total_pct_of_buy * 1000) / 1000, net_pnl: r2(net),
            net_pct: r2((net / buyVal) * 100), fee_detail: fb,
          };
          st.closed_trades.push(rec);
          closedToday.push(rec);
          append("CLOSE", rec);
        } else {
          stillOpen.push(pos);
        }
      } else {
        const e = pos.entry;
        const tr = cfg.trail_pct / 100;
        if (pos.long_open && pos.short_open) {
          const hitL = bar.low <= pos.sl_l;
          const hitS = bar.high >= pos.sl_s;
          if (hitL && hitS) {
            const el = bar.open < pos.sl_l ? bar.open : pos.sl_l;
            const es = bar.open > pos.sl_s ? bar.open : pos.sl_s;
            pos.realized_pct += ((el / e) - 1) * 100 + (1 - (es / e)) * 100;
            pos.long_open = pos.short_open = false;
            pos.exit_reason = "DOUBLE_WHIPSAW";
          } else if (hitL) {
            const el = bar.open < pos.sl_l ? bar.open : pos.sl_l;
            pos.realized_pct += ((el / e) - 1) * 100;
            pos.long_open = false;
            pos.best_ext = Math.min(e, bar.low);
            pos.sl_s = r2(Math.min(pos.sl_s, pos.best_ext * (1 + tr)));
          } else if (hitS) {
            const es = bar.open > pos.sl_s ? bar.open : pos.sl_s;
            pos.realized_pct += (1 - (es / e)) * 100;
            pos.short_open = false;
            pos.best_ext = Math.max(e, bar.high);
            pos.sl_l = r2(Math.max(pos.sl_l, pos.best_ext * (1 - tr)));
          }
        } else if (pos.long_open) {
          if (bar.low <= pos.sl_l) {
            const el = bar.open < pos.sl_l ? bar.open : pos.sl_l;
            pos.realized_pct += ((el / e) - 1) * 100;
            pos.long_open = false;
            pos.exit_reason = "TRAIL_STOP_LONG";
          } else {
            pos.best_ext = Math.max(pos.best_ext, bar.high);
            pos.sl_l = r2(Math.max(pos.sl_l, pos.best_ext * (1 - tr)));
          }
        } else if (pos.short_open) {
          if (bar.high >= pos.sl_s) {
            const es = bar.open > pos.sl_s ? bar.open : pos.sl_s;
            pos.realized_pct += (1 - (es / e)) * 100;
            pos.short_open = false;
            pos.exit_reason = "TRAIL_STOP_SHORT";
          } else {
            pos.best_ext = Math.min(pos.best_ext, bar.low);
            pos.sl_s = r2(Math.min(pos.sl_s, pos.best_ext * (1 + tr)));
          }
        }
        if ((!pos.long_open && !pos.short_open) || pos.days_held >= cfg.hold_days) {
          if (pos.long_open) pos.realized_pct += ((bar.close / e) - 1) * 100;
          if (pos.short_open) pos.realized_pct += (1 - (bar.close / e)) * 100;
          const legN = pos.leg_notional;
          const fbL = calcRoundTripFees(legN, legN, "FUT", 5.0);
          const totalFees = fbL.total_cost * 2;
          const gross = (legN * pos.realized_pct) / 100;
          const net = gross - totalFees;
          st.cash += (legN * 2) + net;
          st.total_fees += totalFees;
          st.total_gross_pnl += gross;
          st.total_net_pnl += net;
          const rec = {
            strategy: sid, sym: pos.sym, entry_date: pos.entry_date, exit_date: runDate,
            days_held: pos.days_held, entry: e, exit: r2(bar.close), qty: legN,
            reason: pos.exit_reason || "TIME_EXIT", mae_pct: 0, gross_pnl: r2(gross),
            fees: r2(totalFees), fee_pct: Math.round((totalFees / (legN * 2)) * 100000) / 1000,
            net_pnl: r2(net), net_pct: r2((net / legN) * 100),
          };
          st.closed_trades.push(rec);
          closedToday.push(rec);
          append("CLOSE", rec);
        } else {
          stillOpen.push(pos);
        }
      }
    }
    st.open_positions = stillOpen;
  }

  // 2. Open new positions for free slots
  function pick(sid, cands) {
    const cfg = STRATEGIES[sid];
    const st = state.strategies[sid];
    const held = new Set(st.open_positions.map((p) => p.sym));
    let free = cfg.max_slots - st.open_positions.length;
    for (const row of cands) {
      if (free <= 0) break;
      if (held.has(row.sym)) continue;
      const budget = Math.min(cfg.capital / cfg.max_slots, st.cash);
      if (sid !== "S4_FO_DUAL_v1") {
        const qty = Math.floor(budget / row.price);
        if (qty < 1) continue;
        st.cash -= qty * row.price;
        const pos = {
          sym: row.sym, entry_date: runDate, entry: row.price, last_price: row.price,
          qty, days_held: 0, mae_pct: 0,
          tp_price: r2(row.price * (1 + cfg.tp_pct / 100)),
          sl_price: cfg.sl_pct ? r2(row.price * (1 - cfg.sl_pct / 100)) : null,
          rationale: `6M=${row.ret_6m >= 0 ? "+" : ""}${row.ret_6m}%, vol=${row.vol_x}x, bbw=${row.bbw_pct}p`,
        };
        st.open_positions.push(pos);
        openedToday.push({ strategy: sid, ...pos });
        append("OPEN", { strategy: sid, ...pos });
      } else {
        const legN = r2(budget / 2);
        if (legN < 1000) continue;
        st.cash -= budget;
        const pos = {
          sym: row.sym, entry_date: runDate, entry: row.price, last_price: row.price,
          leg_notional: legN, days_held: 0,
          sl_l: r2(row.price * (1 - cfg.sl_pct / 100)),
          sl_s: r2(row.price * (1 + cfg.sl_pct / 100)),
          long_open: true, short_open: true, realized_pct: 0, best_ext: row.price,
          rationale: `F&O proven=${row.fo_proven}, sq=${row.squeeze}, rv20=${row.rv20}%`,
        };
        st.open_positions.push(pos);
        openedToday.push({ strategy: sid, ...pos });
        append("OPEN", { strategy: sid, ...pos });
      }
      held.add(row.sym);
      free--;
    }
  }

  const metaCands = rows.filter((x) => x.pass_meta).sort((a, b) => b.ret_6m - a.ret_6m);
  const trigCands = rows.filter((x) => x.pass_meta && (x.vol_spk || x.hi20 || x.squeeze))
    .sort((a, b) => (b.vol_spk - a.vol_spk) || (b.hi20 - a.hi20) || (b.ret_6m - a.ret_6m));
  const foCands = rows.filter((x) => x.is_fo && (x.fo_proven || x.squeeze))
    .sort((a, b) => (b.fo_proven - a.fo_proven) || (b.squeeze - a.squeeze) || (a.bbw_pct - b.bbw_pct));

  pick("S1_MOM_SWING_v1", metaCands);
  pick("S2_MOM_TRIGGER_v1", trigCands);
  pick("S3_MOM_SL_CTRL_v1", metaCands);
  pick("S4_FO_DUAL_v1", foCands);

  // 3. Mark-to-market summary
  let totalEq = 0;
  const mtm = {};
  for (const [sid, cfg] of Object.entries(STRATEGIES)) {
    const st = state.strategies[sid];
    let openVal = 0;
    for (const p of st.open_positions) {
      if (sid !== "S4_FO_DUAL_v1") openVal += p.qty * p.last_price;
      else {
        let u = p.realized_pct;
        if (p.long_open) u += ((p.last_price / p.entry) - 1) * 100;
        if (p.short_open) u += (1 - (p.last_price / p.entry)) * 100;
        openVal += p.leg_notional * 2 + (p.leg_notional * u) / 100;
      }
    }
    const eq = r2(st.cash + openVal);
    totalEq += eq;
    st.equity_curve.push({ date: runDate, equity: eq });
    mtm[sid] = { equity: eq, ret_pct: r2((eq / cfg.capital - 1) * 100), open: st.open_positions.length, closed: st.closed_trades.length, fees: r2(st.total_fees), net_realized: r2(st.total_net_pnl) };
  }

  // 4. Auto post-mortem notes
  const totGross = Object.values(state.strategies).reduce((a, s) => a + s.total_gross_pnl, 0);
  const totFees = Object.values(state.strategies).reduce((a, s) => a + s.total_fees, 0);
  if (closedToday.length) {
    const losses = closedToday.filter((t) => t.net_pnl <= 0);
    const wins = closedToday.filter((t) => t.net_pnl > 0);
    if (losses.length) {
      const w = losses.reduce((a, b) => (a.net_pnl < b.net_pnl ? a : b));
      state.lessons.push({ date: runDate, note: `LOSS POST-MORTEM: ${w.sym} (${w.strategy}) lost ₹${Math.abs(w.net_pnl).toFixed(2)} via ${w.reason} (fees ₹${w.fees.toFixed(2)}).` });
    }
    if (totGross > 0 && totFees / totGross > 0.25) {
      state.lessons.push({ date: runDate, note: `FEE DRAG ALERT: Fees (₹${totFees.toFixed(2)}) eat ${(totFees / totGross * 100).toFixed(1)}% of gross profit. Test larger slot sizes or ≥4% TP.` });
    }
    if (wins.length) {
      state.lessons.push({ date: runDate, note: `WIN EFFICIENCY: ${wins.length} win(s) closed today; avg fee drag ${(mean(wins.map((x) => x.fee_pct))).toFixed(2)}%.` });
    }
  } else {
    state.lessons.push({ date: runDate, note: `MONITORING DAY ${state.day_number}: Nifty ${niftyInfo.close} (${niftyInfo.bull ? "BULL" : "BEAR"}). ${Object.values(mtm).reduce((a, m) => a + m.open, 0)} open positions tracked.` });
  }

  append("DAILY_MTM", { day: state.day_number, mode: "LIVE", trigger, nifty: niftyInfo, total_equity: r2(totalEq), strategies: mtm });
  await Promise.all([savePortfolio(state), saveLedgerText(ledgerText)]);
  const ver = verifyLedgerText(ledgerText);
  return { skipped: false, run_date: runDate, day_number: state.day_number, total_equity: r2(totalEq), opened: openedToday.length, closed: closedToday.length, nifty: niftyInfo, ledger: ver.message };
}
