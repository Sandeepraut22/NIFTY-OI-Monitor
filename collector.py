"""Scheduled NIFTY OI collector for GitHub Actions.

Runs once per GitHub Actions schedule invocation. GitHub cron is best-effort,
not a guaranteed exact 5-minute scheduler.
"""
import json, os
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


def main():
    now = datetime.now(IST)
    stamp = now.strftime("%Y-%m-%d %H:%M:%S IST")
    if not market_open(now):
        print("Outside weekday market window; no API request made.")
        return

    key = os.environ.get("KOTAK_CONSUMER_KEY", "").strip()
    if not key:
        raise RuntimeError("Missing KOTAK_CONSUMER_KEY GitHub Actions secret.")

    # Matches the user's supplied working setup: Consumer Key only.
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
    diffs = [b-a for a, b in zip(strikes, strikes[1:]) if b > a]
    step = min(diffs) if diffs else 50.0
    spot = spot_value(data)
    atm = min(strikes, key=lambda x: abs(x-spot)) if spot else strikes[len(strikes)//2]
    selected = [atm + i*step for i in range(-8, 9)]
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

    expiry = (data.get("common_data") or {}).get("expiryDt") or "Nearest"
    payload = {"status": "LIVE", "updated_at": stamp, "spot": spot,
               "atm": atm, "expiry": expiry, "rows": rows}
    LIVE_FILE.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    # History metric is the sum of day OI change across the 17 displayed strikes.
    displayed = [x for x in contracts if x["strike"] in set(selected)]
    ce = sum(x["day_change"] for x in displayed if x["type"] == "CE")
    pe = sum(x["day_change"] for x in displayed if x["type"] == "PE")
    hist = pd.DataFrame([{"capture_time": stamp, "spot": spot, "atm": atm,
                          "ce_day_oi_change_17_strikes": ce,
                          "pe_day_oi_change_17_strikes": pe}])
    hist.to_csv(HISTORY_FILE, mode="a", header=not HISTORY_FILE.exists(), index=False)
    print(f"Saved {len(rows)} strikes; spot={spot}; ATM={atm}; expiry={expiry}")


if __name__ == "__main__":
    main()
