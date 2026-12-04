"""Shared helpers for the tools. Makes floodcore importable."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

BANNER = (
    "Demonstration with synthetic data. Not an official warning. "
    "Never drive through flood water: Turn Around, Don't Drown "
    "(public National Weather Service message)."
)
README_BANNER = "DRAFT. Demonstration only. Not an official warning. Not field tested."
REQUIRED_SENSOR_KEYS = (
    "id", "name", "lat", "lon", "mount_height_cm",
    "road_level_cm", "warn_cm", "flood_cm", "stale_min",
)
