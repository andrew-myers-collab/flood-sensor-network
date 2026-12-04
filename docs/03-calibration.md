---
Title: Calibration
Doc-ID: FSN-DOC-03 (placeholder)
Revision: A
Status: Draft
Hazard-Class: Water, roadway
Reviewed-By: none
Reviewed-Date: none
---

# Calibration

## Purpose

Set the mounting height and the thresholds in `sensor.json`.

## Safety

CAUTION: Wrong thresholds can show a flooded crossing as normal. Treat all values as draft until a field test shows they fit your site.

## Parts and tools

- Tools: steel tape measure, notebook, a computer with Python 3
- A sensor mounted as in `02-mounting-and-safety.md`

## Steps

1. Safety: Take all measurements from dry ground beside the road. Never stand in the roadway or flowing water.
2. Measure the distance from the probe face to the dry channel bed. Write it down.
3. Set `mount_height_cm` in `sensor.json` to that distance.
4. Set `warn_cm` below `flood_cm`. Set `flood_cm` below `mount_height_cm`.
5. Run `python tools/doclint.py docs parts`. The lint checks the order of the three values.
6. Run `python tools/powerbudget.py sensor.json` and write down the result.
7. Copy the same values to the gateway `sensors.json` entry for this sensor.

## Check your work

- The lint reports no DOC014 finding.
- The `sensors.json` entry and the `sensor.json` file hold the same numbers.
- You have a note of the real distance and the sensor reading at one dry moment.

## If it does not work

- DOC014 appears: check that `warn_cm < flood_cm < mount_height_cm`.
- The reading changes with no water change: check for a web, a leaf, or foam in the beam.

## References

- `tools/powerbudget.py` for the runtime formula.
- The example numbers in `sensor.json` are not measured values.
