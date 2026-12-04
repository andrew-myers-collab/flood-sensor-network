"""Check the build documents and the parts list. Usage:
python tools/doclint.py docs parts
Looks for sensor.json in the folder above docs (use --sensor to change).
Exit codes: 0 no findings, 1 findings, 2 bad arguments or files.
"""
import argparse
import csv
import json
import os
import re
import sys

import common

HEADER_KEYS = ("Title", "Doc-ID", "Revision", "Status", "Hazard-Class",
               "Reviewed-By", "Reviewed-Date")
SECTIONS = ["Purpose", "Safety", "Parts and tools", "Steps",
            "Check your work", "If it does not work", "References"]
PARTS_HEADER = ["part_id", "name", "spec", "qty", "unit", "safety_note"]
FORBIDDEN = [r"\bmains\b", r"\b120\s*V\b", r"\b230\s*V\b", r"\boutlet\b", r"\bbackfeed\b"]
PART_ID = re.compile(r"\bP-\d{3}\b")
STEP = re.compile(r"^(\d+)\.\s+(.*)")
VOLTS = re.compile(r"(\d+(?:\.\d+)?)\s*V\b")
SAFETY_FILE = "02-mounting-and-safety.md"
ROADWAY = "never stand in the roadway or flowing water"
PERMISSION = "get the owner's permission before mounting"


def parse(text):
    """Return (header dict, body lines). The header sits between --- lines."""
    lines = text.splitlines()
    header = {}
    body = lines
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                body = lines[i + 1:]
                break
            if ":" in lines[i]:
                key, _, value = lines[i].partition(":")
                header[key.strip()] = value.strip()
    return header, body


def sections(body):
    """Return a list of (heading, lines) for each level 2 heading."""
    out = []
    for line in body:
        if line.startswith("## "):
            out.append((line[3:].strip(), []))
        elif out:
            out[-1][1].append(line)
    return out


def lint_text(name, text, part_ids=None):
    """Return a list of (code, message) for one document."""
    found = []
    header, body = parse(text)
    missing = [k for k in HEADER_KEYS if k not in header]
    if missing:
        found.append(("DOC001", "header lacks " + ", ".join(missing)))
    if header.get("Status", "").lower() == "reviewed":
        who = header.get("Reviewed-By", "")
        when = header.get("Reviewed-Date", "")
        if not who or who.lower() == "none" or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", when):
            found.append(("DOC002", "reviewed needs a name and a date YYYY-MM-DD"))
    secs = sections(body)
    names = [s[0] for s in secs]
    by_name = dict(secs)
    numbered = name[:2] in ("01", "02", "03", "04")
    if numbered:
        if names != SECTIONS:
            found.append(("DOC003", "sections must be: " + ", ".join(SECTIONS)))
        safety = [x for x in by_name.get("Safety", []) if x.strip()]
        if not safety or not safety[0].startswith(("WARNING:", "CAUTION:")):
            found.append(("DOC004", "first line under Safety must start WARNING: or CAUTION:"))
        steps = [STEP.match(x.strip()) for x in by_name.get("Steps", [])]
        steps = [m for m in steps if m]
        if not steps or not steps[0].group(2).startswith("Safety:"):
            found.append(("DOC005", "first step must start with Safety:"))
        if [int(m.group(1)) for m in steps] != list(range(1, len(steps) + 1)):
            found.append(("DOC006", "steps must be numbered 1, 2, 3 with no gap"))
        if part_ids is not None:
            used = set(PART_ID.findall("\n".join(by_name.get("Parts and tools", []))))
            for pid in sorted(used - set(part_ids)):
                found.append(("DOC007", "part %s is not in parts.csv" % pid))
    for pattern in FORBIDDEN:
        if re.search(pattern, text, re.IGNORECASE):
            found.append(("DOC010", "forbidden word matches " + pattern))
    for line in by_name.get("Steps", []):
        if STEP.match(line.strip()):
            for m in VOLTS.finditer(line):
                if float(m.group(1)) > 6:
                    found.append(("DOC011", "voltage above 6 V in a step: " + m.group(0)))
    if name == SAFETY_FILE:
        low = text.lower()
        if ROADWAY not in low or PERMISSION not in low:
            found.append(("DOC012", "must say: never stand in the roadway or flowing "
                          "water; get the owner's permission before mounting"))
    if name == "00-read-first.md" and common.BANNER not in text:
        found.append(("DOC013", "banner text is missing"))
    return found


def lint_parts(path):
    """Return (findings, part id list) for parts.csv."""
    found = []
    ids = []
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    if not rows or rows[0] != PARTS_HEADER:
        return [("DOC009", "header must be " + ",".join(PARTS_HEADER))], ids
    for n, row in enumerate(rows[1:], 2):
        if len(row) != len(PARTS_HEADER):
            found.append(("DOC009", "line %d has %d fields" % (n, len(row))))
            continue
        pid, name, spec, qty, unit, note = (c.strip() for c in row)
        if not PART_ID.fullmatch(pid):
            found.append(("DOC009", "line %d bad part_id %r" % (n, pid)))
        elif pid in ids:
            found.append(("DOC009", "line %d duplicate part_id %s" % (n, pid)))
        ids.append(pid)
        if not (name and spec and unit and note):
            found.append(("DOC009", "line %d has an empty field" % n))
        if not qty.isdigit() or int(qty) < 1:
            found.append(("DOC009", "line %d qty must be a whole number above 0" % n))
        for pattern in FORBIDDEN:
            if re.search(pattern, ",".join(row), re.IGNORECASE):
                found.append(("DOC010", "line %d forbidden word %s" % (n, pattern)))
    return found, ids


def lint_sensor(path):
    """DOC014: warn_cm < flood_cm < mount_height_cm."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    items = data if isinstance(data, list) else [data]
    found = []
    for item in items:
        try:
            ok = item["warn_cm"] < item["flood_cm"] < item["mount_height_cm"]
        except (KeyError, TypeError):
            ok = False
        if not ok:
            who = item.get("id", "sensor") if isinstance(item, dict) else "item"
            found.append(("DOC014", who + ": need warn_cm < flood_cm < mount_height_cm"))
    return found


def lint_dir(docs, parts, sensor_path=None):
    """Return a list of (file, code, message)."""
    results = []
    parts_file = os.path.join(parts, "parts.csv")
    part_found, ids = lint_parts(parts_file)
    results += [("parts.csv", c, m) for c, m in part_found]
    files = sorted(f for f in os.listdir(docs) if f.endswith(".md"))
    used = set()
    for name in files:
        with open(os.path.join(docs, name), encoding="utf-8") as f:
            text = f.read()
        results += [(name, c, m) for c, m in lint_text(name, text, ids)]
        _, body = parse(text)
        used |= set(PART_ID.findall("\n".join(dict(sections(body)).get("Parts and tools", []))))
    if SAFETY_FILE not in files:
        results.append((SAFETY_FILE, "DOC012", "file is missing"))
    if "00-read-first.md" not in files:
        results.append(("00-read-first.md", "DOC013", "file is missing"))
    for pid in ids:
        if pid not in used:
            results.append(("parts.csv", "DOC008", "part %s is in no document" % pid))
    sensor_path = sensor_path or os.path.join(os.path.dirname(os.path.abspath(docs)), "sensor.json")
    if os.path.exists(sensor_path):
        results += [(os.path.basename(sensor_path), c, m) for c, m in lint_sensor(sensor_path)]
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("docs")
    ap.add_argument("parts")
    ap.add_argument("--sensor")
    args = ap.parse_args(argv)
    try:
        results = lint_dir(args.docs, args.parts, args.sensor)
    except (OSError, ValueError) as err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    for name, code, msg in results:
        print("%s: %s %s" % (name, code, msg))
    print("doclint: %d findings" % len(results))
    return 1 if results else 0


if __name__ == "__main__":
    sys.exit(main())
