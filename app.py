import json
from pathlib import Path
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
LIVE = ROOT / "live_data.json"
HISTORY = ROOT / "oi_history.csv"

st.set_page_config(page_title="NIFTY OI Monitor", layout="wide")
st.title("NIFTY Option OI Monitor")
st.caption("Kotak Neo • ATM ± 8 strikes • Day OI change versus previous trading day")

@st.fragment(run_every=15)
def show_dashboard():
    if not LIVE.exists():
        st.info("Waiting for the first successful collector run.")
        return
    try:
        data = json.loads(LIVE.read_text(encoding="utf-8"))
        summary = data.get("summary", {})
        c1, c2, c3 = st.columns(3)
        c1.metric("NIFTY Spot", f"{data['spot']:.2f}" if data.get("spot") else "—")
        c2.metric("ATM Strike", f"{data['atm']:.0f}" if data.get("atm") else "—")
        c3.metric("Expiry", data.get("expiry", "—"))
        st.caption(f"{data.get('status', '—')} | Last update: {data.get('updated_at', '—')}")

        st.subheader("17-strike OI change totals")
        a, b, c = st.columns(3)
        a.metric("Total CE OI Change", f"{summary.get('ce_day_oi_change_17_strikes', 0):,.0f}")
        b.metric("Total PE OI Change", f"{summary.get('pe_day_oi_change_17_strikes', 0):,.0f}")
        c.metric("Net OI Change (PE − CE)", f"{summary.get('net_pe_minus_ce_day_oi_change', 0):+,.0f}")

        st.subheader("Change since previous 5-minute snapshot")
        d, e, f = st.columns(3)
        fmt = lambda v: "Waiting for next snapshot" if v is None else f"{v:+,.0f}"
        d.metric("CE OI change", fmt(summary.get("ce_change_since_previous_snapshot")))
        e.metric("PE OI change", fmt(summary.get("pe_change_since_previous_snapshot")))
        f.metric("Net change (PE − CE)", fmt(summary.get("net_change_since_previous_snapshot")))

        df = pd.DataFrame(data.get("rows", []))
        if not df.empty:
            st.subheader("17 monitored strikes — individual day OI change")
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.warning("No option-chain rows are currently available.")

        st.subheader("5-minute OI history — 17 strikes")
        if HISTORY.exists():
            hist = pd.read_csv(HISTORY)
            if not hist.empty:
                hist["capture_time"] = hist["capture_time"].astype(str)
                totals = ["ce_day_oi_change_17_strikes", "pe_day_oi_change_17_strikes", "net_pe_minus_ce_day_oi_change"]
                st.line_chart(hist.set_index("capture_time")[totals])
                st.subheader("Snapshot history")
                st.dataframe(hist.tail(50), use_container_width=True, hide_index=True)
        else:
            st.info("History will appear after the first successful collector run.")
    except Exception as exc:
        st.error(f"Could not read dashboard data: {exc}")

show_dashboard()
