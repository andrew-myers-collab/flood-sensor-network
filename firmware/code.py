"""Sensor firmware for CircuitPython. It is thin on purpose.

Copy this file as code.py, plus floodcore.py and sensor.json, to the board.
Not tested on hardware. Check the pin names for your board before use.
"""
import analogio
import binascii
import board
import digitalio
import json
import time

import floodcore

TRIGGER_PIN = board.D5  # change for your board
ECHO_PIN = board.D6  # change for your board
BATTERY_PIN = board.A0  # battery through a voltage divider
READINGS = 5
READING_GAP_S = 0.1
TIMEOUT_NS = 30_000_000  # 30 ms is about 5 m of echo path


def measure_cm(trigger, echo):
    """One reading in cm, or None when no echo comes back."""
    trigger.value = True
    time.sleep(0.00001)
    trigger.value = False
    wait = time.monotonic_ns()
    while not echo.value:
        if time.monotonic_ns() - wait > TIMEOUT_NS:
            return None
    start = time.monotonic_ns()
    while echo.value:
        if time.monotonic_ns() - start > TIMEOUT_NS:
            return None
    # Sound at 343 m/s, no temperature correction. Echo time covers two trips.
    return int(round((time.monotonic_ns() - start) * 0.00001715))


def battery_dv(pin, divider):
    """Battery in tenths of a volt, limited to 0..255."""
    volts = pin.value * 3.3 / 65535 * divider
    return max(0, min(255, int(round(volts * 10))))


def send(data):
    """Radio stub. Replace it with a real radio driver and test it."""
    print("PKT", binascii.hexlify(data).decode())


def main():
    with open("/sensor.json") as f:
        cfg = json.load(f)
    trigger = digitalio.DigitalInOut(TRIGGER_PIN)
    trigger.direction = digitalio.Direction.OUTPUT
    echo = digitalio.DigitalInOut(ECHO_PIN)
    echo.direction = digitalio.Direction.INPUT
    battery = analogio.AnalogIn(BATTERY_PIN)
    seq = 0
    while True:
        readings = []
        for _ in range(READINGS):
            readings.append(measure_cm(trigger, echo))
            time.sleep(READING_GAP_S)
        distance = floodcore.filter_readings(readings)
        dv = battery_dv(battery, cfg["battery_divider"])
        send(floodcore.encode_packet(cfg["sensor_num"], seq, distance, dv))
        seq = (seq + 1) & 0xFFFF
        time.sleep(cfg["period_s"])


main()
