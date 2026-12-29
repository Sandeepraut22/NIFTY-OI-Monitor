import json
from pathlib import Path
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
LIVE = ROOT / "live_data.json"
HISTORY = ROOT / "oi_history.csv"

st.set_page_config(page_title="NIFTY OI Monitor", layout="wide")
st.title("NIFTY Option OI Monitor")
st.caption("Kotak Neo • ATM ± 8 strikes • Day OI change vs previous day")

@st.fragment(run_every=15)
def show_dashboard():
    if not LIVE.exists():
        st.info("Waiting for the first successful collector run.")
        return
    try:
        data = json.loads(LIVE.read_text(encoding="utf-8"))
        c1, c2, c3 = st.columns(3)
        c1.metric("NIFTY Spot", f"{data['spot']:.2f}" if data.get("spot") else "—")
        c2.metric("ATM Strike", f"{data['atm']:.0f}" if data.get("atm") else "—")
        c3.metric("Expiry", data.get("expiry", "—"))
        st.caption(f"{data.get('status', '—')} | Last update: {data.get('updated_at', '—')}")
        df = pd.DataFrame(data.get("rows", []))
        if not df.empty:
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.warning("No option-chain rows are currently available.")
        st.subheader("OI day-change history — 17 displayed strikes")
        if HISTORY.exists():
            hist = pd.read_csv(HISTORY)
            if not hist.empty:
                hist["capture_time"] = hist["capture_time"].astype(str)
                st.line_chart(hist.set_index("capture_time")[
                    ["ce_day_oi_change_17_strikes", "pe_day_oi_change_17_strikes"]
                ])
                st.dataframe(hist.tail(30), use_container_width=True, hide_index=True)
        else:
            st.info("History will appear after the first collector run.")
    except Exception as exc:
        st.error(f"Could not read dashboard data: {exc}")

show_dashboard()
