import json
import time
import pandas as pd
import streamlit as st
from bms_pipeline import BMSPipeline

STREAM_FILE = "telemetry_stream.jsonl"

st.set_page_config(page_title="HeliosGuard AI-BMS", layout="wide")
st.title("HeliosGuard AI-BMS — Live Satellite Battery Telemetry")

@st.cache_resource
def get_pipeline():
    return BMSPipeline(num_cells=3)

def load_stream():
    pipeline = get_pipeline()
    rows = []
    try:
        with open(STREAM_FILE, "r", encoding="utf-8") as f:
            for line in f:
                pkt = json.loads(line)
                rows.append(pipeline.process_packet(pkt))
    except FileNotFoundError:
        return []
    return rows

placeholder = st.empty()

while True:
    # Re-create fresh pipeline pass over the rolling tail for clean live display
    pipeline = BMSPipeline(num_cells=3)
    try:
        with open(STREAM_FILE, "r", encoding="utf-8") as f:
            raw_lines = f.readlines()[-120:]  # last 120 ticks
        results = [pipeline.process_packet(json.loads(line)) for line in raw_lines if line.strip()]
    except FileNotFoundError:
        results = []

    with placeholder.container():
        if not results:
            st.warning("Waiting for telemetry stream... Run `python simulator.py` in another terminal.")
        else:
            latest = results[-1]

            # Top KPI Row
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Pack Current", f"{latest['pack_i']:.2f} A")
            c2.metric("EKF SOC (AI-Physics)", f"{latest['ekf_soc']:.1f}%", f"±{latest['uncertainty_pct']}%")
            c3.metric("Baseline SOC (Coulomb)", f"{latest['cc_soc']:.1f}%", f"True: {latest['true_soc']:.1f}%")
            c4.metric("Cell ΔV / ΔT", f"{latest['delta_v_mv']:.0f} mV", f"ΔT {latest['delta_t_c']:.1f}°C")
            c5.metric("Balancing State", latest["balance_status"])

            # Alerts Panel
            if latest["alerts"]:
                for a in latest["alerts"]:
                    st.error(a)
            else:
                st.success("All sensors and cells nominal.")

            # Per-Cell Status Table
            cell_df = pd.DataFrame({
                "Cell": [f"Cell {i+1}" for i in range(3)],
                "Voltage (V)": latest["cell_v"],
                "Temperature (°C)": latest["cell_t"],
                "Bleed MOSFET": ["ON (Bleeding)" if b else "OFF" for b in latest["bleed_cmd"]],
            })
            st.subheader("Per-Cell Telemetry & Balancing Status")
            st.dataframe(cell_df, use_container_width=True, hide_index=True)

            # Live SOC Comparison Chart
            hist_df = pd.DataFrame({
                "Tick": [r["tick"] for r in results],
                "True SOC (%)": [r["true_soc"] for r in results],
                "EKF SOC (%)": [r["ekf_soc"] for r in results],
                "Baseline CC (%)": [r["cc_soc"] for r in results],
            }).set_index("Tick")
            st.subheader("SOC Estimation: EKF vs. Coulomb Counting Baseline")
            st.line_chart(hist_df)

    time.sleep(1.0)