"""Decode packets from a log, apply floodcore, write the map data. Usage:
python tools/ingest.py samples/packets.log --sensors samples/sensors.json --out site/data.json
Log lines look like: 2026-06-01T12:00:00Z DEMO-01 0101040a00f0280d
Exit codes: 0 ok, 1 too many rejected packets, 2 bad arguments or files.
"""
import argparse
import json
import os
import sys
from datetime import datetime

import common
import floodcore

TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def load_sensors(path):
    with open(path, encoding="utf-8") as f:
        sensors = json.load(f)
    if not isinstance(sensors, list) or not sensors:
        raise ValueError("sensors file must hold a non-empty list")
    for s in sensors:
        missing = [k for k in common.REQUIRED_SENSOR_KEYS if k not in s]
        if missing:
            raise ValueError("sensor %s lacks %s" % (s.get("id", "?"), missing))
    return sensors


def sensor_num(sensor_id):
    """DEMO-01 has number 1. The number is the digits after the last dash."""
    return int(sensor_id.rsplit("-", 1)[-1])


def read_log(path):
    """Return a list of (time, id, hex) tuples. Time is None for bad lines."""
    entries = []
    with open(path, encoding="utf-8") as f:
        for raw in f:
            text = raw.strip()
            if not text or text.startswith("#"):
                continue
            parts = text.split()
            if len(parts) != 3:
                entries.append((None, None, text))
                continue
            try:
                when = datetime.strptime(parts[0], TIME_FORMAT)
            except ValueError:
                entries.append((None, parts[1], parts[2]))
                continue
            entries.append((when, parts[1], parts[2]))
    return entries


def run(entries, sensors, now=None):
    """Apply the packet rules and status rules. Return (data, stats)."""
    known = {sensor_num(s["id"]): s["id"] for s in sensors}
    checker = floodcore.PacketChecker(known)
    state = {
        s["id"]: {"points": [], "none_run": 0, "status": None, "last": None,
                  "distance": None, "dv": None}
        for s in sensors
    }
    by_id = {s["id"]: s for s in sensors}
    reasons = {}
    accepted = 0
    stamps = [e[0] for e in entries if e[0] is not None]
    t0 = min(stamps) if stamps else None
    for when, sid, hexstr in entries:
        try:
            if when is None:
                raise floodcore.PacketError("PKT001", "bad log line")
            try:
                data = bytes.fromhex(hexstr)
            except ValueError:
                raise floodcore.PacketError("PKT001", "not hex")
            pkt = checker.check(data, sid)
        except floodcore.PacketError as err:
            reasons[err.code] = reasons.get(err.code, 0) + 1
            continue
        accepted += 1
        st = state[sid]
        cfg = by_id[sid]
        minutes = (when - t0).total_seconds() / 60.0
        dist = pkt["distance_cm"]
        if dist is None:
            st["none_run"] += 1
        else:
            st["none_run"] = 0
            st["points"].append(
                (minutes, floodcore.depth_cm(cfg["mount_height_cm"], dist))
            )
        trend = floodcore.trend_cm_per_10min(st["points"])
        st["status"] = floodcore.classify(
            cfg, dist, trend, pkt["battery_dv"], st["none_run"], st["status"]
        )
        st["last"] = when
        st["distance"] = dist
        st["dv"] = pkt["battery_dv"]
        st["trend"] = trend
    if now is None:
        if not stamps:
            raise ValueError("no valid timestamps; pass --now")
        now = max(stamps)
    out = []
    for s in sensors:
        st = state[s["id"]]
        seen = st["last"] is not None
        age = (now - st["last"]).total_seconds() / 60.0 if seen else None
        stale = True if not seen else floodcore.is_stale(age, s["stale_min"])
        depth = None
        if seen and st["distance"] is not None:
            depth = floodcore.depth_cm(s["mount_height_cm"], st["distance"])
        out.append({
            "id": s["id"], "name": s["name"], "lat": s["lat"], "lon": s["lon"],
            "depth_cm": depth,
            "status": "unknown" if stale else st["status"],
            "trend_cm_per_10min": round(st.get("trend", 0.0), 2),
            "battery_v": round(st["dv"] / 10.0, 1) if seen else None,
            "updated": st["last"].strftime(TIME_FORMAT) if seen else None,
            "stale": stale,
        })
    data = {
        "generated": now.strftime(TIME_FORMAT),
        "synthetic": True,
        "sensors": out,
    }
    stats = {
        "packets": len(entries), "accepted": accepted,
        "rejected": len(entries) - accepted, "sensors": len(sensors),
        "reasons": reasons, "lost": sum(checker.lost.values()),
    }
    return data, stats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("log")
    ap.add_argument("--sensors", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-reject", type=int, default=0)
    ap.add_argument("--now", help="override time, format 2026-06-01T12:00:00Z")
    args = ap.parse_args(argv)
    try:
        sensors = load_sensors(args.sensors)
        entries = read_log(args.log)
        now = datetime.strptime(args.now, TIME_FORMAT) if args.now else None
        data, stats = run(entries, sensors, now)
        folder = os.path.dirname(args.out)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
    except (OSError, ValueError, KeyError) as err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    print("packets=%d accepted=%d rejected=%d sensors=%d" % (
        stats["packets"], stats["accepted"], stats["rejected"], stats["sensors"]))
    codes = " ".join("%s=%d" % kv for kv in sorted(stats["reasons"].items()))
    print("lost=%d reasons: %s" % (stats["lost"], codes or "none"))
    return 1 if stats["rejected"] > args.max_reject else 0


if __name__ == "__main__":
    sys.exit(main())
