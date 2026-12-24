"""
Exact Indian NSE Transaction Cost, Statutory Tax & Slippage Model (Discount Broker / Zerodha-style).

Covers:
  - CNC (Equity Delivery): ₹0 brokerage, 0.10% STT buy & sell, 0.015% stamp duty (buy),
    0.00297% NSE txn charge, ₹10/crore SEBI fee, 18% GST on (brokerage + txn + SEBI),
    ₹15.93 DP charge per scrip per sell (incl. GST).
  - MIS (Equity Intraday): min(₹20, 0.03%) per leg, 0.025% STT sell only, 0.003% stamp (buy).
  - FUT (Stock Futures): min(₹20, 0.03%) per leg, 0.02% STT sell only, 0.002% stamp (buy),
    0.00173% NSE txn charge.

Also models realistic market-impact slippage (default 5 bps per side for liquid Nifty 300).
"""

from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class FeeBreakdown:
    mode: str
    buy_value: float
    sell_value: float
    brokerage: float
    stt: float
    exchange_txn: float
    sebi: float
    stamp_duty: float
    gst: float
    dp_charge: float
    slippage: float

    @property
    def statutory_and_broker(self) -> float:
        return self.brokerage + self.stt + self.exchange_txn + self.sebi + self.stamp_duty + self.gst + self.dp_charge

    @property
    def total_cost(self) -> float:
        return self.statutory_and_broker + self.slippage

    @property
    def total_pct_of_buy(self) -> float:
        return (self.total_cost / self.buy_value * 100.0) if self.buy_value > 0 else 0.0

    def to_dict(self) -> dict:
        d = asdict(self)
        d["statutory_and_broker"] = round(self.statutory_and_broker, 4)
        d["total_cost"] = round(self.total_cost, 4)
        d["total_pct_of_buy"] = round(self.total_pct_of_buy, 4)
        return d


def calc_round_trip_fees(
    buy_value: float,
    sell_value: float,
    mode: str = "CNC",
    slippage_bps_per_side: float = 5.0,
) -> FeeBreakdown:
    """Calculate exact rupee round-trip costs for one buy+sell trade on NSE."""
    mode = mode.upper()
    turnover = buy_value + sell_value
    sebi = turnover * (10.0 / 1e7)  # ₹10 per crore

    if mode == "CNC":
        brokerage = 0.0
        stt = round(0.001 * buy_value + 0.001 * sell_value, 4)  # 0.1% each side
        exchange_txn = turnover * 0.0000297  # 0.00297% NSE cash
        stamp_duty = buy_value * 0.00015     # 0.015% buy side
        dp_charge = 15.93 if sell_value > 0 else 0.0  # CDSL ₹13.5 + 18% GST
    elif mode == "MIS":
        brokerage = min(20.0, buy_value * 0.0003) + min(20.0, sell_value * 0.0003)
        stt = sell_value * 0.00025  # 0.025% sell side
        exchange_txn = turnover * 0.0000297
        stamp_duty = buy_value * 0.00003
        dp_charge = 0.0
    elif mode == "FUT":
        brokerage = min(20.0, buy_value * 0.0003) + min(20.0, sell_value * 0.0003)
        stt = sell_value * 0.0002   # 0.02% sell side (recent NSE FUT STT)
        exchange_txn = turnover * 0.0000173
        stamp_duty = buy_value * 0.00002
        dp_charge = 0.0
    else:
        raise ValueError(f"Unsupported mode: {mode}")

    gst = 0.18 * (brokerage + exchange_txn + sebi)
    slippage = turnover * (slippage_bps_per_side / 10000.0)
    return FeeBreakdown(
        mode=mode,
        buy_value=round(buy_value, 2),
        sell_value=round(sell_value, 2),
        brokerage=round(brokerage, 4),
        stt=round(stt, 4),
        exchange_txn=round(exchange_txn, 4),
        sebi=round(sebi, 4),
        stamp_duty=round(stamp_duty, 4),
        gst=round(gst, 4),
        dp_charge=round(dp_charge, 4),
        slippage=round(slippage, 4),
    )


def breakeven_pct(position_rs: float, mode: str = "CNC", slippage_bps_per_side: float = 5.0) -> float:
    """Minimum % move required just to break even after ALL NSE fees & DP charges."""
    fb = calc_round_trip_fees(position_rs, position_rs, mode=mode, slippage_bps_per_side=slippage_bps_per_side)
    return round(fb.total_pct_of_buy, 3)


if __name__ == "__main__":
    print("=== NSE ROUND-TRIP BREAKEVEN % BY POSITION SIZE (incl. ₹15.93 DP charge on CNC!) ===")
    for pos in [100, 500, 1000, 5000, 10000, 25000, 50000]:
        be_cnc = breakeven_pct(pos, "CNC")
        be_fut = breakeven_pct(pos, "FUT")
        be_mis = breakeven_pct(pos, "MIS")
        fb = calc_round_trip_fees(pos, pos, "CNC")
        print(f"₹{pos:6d} | CNC BE={be_cnc:6.2f}% (fees ₹{fb.total_cost:6.2f}, DP=₹{fb.dp_charge:.2f}) | MIS BE={be_mis:.2f}% | FUT BE={be_fut:.2f}%")
