---
Title: Read first
Doc-ID: FSN-DOC-00 (placeholder)
Revision: A
Status: Draft
Hazard-Class: Water, roadway, low-voltage DC
Reviewed-By: none
Reviewed-Date: none
---

# Read first

Demonstration with synthetic data. Not an official warning. Never drive through flood water: Turn Around, Don't Drown (public National Weather Service message).

This repository is a draft. Nobody has bench tested or field tested it.

## What this is

- Firmware for a low-cost ultrasonic water-level sensor.
- A Python core that turns readings into depth, trend, and status.
- A simulator, a packet reader, and a static map page. All data in the repository is synthetic.

## What this is not

- It is not an official flood warning.
- It is not a measure of road safety.
- It has no accuracy figure. Nobody has measured one.

## Order of the documents

1. `01-build.md`: build one sensor on a bench.
2. `02-mounting-and-safety.md`: read this before you go near water or a road.
3. `03-calibration.md`: set the mounting height and thresholds.
4. `04-field-test.md`: compare the sensor with a staff gauge.
5. `05-map-page.md`: make the public page.

## Rules for every document

- Stay out of the roadway and out of flowing water.
- Do not use any building power supply. This project uses a battery only.
- Show the banner at the top of this file on every public page.
