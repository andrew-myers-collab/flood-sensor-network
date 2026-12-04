> **DRAFT. Demonstration only. Not an official warning. Not field tested.**

Demonstration with synthetic data. Not an official warning. Never drive through flood water: Turn Around, Don't Drown (public National Weather Service message).

# flood-sensor-network

[![ci](https://github.com/andrew-myers-collab/flood-sensor-network/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/flood-sensor-network/actions/workflows/ci.yml)

Low-water crossings flood quickly and people drive into them. This repository holds firmware for a low-cost ultrasonic water-level sensor, a tested Python core that turns raw readings into depth, trend, and status, and a static map page fed by synthetic data. Nobody has bench tested or field tested it. It makes no claim of accuracy or safety.

## Quick start

Python 3.12 or later. No packages to install.

```
python tools/simulate.py --scenario storm --out samples && python tools/ingest.py samples/packets.log --sensors samples/sensors.json --out site/data.json --max-reject 10 && python tools/build_site.py site/data.json --out site/index.html
```

Real output:

```
wrote 282 packet lines for scenario storm
packets=282 accepted=275 rejected=7 sensors=4
lost=3 reasons: PKT001=1 PKT002=1 PKT003=1 PKT004=1 PKT005=1 PKT007=1 PKT008=1
wrote site/index.html
```

Open `site/index.html` in a browser. Run the tests with `python -m unittest discover -s tests`.

The demo plants 7 bad packets and one sequence gap on purpose. `ingest.py` exits 1 when rejected packets exceed `--max-reject` (default 0), so the demo passes `--max-reject 10`.

Other tools:

- `python tools/powerbudget.py sensor.json` prints `average_mA=1.560 runtime_days=42.7` for the example values.
- `python tools/doclint.py docs parts` checks the build documents and `parts/parts.csv`.
- `python tools/simulate.py --scenario calm|fault --out DIR` makes the smaller scenarios. `--seed` changes the noise (default 7).

## Packet

The log has one line per packet: `ISO8601Z id hex`. The packet has 8 bytes.

| Byte | Field | Notes |
|------|-------|-------|
| 0 | `ver` | `0x01` |
| 1 | `sensor_num` | The digits of the id: `DEMO-01` is 1 |
| 2-3 | `seq` | Big-endian |
| 4-5 | `distance_cm` | Big-endian. `0xFFFF` means no echo |
| 6 | `battery_dV` | Tenths of a volt, 0 to 255 |
| 7 | `crc8` | Polynomial 0x07, initial 0x00, over bytes 0 to 6 |

Depth is `mount_height_cm - distance_cm`, clipped at 0.

Reject reasons: PKT001 bad length. PKT002 bad version. PKT003 CRC mismatch. PKT004 unknown sensor. PKT005 repeated sequence. PKT006 sequence gap (accepted, counted as `lost`). PKT007 distance above 450 cm. PKT008 jump above 100 cm in one step (rejected once, accepted if the next packet agrees within 20 cm).

## Status rules

The firmware takes 5 readings 100 ms apart, drops `0xFFFF`, and sends the median. Fewer than 3 valid readings give no echo.

| Status | Rule |
|--------|------|
| `fault` | No echo in 3 packets in a row, or battery below 3.3 V, or depth below -10 cm |
| `flooded` | `depth_cm >= flood_cm`. It clears only when depth is below `flood_cm - 5` |
| `rising` | `depth_cm >= warn_cm`, or trend above 5 cm per 10 min |
| `normal` | None of the above |
| `unknown` | The last accepted packet is older than `stale_min`. A stale sensor never shows `normal` |

Trend is the least squares slope over the last 6 accepted packets (at least 3 needed, else 0).

## Sample page

Real values from the demo, in the page table (the page also draws an SVG scatter map with one shape and one text label per status):

| ID | Name | Status | Depth (cm) | Trend (cm per 10 min) | Battery (V) | Updated (UTC) | Stale |
|----|------|--------|-----------|-----------------------|-------------|---------------|-------|
| DEMO-01 | Demo Creek Crossing | FLOODED | 52 | -9.03 | 3.9 | 2026-06-01T17:55:00Z | no |
| DEMO-02 | Demo Mill Road Crossing | FLOODED | 48 | -3.66 | 3.9 | 2026-06-01T17:55:00Z | no |
| DEMO-03 | Demo Ridge Crossing | NORMAL | 7 | -1.49 | 3.9 | 2026-06-01T17:55:00Z | no |
| DEMO-04 | Demo Meadow Crossing | RISING | 38 | -0.46 | 3.9 | 2026-06-01T17:55:00Z | no |

The page has a fixed banner, no script, no external font, and no external link. The table works with JavaScript off.

## Power budget

`avg_mA = (sleep_mA*(period_s-active_s) + active_mA*active_s)/period_s` and `days = capacity_mAh*0.8/(avg_mA*24)`. Solar is not counted. The numbers in `sensor.json` are examples. Nobody measured them. The firmware uses `time.sleep`, so the real sleep current must be measured on the board.

## Design notes

- One shared core. `floodcore.py` imports nothing, uses no `dataclasses` and no `typing`, and runs on CircuitPython and on plain Python 3. The gateway tools and the board use the same CRC, filter, and status code.
- No radio code. The firmware has a stub `send(data)` that prints the packet in hex. The gateway reads packets from a log file.
- The simulator uses `random.Random(seed)`. The same seed gives the same files. A test checks that the committed `samples/` match.
- `samples/bad_docs/` holds six documents with one defect each (DOC002, 003, 004, 005, 006, 011). The linter tests use them.
- CircuitPython release: not recorded. Write down the release you use at the bench test.
- CI (`.github/workflows/ci.yml`) comes from a shared template. The template has no artifact upload step, so CI does not upload `site/`.

## Limits

- Not bench tested, not field tested, not tested on a board. `firmware/code.py` is only compile-checked in the tests. Pin names are placeholders.
- No accuracy figure. The sensor has no temperature correction.
- A sensor reboot restarts the sequence number. The gateway counts that as a gap.
- No radio. The log has no timestamps from the sensor. A gateway must add time and id.
- The word lists in the doc linter and its tests name the forbidden words they detect. Docs, firmware, and README contain none of them.
- Human checks before any public use: bench test at 20, 100, and 250 cm; dead zone, beam, rain, web and foam effects; two weeks of field test against a staff gauge; radio range and loss; battery runtime and enclosure seal; mounting safety and owner permission; page review with local emergency staff, a screen reader, and a phone.

All data is synthetic. Coordinates are in a fictional range (lat 0.0 to 0.5, lon 0.0 to 0.5).

MIT License. See `LICENSE`.
