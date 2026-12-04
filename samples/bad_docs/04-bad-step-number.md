---
Title: Field test
Doc-ID: FSN-DOC-04 (placeholder)
Revision: A
Status: Draft
Hazard-Class: Water, roadway
Reviewed-By: none
Reviewed-Date: none
---

# Field test

## Purpose

Compare the sensor with a staff gauge for at least two weeks and tune the thresholds.

## Safety

WARNING: Never go to the crossing during a flood to read the gauge. Read it from dry ground only, and only in safe conditions.

## Parts and tools

- Tools: staff gauge, notebook or camera with a safe zoom, a computer with Python 3
- A mounted sensor from `02-mounting-and-safety.md`

## Steps

1. Safety: Decide how you will read the gauge from dry ground before the test starts.
2. Collect the packet log from the sensor every week.
3. Read the staff gauge at set times and write down the time and value.
4. Run `python tools/ingest.py` on the log and compare the depth with your gauge notes.
5. Note every packet that the reader rejects and the reason code.
6. Note every time the status was wrong, stale, or in fault.
8. Change `warn_cm` and `flood_cm` only after you review the notes with a second person.
9. Write the result in a test report. Add the real error figures that you measured.

## Check your work

- The test lasted at least two weeks.
- Each comparison has a time, a gauge value, and a sensor value.
- The report states what you measured and what you did not.

## If it does not work

- Many PKT003 rejects: check the cable, the radio link, and the power.
- Many PKT006 gaps: check the radio range and the battery.
- The sensor is often stale: check the battery and the period.

## References

- `README.md` for the packet rules.
- Human verification list in the project specification.
