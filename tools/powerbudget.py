"""Print average current and runtime from sensor.json. Usage:
python tools/powerbudget.py sensor.json
Solar is not counted. The numbers in sensor.json are examples, not measurements.
Exit codes: 0 ok, 2 bad arguments or files.
"""
import argparse
import json
import sys

import common  # noqa: F401  (makes floodcore importable)
import floodcore

KEYS = ("sleep_mA", "active_mA", "active_s", "period_s", "capacity_mAh")


def runtime_days(capacity_mah, avg_ma):
    """Days of runtime. Use 80 percent of the rated capacity."""
    return capacity_mah * 0.8 / (avg_ma * 24)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("config")
    args = ap.parse_args(argv)
    try:
        with open(args.config, encoding="utf-8") as f:
            cfg = json.load(f)
        vals = {k: float(cfg[k]) for k in KEYS}
        if vals["period_s"] <= 0 or vals["active_s"] > vals["period_s"]:
            raise ValueError("need 0 < active_s <= period_s")
        avg = floodcore.power_average_ma(
            vals["sleep_mA"], vals["active_mA"], vals["active_s"], vals["period_s"])
        if avg <= 0:
            raise ValueError("average current must be above 0")
    except (OSError, ValueError, KeyError, TypeError) as err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    print("average_mA=%.3f runtime_days=%.1f" % (avg, runtime_days(vals["capacity_mAh"], avg)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
