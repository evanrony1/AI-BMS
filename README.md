# HeliosGuard AI-BMS (SANGAM'27 PS-03)

**AI-Assisted Battery Management System for Small Satellites** — a hardware-in-the-loop (HIL) prototype and telemetry intelligence pipeline built for **SANGAM'27 Problem Statement PS-03 (XDLINX Space Labs)**.

> **Safety Mandate:** AI outputs in this project are **strictly advisory**. Primary overvoltage, undervoltage, overcurrent, and overtemperature protections remain hard-coded and independent in firmware/hardware. Never connect an experimental AI model directly to live high-current charging, discharging, or balancing actuators.

---

## Core Architecture

1. **Layer 1 — Deterministic Edge Protection (ESP32 / Simulator):**
   Samples per-cell voltages, pack current, and localized temperatures at fixed intervals, enforces hard-coded safety cutoffs, and streams timestamped JSON packets.
2. **Layer 2 — Physics-Informed AI Diagnostics (`bms_pipeline.py`):**
   - **Sensor Sanity Filter:** Separates open-wire disconnects and impossible $dV/dt$ spikes from genuine cell degradation.
   - **SOC Estimation:** Compares a **Raw Coulomb Counting baseline** against a **1RC Extended Kalman Filter (EKF)** with 95% confidence bounds ($\pm\%$).
   - **Inhibit-Aware Passive Balancing:** Computes cell-to-cell $\Delta V$ and $\Delta T$, recommends bleed targets, and inhibits balancing during sensor faults, overheating, or heavy discharge.
3. **Live Operator Dashboard (`dashboard.py`):**
   Real-time Streamlit interface displaying per-cell voltage, temperature, balancing MOSFET status, active fault alerts with root-cause hints, and live SOC comparison charts.

---

## Repository Structure

```text
.
├── simulator.py        # 3S LEO orbit battery simulator with fault injection
├── bms_pipeline.py     # Sanity filter, EKF vs. baseline SOC, and balancing logic
├── dashboard.py        # Live Streamlit operator dashboard
├── requirements.txt    # Locked Python dependencies
└── .gitignore          # Excludes .venv, telemetry logs, and raw datasets
```

---

## Quick Start

### 1. Clone the repository & set up a virtual environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Run the Live Simulation & Dashboard

Open **two terminals** in the project root (with `.venv` activated in both):

**Terminal 1 — Start the 3S battery simulator:**
```bash
python simulator.py
```

**Terminal 2 — Launch the Streamlit dashboard:**
```bash
streamlit run dashboard.py
```

### 3. What to Expect During the Demo
- **Ticks 25–35 (repeating every 90 ticks):** Open-wire sensor disconnect injected on **Cell 2** ($0.0\text{ V}$). The dashboard flags `SENSOR_FAULT (Open Wire)` and places balancing into `INHIBIT`.
- **Ticks 55–70 (repeating every 90 ticks):** Localized thermal spike ($+9^\circ\text{C}$) injected on **Cell 3**. The dashboard raises a `THERMAL_ALERT` and inhibits balancing to prevent overheating.
- **Random 5% packet loss:** Imputed via EKF prediction while widening uncertainty bounds.

---

## Roadmap

- [x] 3S LEO orbit 1RC simulator with fault injection (`simulator.py`)
- [x] Sensor sanity filter, EKF vs. Coulomb-counting baseline, and inhibit-aware balancing (`bms_pipeline.py`)
- [x] Live Streamlit telemetry dashboard (`dashboard.py`)
- [ ] SOH & RUL modeling on public cycling datasets (NASA Ames PCOE / CALCE / Oxford)
- [ ] ESP32 + ADS1115 + INA219 + NTC hardware testbed integration via `pyserial`
- [ ] Flight-scale 8S+ architecture plan and Appendix B analytical report