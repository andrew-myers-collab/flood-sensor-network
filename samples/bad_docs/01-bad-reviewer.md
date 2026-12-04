---
Title: Build one sensor
Doc-ID: FSN-DOC-01 (placeholder)
Revision: A
Status: Reviewed
Hazard-Class: Low-voltage DC, lithium cell
Reviewed-By: none
Reviewed-Date: none
---

# Build one sensor

## Purpose

Build one sensor on a bench and read its packets on the serial console.

## Safety

WARNING: A lithium cell can catch fire if you cut, crush, or short it. Work on a hard table and keep the cell away from metal tools.

## Parts and tools

- P-001 ultrasonic range module
- P-002 CircuitPython board
- P-003 radio module (optional; the firmware has a stub)
- P-004 lithium cell with protection circuit
- P-005 divider resistors, 2 each
- P-006 sealed enclosure
- P-007 cable gland, 2 each
- P-009 desiccant pack
- Tools: small screwdriver, wire strippers, multimeter, USB cable

## Steps

1. Safety: Put on eye protection and clear the table of metal objects.
2. Install the CircuitPython release you choose on the board. Write the release number in your build notes.
3. Connect the range module to the trigger, echo, power, and ground pins named at the top of `firmware/code.py`.
4. Build the voltage divider with the two P-005 resistors. Connect the middle point to the battery pin.
5. Measure the divider output with the multimeter before you connect the cell.
6. Copy `firmware/code.py` to the board as `code.py`.
7. Copy `floodcore.py` and `sensor.json` to the board.
8. Connect the cell. The 3.7 V cell is the only power source.
9. Open the serial console. Look for lines that start with `PKT`.
10. Fit the board in the enclosure with the cable glands and the desiccant pack.

## Check your work

- A `PKT` line shows every 5 minutes. Each line has 16 hex characters.
- Point the sensor at a wall 100 cm away. Run `python tools/ingest.py` on a copy of the log and read the distance.
- Write down the difference between the tape measure and the sensor. Do not publish an accuracy figure from one test.

## If it does not work

- No `PKT` line: check that `floodcore.py` is on the board and read the error on the console.
- Distance is always none: check the trigger and echo pins and the module power.
- Battery value is wrong: check the divider and set `battery_divider` in `sensor.json`.

## References

- CircuitPython documentation (stable release): `digitalio`, `analogio`, `time`.
- `docs/03-calibration.md` for the mounting height.
