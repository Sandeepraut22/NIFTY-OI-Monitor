"""Scheduled NIFTY OI collector for GitHub Actions.

For each successful snapshot, totals are calculated from the 17 selected strikes
(ATM - 8 through ATM + 8). Day-change values are current OI minus previous-day OI.
The 5-minute change is the difference between consecutive snapshots of those
cumulative day-change totals.
"""
import json
import os
from datetime import datetime, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from neo_api_client import NeoAPI

IST = ZoneInfo("Asia/Kolkata")
ROOT = Path(__file__).resolve().parent
LIVE_FILE = ROOT / "live_data.json"
HISTORY_FILE = ROOT / "oi_history.csv"


def num(v):
    try:
        return float(v) if v not in (None, "") else 0.0
    except (TypeError, ValueError):
        return 0.0


def market_open(now):
    return now.weekday() < 5 and dtime(9, 15) <= now.time().replace(tzinfo=None) <= dtime(15, 0)


def unpack(resp):
    if not isinstance(resp, dict):
        raise RuntimeError(f"Unexpected API response: {resp!r}")
    if resp.get("stat") == "Not_Ok" or resp.get("error"):
        raise RuntimeError(str(resp.get("emsg") or resp.get("error") or resp))
    data = resp.get("data", resp)
    if not isinstance(data, dict) or not ("call" in data or "put" in data):
        raise RuntimeError(f"No option-chain data: {resp!r}")
    return data


def parse(item, side):
    inst = item.get("inst") or item.get("instrument") or {}
    quote = item.get("quote") or {}
    oi = item.get("oi") or item.get("openInterest") or {}
    current = num(oi.get("cur", oi.get("current")))
    prev = num(oi.get("prev", oi.get("previous")))
    return {
        "type": side,
        "strike": num(inst.get("strkPrc", inst.get("strikePrice"))),
        "symbol": inst.get("symbol", ""),
        "ltp": num(quote.get("ltp")),
        "oi": current,
        "prev_oi": prev,
        "day_change": current - prev,
    }


def spot_value(data):
    s = data.get("spot")
    if isinstance(s, (int, float, str)) and num(s) > 0:
        return num(s)
    if isinstance(s, dict):
        for k in ("ltp", "lastPrice", "last_price", "close", "value", "price"):
            if num(s.get(k)) > 0:
                return num(s.get(k))
    common = data.get("common_data") or {}
    for k in ("spot", "spotPrice", "spot_price", "underlyingValue", "ltp"):
        if num(common.get(k)) > 0:
            return num(common.get(k))
    return None


def previous_history_totals():
    if not HISTORY_FILE.exists():
        return None
    try:
        hist = pd.read_csv(HISTORY_FILE)
        if hist.empty:
            return None
        last = hist.iloc[-1]
        return {
            "ce": num(last.get("ce_day_oi_change_17_strikes")),
            "pe": num(last.get("pe_day_oi_change_17_strikes")),
        }
    except Exception:
        return None


def main():
    now = datetime.now(IST)
    stamp = now.strftime("%Y-%m-%d %H:%M:%S IST")
    if not market_open(now):
        print("Outside weekday market window; no API request made.")
        return

    key = os.environ.get("KOTAK_CONSUMER_KEY", "").strip()
    if not key:
        raise RuntimeError("Missing KOTAK_CONSUMER_KEY GitHub Actions secret.")

    # Consumer-Key-only setup as confirmed by the user.
    client = NeoAPI(consumer_key=key, environment="prod", access_token=None, neo_fin_key=None)
    response = client.option_chain(exchange="nse_fo", underlying="NIFTY", expiry=None,
                                   instrument_type="option", count=40)
    data = unpack(response)
    contracts = [parse(x, "CE") for x in (data.get("call") or [])]
    contracts += [parse(x, "PE") for x in (data.get("put") or [])]
    contracts = [x for x in contracts if x["strike"] > 0]
    if not contracts:
        raise RuntimeError("Option-chain response contains no valid contracts.")

    strikes = sorted({x["strike"] for x in contracts})
    diffs = [b - a for a, b in zip(strikes, strikes[1:]) if b > a]
    step = min(diffs) if diffs else 50.0
    spot = spot_value(data)
    atm = min(strikes, key=lambda x: abs(x - spot)) if spot else strikes[len(strikes) // 2]
    selected = [atm + i * step for i in range(-8, 9)]
    selected_set = set(selected)
    by_key = {(x["strike"], x["type"]): x for x in contracts}

    rows = []
    for strike in selected:
        row = {"Strike": strike}
        for side in ("CE", "PE"):
            x = by_key.get((strike, side))
            row[f"{side} LTP"] = x["ltp"] if x else None
            row[f"{side} Current OI"] = int(x["oi"]) if x else None
            row[f"{side} Previous Day OI"] = int(x["prev_oi"]) if x else None
            row[f"{side} Day Change OI"] = int(x["day_change"]) if x else None
        rows.append(row)

    displayed = [x for x in contracts if x["strike"] in selected_set]
    ce_total = int(sum(x["day_change"] for x in displayed if x["type"] == "CE"))
    pe_total = int(sum(x["day_change"] for x in displayed if x["type"] == "PE"))
    net_total = pe_total - ce_total

    previous = previous_history_totals()
    ce_5m = ce_total - previous["ce"] if previous else None
    pe_5m = pe_total - previous["pe"] if previous else None
    net_5m = (pe_5m - ce_5m) if previous else None

    expiry = (data.get("common_data") or {}).get("expiryDt") or "Nearest"
    payload = {
        "status": "LIVE", "updated_at": stamp, "spot": spot, "atm": atm,
        "expiry": expiry, "rows": rows,
        "summary": {
            "ce_day_oi_change_17_strikes": ce_total,
            "pe_day_oi_change_17_strikes": pe_total,
            "net_pe_minus_ce_day_oi_change": net_total,
            "ce_change_since_previous_snapshot": ce_5m,
            "pe_change_since_previous_snapshot": pe_5m,
            "net_change_since_previous_snapshot": net_5m,
        },
    }
    LIVE_FILE.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    hist_row = {
        "capture_time": stamp, "spot": spot, "atm": atm,
        "ce_day_oi_change_17_strikes": ce_total,
        "pe_day_oi_change_17_strikes": pe_total,
        "net_pe_minus_ce_day_oi_change": net_total,
        "ce_change_since_previous_snapshot": ce_5m,
        "pe_change_since_previous_snapshot": pe_5m,
        "net_change_since_previous_snapshot": net_5m,
    }
    pd.DataFrame([hist_row]).to_csv(HISTORY_FILE, mode="a", header=not HISTORY_FILE.exists(), index=False)
    print(f"Saved 17-strike OI changes: CE={ce_total}, PE={pe_total}, Net PE-CE={net_total}")
    if previous:
        print(f"Since previous snapshot: CE={ce_5m}, PE={pe_5m}, Net={net_5m}")
    else:
        print("First snapshot: 5-minute differences will be available from the next successful snapshot.")


if __name__ == "__main__":
    main()
