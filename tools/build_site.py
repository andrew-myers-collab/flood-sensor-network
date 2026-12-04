"""Write one static map page from data.json. Usage:
python tools/build_site.py site/data.json --out site/index.html
The page has no script, no external font and no external link.
Exit codes: 0 ok, 2 bad arguments or files.
"""
import argparse
import html
import json
import os
import sys

import common

LABELS = {
    "normal": "NORMAL", "rising": "RISING", "flooded": "FLOODED",
    "fault": "FAULT", "unknown": "UNKNOWN",
}
COLORS = {
    "normal": "#1f6fa8", "rising": "#b87400", "flooded": "#b3261e",
    "fault": "#6b2f8f", "unknown": "#555555",
}
KEYS = ("id", "name", "lat", "lon", "depth_cm", "status",
        "trend_cm_per_10min", "battery_v", "updated", "stale")
W, H, PAD = 640, 380, 70


def esc(value):
    return html.escape(str(value), quote=True)


def marker(status, x, y):
    """A shape for each status, so color is never the only cue."""
    c = COLORS[status]
    if status == "normal":
        return '<circle cx="%.1f" cy="%.1f" r="9" fill="%s"/>' % (x, y, c)
    if status == "rising":
        pts = "%.1f,%.1f %.1f,%.1f %.1f,%.1f" % (x, y - 11, x - 10, y + 8, x + 10, y + 8)
        return '<polygon points="%s" fill="%s"/>' % (pts, c)
    if status == "flooded":
        return '<rect x="%.1f" y="%.1f" width="18" height="18" fill="%s"/>' % (x - 9, y - 9, c)
    if status == "fault":
        pts = "%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f" % (
            x, y - 11, x + 11, y, x, y + 11, x - 11, y)
        return '<polygon points="%s" fill="%s"/>' % (pts, c)
    return '<circle cx="%.1f" cy="%.1f" r="8" fill="#fff" stroke="%s" stroke-width="3"/>' % (x, y, c)


def scale(values, size):
    lo, hi = min(values), max(values)
    if hi == lo:
        return lambda v: size / 2.0
    return lambda v: PAD + (v - lo) / (hi - lo) * (size - 2 * PAD)


def svg_map(sensors):
    sx = scale([s["lon"] for s in sensors], W)
    sy_inner = scale([s["lat"] for s in sensors], H)
    parts = [
        '<svg viewBox="0 0 %d %d" width="100%%" role="img" '
        'aria-labelledby="mapt">' % (W, H),
        '<title id="mapt">Scatter map of sensor positions. '
        'The table below lists the same sensors.</title>',
        '<rect x="1" y="1" width="%d" height="%d" fill="#f4f6f8" stroke="#888"/>' % (W - 2, H - 2),
        '<text x="8" y="%d" font-size="11">lat up, lon right (synthetic range)</text>' % (H - 8),
    ]
    for s in sensors:
        x = sx(s["lon"])
        y = H - sy_inner(s["lat"]) if len({t["lat"] for t in sensors}) > 1 else H / 2.0
        label = "%s %s" % (s["id"], LABELS[s["status"]])
        parts.append(marker(s["status"], x, y))
        anchor = "end" if x > W * 0.7 else "start"
        dx = -14 if anchor == "end" else 14
        parts.append('<text x="%.1f" y="%.1f" font-size="12" text-anchor="%s">%s</text>'
                     % (x + dx, y + 4, anchor, esc(label)))
    parts.append("</svg>")
    return "\n".join(parts)


def legend():
    items = []
    for i, status in enumerate(LABELS):
        items.append('<svg width="24" height="24" viewBox="-12 -12 24 24" aria-hidden="true">%s</svg>'
                     '<span>%s</span>' % (marker(status, 0, 0), LABELS[status]))
    return '<p class="legend">%s</p>' % " ".join(items)


def fmt(value, suffix=""):
    return "n/a" if value is None else esc(value) + suffix


def table(sensors):
    rows = []
    for s in sensors:
        rows.append(
            "<tr><td>%s</td><td>%s</td><td><strong>%s</strong></td><td>%s</td>"
            "<td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                esc(s["id"]), esc(s["name"]), LABELS[s["status"]],
                fmt(s["depth_cm"]), fmt(s["trend_cm_per_10min"]),
                fmt(s["battery_v"]), fmt(s["updated"]),
                "yes" if s["stale"] else "no"))
    head = ("<tr><th scope=\"col\">ID</th><th scope=\"col\">Name</th>"
            "<th scope=\"col\">Status</th><th scope=\"col\">Depth (cm)</th>"
            "<th scope=\"col\">Trend (cm per 10 min)</th>"
            "<th scope=\"col\">Battery (V)</th><th scope=\"col\">Updated (UTC)</th>"
            "<th scope=\"col\">Stale</th></tr>")
    return ('<div class="scroll"><table><caption>Sensor status (synthetic data)</caption>'
            "<thead>%s</thead><tbody>%s</tbody></table></div>" % (head, "".join(rows)))


def page(data):
    sensors = data["sensors"]
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Flood sensor demonstration map (synthetic data)</title>
<style>
body{font-family:system-ui,sans-serif;margin:0 auto;max-width:60rem;padding:1rem;line-height:1.4}
.banner{border:3px solid #000;background:#fff3cd;padding:.75rem;font-weight:bold}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%%}
th,td{border:1px solid #888;padding:.35rem;text-align:left}
.legend span{margin:0 1rem 0 .25rem}
.legend svg{vertical-align:middle}
</style>
</head>
<body>
<div class="banner" role="note">%s</div>
<h1>Flood sensor demonstration map</h1>
<p>Data generated %s (UTC). All data is synthetic.</p>
%s
%s
%s
</body>
</html>
""" % (html.escape(common.BANNER, quote=False), esc(data["generated"]),
       svg_map(sensors), legend(), table(sensors))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("data")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        with open(args.data, encoding="utf-8") as f:
            data = json.load(f)
        sensors = data["sensors"]
        if not sensors:
            raise ValueError("no sensors in data file")
        for s in sensors:
            missing = [k for k in KEYS if k not in s]
            if missing or s["status"] not in LABELS:
                raise ValueError("bad sensor entry %s" % s.get("id", "?"))
        folder = os.path.dirname(args.out)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(page(data))
    except (OSError, ValueError, KeyError, TypeError) as err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    print("wrote %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
