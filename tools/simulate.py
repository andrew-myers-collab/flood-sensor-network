"""Write synthetic packets for a rain event. Usage:
python tools/simulate.py --scenario storm|calm|fault --out samples/
"""
import argparse
import csv
import json
import math
import os
import random
import sys
from datetime import datetime, timedelta

import common  # noqa: F401  (makes floodcore importable)
import floodcore

START = datetime(2026, 6, 1, 12, 0, 0)  # fixed, fictional start time
STEP_MIN = 5


def sensor(num, name, lat, lon, mount, road, warn, flood):
    return {
        "id": "DEMO-%02d" % num, "name": name, "lat": lat, "lon": lon,
        "mount_height_cm": mount, "road_level_cm": road,
        "warn_cm": warn, "flood_cm": flood, "stale_min": 30,
    }


def bump(t, peak, t_peak, width):
    """Smooth rise and fall of the water depth in cm."""
    return peak * math.exp(-(((t - t_peak) / width) ** 2))


def storm_plan():
    sensors = [
        sensor(1, "Demo Creek Crossing", 0.12, 0.21, 250, 60, 20, 45),
        sensor(2, "Demo Mill Road Crossing", 0.18, 0.34, 150, 40, 15, 35),
        sensor(3, "Demo Ridge Crossing", 0.33, 0.15, 250, 60, 20, 45),
        sensor(4, "Demo Meadow Crossing", 0.41, 0.38, 240, 60, 20, 45),
    ]
    plan = {
        "slots": 72,
        "depth": {  # sensor number: (peak, peak minute, width)
            1: (75, 320, 55), 2: (55, 330, 55),
            3: (12, 300, 60), 4: (38, 340, 60),
        },
        "battery": {1: 4.0, 2: 4.0, 3: 4.0, 4: 4.0},
        "drain_v": 0.1,
        "dropout": {4: (150, 190)},  # device off: no packets, no seq step
        "no_echo": {3: (100, 120)},  # burst of 0xFFFF readings
        "gap": {2: (60, 75)},  # slots not sent, seq still advances
        "spike": {2: 30},  # a 300 cm jump (PKT008)
        "range": {4: 20},  # distance above 450 cm (PKT007)
        "extras_at": (1, 45),  # bad length, version, CRC, sensor, duplicate
    }
    return sensors, plan


def calm_plan():
    sensors = [
        sensor(1, "Demo Creek Crossing", 0.12, 0.21, 250, 60, 20, 45),
        sensor(2, "Demo Ridge Crossing", 0.33, 0.15, 250, 60, 20, 45),
    ]
    plan = {
        "slots": 24,
        "depth": {1: (3, 60, 40), 2: (2, 60, 40)},
        "battery": {1: 4.0, 2: 4.0}, "drain_v": 0.1,
    }
    return sensors, plan


def fault_plan():
    sensors = [
        sensor(1, "Demo Creek Crossing", 0.12, 0.21, 250, 60, 20, 45),
        sensor(2, "Demo Mill Road Crossing", 0.18, 0.34, 150, 40, 15, 35),
        sensor(3, "Demo Ridge Crossing", 0.33, 0.15, 250, 60, 20, 45),
    ]
    plan = {
        "slots": 36,
        "depth": {1: (3, 60, 40), 2: (3, 60, 40), 3: (3, 60, 40)},
        "battery": {1: 4.0, 2: 3.5, 3: 4.0}, "drain_v": 0.0,
        "drain_v_by": {2: 0.4},
        "no_echo": {1: (120, 180)},
        "dropout": {3: (120, 180)},  # stops 60 min before the end
    }
    return sensors, plan


PLANS = {"storm": storm_plan, "calm": calm_plan, "fault": fault_plan}


def in_range(table, num, t):
    span = table.get(num)
    return span is not None and span[0] <= t < span[1]


def reading_set(rng, true_distance, no_echo):
    """Five raw readings with noise and rare lost echoes, then the filter."""
    raw = []
    for _ in range(5):
        if no_echo or rng.random() < 0.03:
            raw.append(floodcore.NO_ECHO)
        else:
            raw.append(true_distance + rng.randint(-1, 1))
    return floodcore.filter_readings(raw)


def line(t, sensor_id, packet):
    stamp = (START + timedelta(minutes=t)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return "%s %s %s" % (stamp, sensor_id, packet.hex())


def build(scenario, seed):
    """Return (sensors, log lines, csv rows) for a scenario."""
    sensors, plan = PLANS[scenario]()
    rng = random.Random(seed)
    seq = {s["id"]: 1000 + i for i, s in enumerate(sensors, 1)}
    lines = []
    rows = []
    slots = plan["slots"]
    for slot in range(slots):
        t = slot * STEP_MIN
        for i, s in enumerate(sensors, 1):
            if in_range(plan.get("dropout", {}), i, t):
                continue
            peak, t_peak, width = plan["depth"][i]
            true_depth = 2 + bump(t, peak, t_peak, width)
            true_distance = int(round(s["mount_height_cm"] - true_depth))
            drain = plan.get("drain_v_by", {}).get(i, plan["drain_v"])
            volts = plan["battery"][i] - drain * t / ((slots - 1) * STEP_MIN)
            dv = int(round(volts * 10))
            dist = reading_set(rng, true_distance, in_range(plan.get("no_echo", {}), i, t))
            note = ""
            if plan.get("spike", {}).get(i) == t:
                dist = min(450, true_distance + 300)
                note = "planted jump"
            if plan.get("range", {}).get(i) == t:
                dist = 500
                note = "planted out of range"
            sid = s["id"]
            if in_range(plan.get("gap", {}), i, t):
                seq[sid] += 1  # packet lost on the air
                continue
            pkt = floodcore.encode_packet(i, seq[sid], dist, dv)
            seq[sid] += 1
            lines.append(line(t, sid, pkt))
            true_d = max(0, s["mount_height_cm"] - true_distance)
            rows.append([
                lines[-1].split()[0], sid, seq[sid] - 1,
                "" if dist is None else dist, true_d, dv / 10.0, note,
            ])
            if plan.get("extras_at") == (i, t):
                lines.extend(extras(t, sid, i, pkt))
    return sensors, lines, rows


def extras(t, sid, num, good):
    """Planted bad packets: PKT001, PKT002, PKT003, PKT004, PKT005."""
    short = good[:7]
    old = floodcore.encode_packet(num, 1, 200, 40, ver=2)
    bad_crc = good[:7] + bytes([good[7] ^ 0xFF])
    stranger = floodcore.encode_packet(99, 1, 200, 40)
    return [
        line(t, sid, short),
        line(t, sid, old),
        line(t, sid, bad_crc),
        line(t, "DEMO-99", stranger),
        line(t, sid, good),
    ]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scenario", choices=sorted(PLANS), required=True)
    ap.add_argument("--out", required=True, help="output folder")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args(argv)
    try:
        sensors, lines, rows = build(args.scenario, args.seed)
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "packets.log"), "w", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        with open(os.path.join(args.out, "sensors.json"), "w", newline="\n") as f:
            json.dump(sensors, f, indent=2)
            f.write("\n")
        with open(os.path.join(args.out, "readings.csv"), "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["time", "sensor_id", "seq", "distance_cm",
                        "true_depth_cm", "battery_v", "note"])
            w.writerows(rows)
    except OSError as err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    print("wrote %d packet lines for scenario %s" % (len(lines), args.scenario))
    return 0


if __name__ == "__main__":
    sys.exit(main())
