import json
import time
import math
import random
from datetime import datetime, timezone

# Pack Configuration (3S Li-ion 18650, ~2.5 Ah nominal)
NUM_CELLS = 3
DT = 1.0  # seconds per simulation tick
STREAM_FILE = "telemetry_stream.jsonl"

# Make Cell 3 (index 2) a degraded/weak outlier (higher R0, lower capacity)
CAPACITY_AH = [2.50, 2.50, 2.15]      # Cell 3 has ~14% capacity fade
R0_OHM = [0.045, 0.048, 0.085]        # Cell 3 has elevated internal resistance
R1_OHM = [0.020, 0.020, 0.035]
C1_F = [1500.0, 1500.0, 1100.0]

# Initial state
soc = [0.80, 0.79, 0.76]
v_rc = [0.0, 0.0, 0.0]
temp_c = [25.0, 25.2, 26.0]

def ocv_from_soc(s: float) -> float:
    """Simplified Li-ion OCV curve (3.0V at 0% to 4.2V at 100%)."""
    s = max(0.0, min(1.0, s))
    return 3.0 + 1.05 * s + 0.15 * math.sin(s * math.pi) - 0.15 * (1 - s) ** 3

def leo_orbit_current(t_sec: float) -> float:
    """
    90-minute (5400s) LEO orbit profile:
    - Sunlight (charge): 3600s at +1.2 A (positive = charging)
    - Eclipse (discharge): 1800s at -1.8 A (negative = discharging)
    For faster demo visualization, cycle every 180s (120s charge / 60s discharge).
    """
    phase = t_sec % 180.0
    return 1.2 if phase < 120.0 else -1.8

def run_simulator():
    print(f"Starting 3S satellite battery simulator -> {STREAM_FILE}")
    print("Fault Schedule (repeats every 90 ticks):")
    print("  Ticks 25-35: Open-wire sensor disconnect on Cell 2")
    print("  Ticks 55-70: Localized heating (+9°C) on Cell 3")
    print("  Random 5% packet loss enabled.")

    with open(STREAM_FILE, "w", encoding="utf-8") as f:
        pass  # clear old log

    tick = 0
    while True:
        current_a = leo_orbit_current(tick) + random.gauss(0, 0.02)
        cell_v = []
        cell_t = []

        # Scheduled live fault injections for demo
        cycle_tick = tick % 90
        inject_open_wire_c2 = 25 <= cycle_tick <= 35
        inject_heat_c3 = 55 <= cycle_tick <= 70

        for i in range(NUM_CELLS):
            # Update SOC (Coulomb integration)
            dsoc = (current_a * DT) / (CAPACITY_AH[i] * 3600.0)
            soc[i] = max(0.0, min(1.0, soc[i] + dsoc))

            # Update 1RC polarization voltage
            tau = R1_OHM[i] * C1_F[i]
            v_rc[i] = v_rc[i] * math.exp(-DT / tau) + R1_OHM[i] * (1.0 - math.exp(-DT / tau)) * (-current_a)

            # Terminal voltage: V = OCV + I*R0 - V_rc (positive I charges -> higher V)
            v = ocv_from_soc(soc[i]) + (current_a * R0_OHM[i]) - v_rc[i] + random.gauss(0, 0.002)

            # Simple thermal model: I^2 * R0 heating + ambient cooling toward 25°C
            heat_gen = (current_a ** 2) * R0_OHM[i] * 2.5
            temp_c[i] += (heat_gen - 0.08 * (temp_c[i] - 25.0)) * DT
            t_meas = temp_c[i] + random.gauss(0, 0.15)

            if i == 1 and inject_open_wire_c2:
                v = 0.0  # Open-wire sensor fault (temperature stays normal!)
            if i == 2 and inject_heat_c3:
                t_meas += 9.0  # Localized thermal spike

            cell_v.append(round(v, 4))
            cell_t.append(round(t_meas, 2))

        # Simulate 5% dropped telemetry packets
        if random.random() > 0.05:
            packet = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "tick": tick,
                "cell_v": cell_v,
                "pack_i": round(current_a, 3),
                "cell_t": cell_t,
                "true_soc_avg": round(sum(soc) / NUM_CELLS * 100.0, 2)
            }
            with open(STREAM_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(packet) + "\n")

        tick += 1
        time.sleep(DT)

if __name__ == "__main__":
    run_simulator()