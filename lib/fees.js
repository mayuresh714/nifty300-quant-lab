// Exact Indian NSE Commission, Statutory Tax, CDSL DP Charge & Slippage Model

const r = (x, d = 4) => Math.round(x * 10 ** d) / 10 ** d;

export function calcRoundTripFees(buyValue, sellValue, mode = "CNC", slippageBpsPerSide = 5.0) {
  const m = String(mode).toUpperCase();
  const turnover = buyValue + sellValue;
  const sebi = turnover * (10.0 / 1e7);
  let brokerage = 0, stt = 0, exchangeTxn = 0, stampDuty = 0, dpCharge = 0;

  if (m === "CNC") {
    brokerage = 0;
    stt = r(0.001 * buyValue + 0.001 * sellValue, 4);
    exchangeTxn = turnover * 0.0000297;
    stampDuty = buyValue * 0.00015;
    dpCharge = sellValue > 0 ? 15.93 : 0;
  } else if (m === "MIS") {
    brokerage = Math.min(20, buyValue * 0.0003) + Math.min(20, sellValue * 0.0003);
    stt = sellValue * 0.00025;
    exchangeTxn = turnover * 0.0000297;
    stampDuty = buyValue * 0.00003;
  } else if (m === "FUT") {
    brokerage = Math.min(20, buyValue * 0.0003) + Math.min(20, sellValue * 0.0003);
    stt = sellValue * 0.0002;
    exchangeTxn = turnover * 0.0000173;
    stampDuty = buyValue * 0.00002;
  } else {
    throw new Error(`Unsupported mode: ${mode}`);
  }

  const gst = 0.18 * (brokerage + exchangeTxn + sebi);
  const slippage = turnover * (slippageBpsPerSide / 10000);
  const statutory = brokerage + stt + exchangeTxn + sebi + stampDuty + gst + dpCharge;
  const totalCost = statutory + slippage;
  return {
    mode: m,
    buy_value: r(buyValue, 2),
    sell_value: r(sellValue, 2),
    brokerage: r(brokerage),
    stt: r(stt),
    exchange_txn: r(exchangeTxn),
    sebi: r(sebi),
    stamp_duty: r(stampDuty),
    gst: r(gst),
    dp_charge: r(dpCharge),
    slippage: r(slippage),
    statutory_and_broker: r(statutory),
    total_cost: r(totalCost),
    total_pct_of_buy: buyValue > 0 ? r((totalCost / buyValue) * 100, 4) : 0,
  };
}

export function getFeeTable() {
  return [100, 500, 1000, 2500, 5000, 10000, 25000, 50000].map((size) => {
    const cnc = calcRoundTripFees(size, size, "CNC");
    const mis = calcRoundTripFees(size, size, "MIS");
    const fut = calcRoundTripFees(size, size, "FUT");
    return {
      size,
      cnc_cost: cnc.total_cost,
      cnc_pct: cnc.total_pct_of_buy,
      dp_charge: cnc.dp_charge,
      mis_pct: mis.total_pct_of_buy,
      fut_pct: fut.total_pct_of_buy,
    };
  });
}
