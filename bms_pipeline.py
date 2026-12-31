import math

class BMSPipeline:
    def __init__(self, num_cells=3, nom_capacity_ah=2.5, r0=0.05):
        self.num_cells = num_cells
        self.cap_as = nom_capacity_ah * 3600.0
        self.r0 = r0

        # Baseline: Raw Coulomb Counter (intentionally initialized with slight error to show drift)
        self.cc_soc = 0.72

        # EKF state: [SOC] with covariance P
        self.ekf_soc = 0.72
        self.ekf_p = 0.05       # Initial variance
        self.ekf_q = 1e-6       # Process noise
        self.ekf_r = 0.0025     # Measurement noise variance

        self.prev_v = None
        self.prev_tick = None

    @staticmethod
    def ocv(s: float) -> float:
        s = max(0.0, min(1.0, s))
        return 3.0 + 1.05 * s + 0.15 * math.sin(s * math.pi) - 0.15 * (1 - s) ** 3

    @staticmethod
    def d_ocv_dsoc(s: float) -> float:
        s = max(0.01, min(0.99, s))
        return 1.05 + 0.15 * math.pi * math.cos(s * math.pi) + 0.45 * (1 - s) ** 2

    def process_packet(self, pkt: dict) -> dict:
        cell_v = pkt["cell_v"]
        cell_t = pkt["cell_t"]
        pack_i = pkt["pack_i"]
        tick = pkt["tick"]

        dt = 1.0 if self.prev_tick is None else max(1.0, float(tick - self.prev_tick))
        packet_dropped = (self.prev_tick is not None and (tick - self.prev_tick) > 1)

        # --- 1. Sensor Sanity Filter (Separates Sensor Faults from Cell Faults) ---
        sensor_faults = []
        valid_v = []
        for i, v in enumerate(cell_v):
            if v < 1.5 or v > 4.5 or math.isnan(v):
                sensor_faults.append(f"Cell {i+1}: SENSOR_FAULT (Open Wire / Out-of-Range: {v}V)")
            elif self.prev_v is not None and abs(v - self.prev_v[i]) > 0.35:
                sensor_faults.append(f"Cell {i+1}: SENSOR_FAULT (Impossible dV/dt Spike)")
            else:
                valid_v.append(v)

        # --- 2. SOC Estimation: Baseline vs. EKF ---
        # Baseline Coulomb Counting (drifts over time, ignores voltage correction)
        self.cc_soc = max(0.0, min(1.0, self.cc_soc + (pack_i * dt) / self.cap_as))

        # EKF Prediction
        soc_pred = max(0.0, min(1.0, self.ekf_soc + (pack_i * dt) / self.cap_as))
        p_pred = self.ekf_p + self.ekf_q

        # EKF Update (only if all cell voltages are clean)
        if len(valid_v) == self.num_cells:
            v_meas_avg = sum(valid_v) / len(valid_v)
            v_pred = self.ocv(soc_pred) + pack_i * self.r0
            H = self.d_ocv_dsoc(soc_pred)
            S = H * p_pred * H + self.ekf_r
            K = (p_pred * H) / S
            self.ekf_soc = max(0.0, min(1.0, soc_pred + K * (v_meas_avg - v_pred)))
            self.ekf_p = (1.0 - K * H) * p_pred
        else:
            # Sensor fault active: rely on prediction only and widen uncertainty
            self.ekf_soc = soc_pred
            self.ekf_p = p_pred

        uncertainty_pct = round(1.96 * math.sqrt(self.ekf_p) * 100.0, 2)  # 95% CI

        # --- 3. Cell Imbalance & Thermal Fault Logic ---
        delta_v = (max(valid_v) - min(valid_v)) if len(valid_v) >= 2 else 0.0
        delta_t = max(cell_t) - min(cell_t)
        max_temp = max(cell_t)

        alerts = list(sensor_faults)
        if packet_dropped:
            alerts.append(f"TELEMETRY: Dropped {tick - self.prev_tick - 1} packet(s) imputed via prediction")
        if max_temp > 33.0:
            hot_idx = cell_t.index(max_temp) + 1
            alerts.append(f"Cell {hot_idx}: THERMAL_ALERT ({max_temp}°C, ΔT={delta_t:.1f}°C)")
        if delta_v > 0.04 and not sensor_faults:
            alerts.append(f"PACK: CELL_IMBALANCE (ΔV={delta_v*1000:.0f} mV)")

        # --- 4. Inhibit-Aware Passive Balancing Logic ---
        bleed_cmd = [False] * self.num_cells
        if sensor_faults:
            balance_status = "INHIBIT (Active Sensor Fault)"
        elif max_temp > 33.0 or delta_t > 6.0:
            balance_status = "INHIBIT (Thermal Limit Exceeded)"
        elif pack_i < -0.5:
            balance_status = "INHIBIT (Discharging / Load Transient)"
        elif delta_v > 0.03:
            high_idx = cell_v.index(max(valid_v))
            bleed_cmd[high_idx] = True
            balance_status = f"ACTIVE: Bleed Cell {high_idx + 1}"
        else:
            balance_status = "IDLE (Pack Balanced)"

        # Save history only for valid readings
        if not sensor_faults:
            self.prev_v = list(cell_v)
        self.prev_tick = tick

        return {
            "tick": tick,
            "cell_v": cell_v,
            "cell_t": cell_t,
            "pack_i": pack_i,
            "delta_v_mv": round(delta_v * 1000, 1),
            "delta_t_c": round(delta_t, 2),
            "cc_soc": round(self.cc_soc * 100.0, 2),
            "ekf_soc": round(self.ekf_soc * 100.0, 2),
            "true_soc": pkt.get("true_soc_avg", 0.0),
            "uncertainty_pct": uncertainty_pct,
            "bleed_cmd": bleed_cmd,
            "balance_status": balance_status,
            "alerts": alerts,
        }