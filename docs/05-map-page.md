---
Title: Map page
Doc-ID: FSN-DOC-05 (placeholder)
Revision: A
Status: Draft
Hazard-Class: Public information
Reviewed-By: none
Reviewed-Date: none
---

# Map page

## Purpose

Make the static map page from the packet log.

## Commands

1. Run `python tools/ingest.py samples/packets.log --sensors samples/sensors.json --out site/data.json --max-reject 10`.
2. Run `python tools/build_site.py site/data.json --out site/index.html`.
3. Open `site/index.html` in a browser.

## What the page shows

- A fixed banner at the top. Do not remove it.
- A scatter map with a shape and a text label for each status.
- A table that works with JavaScript off.
- A status of unknown for a sensor with old data. A stale sensor is never shown as normal.

## Before you publish

- Review the page text with local emergency staff.
- Make sure the page does not look like an official warning.
- Test the page with a screen reader and at phone width.
- Use only real coordinates that the site owner agrees to share. The sample data uses a fictional range.
