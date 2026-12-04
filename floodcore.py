"""Shared flood sensor logic.

Runs on CircuitPython and on plain Python 3. It imports nothing.
It uses no dataclasses and no typing, so a board can run a copy.
"""

PKT_VERSION = 0x01
PKT_LEN = 8
NO_ECHO = 0xFFFF
MAX_RANGE_CM = 450
JUMP_CM = 100
JUMP_AGREE_CM = 20
HYSTERESIS_CM = 5
LOW_BATTERY_DV = 33  # 3.3 V in tenths of a volt
TREND_POINTS = 6
FAULT_NO_ECHO_RUN = 3
RISING_TREND = 5.0  # cm per 10 min

REASONS = {
    "PKT001": "bad length",
    "PKT002": "bad version",
    "PKT003": "CRC mismatch",
    "PKT004": "unknown sensor",
    "PKT005": "sequence repeated",
    "PKT006": "sequence gap",
    "PKT007": "distance out of range",
    "PKT008": "distance jump",
}


class PacketError(Exception):
    """A packet failed a check. The code attribute holds the reason."""

    def __init__(self, code, message=""):
        Exception.__init__(self, code + " " + message)
        self.code = code


def crc8(data):
    """CRC-8, polynomial 0x07, initial value 0x00."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def encode_packet(sensor_num, seq, distance_cm, battery_dv, ver=PKT_VERSION):
    """Build an 8-byte packet. A distance of None means no echo."""
    if distance_cm is None:
        distance_cm = NO_ECHO
    if not 0 <= ver <= 255:
        raise ValueError("version out of range")
    if not 0 <= sensor_num <= 255:
        raise ValueError("sensor_num out of range")
    if not 0 <= seq <= 0xFFFF:
        raise ValueError("seq out of range")
    if not 0 <= distance_cm <= 0xFFFF:
        raise ValueError("distance_cm out of range")
    if not 0 <= battery_dv <= 255:
        raise ValueError("battery_dv out of range")
    body = bytes(
        [
            ver,
            sensor_num,
            (seq >> 8) & 0xFF,
            seq & 0xFF,
            (distance_cm >> 8) & 0xFF,
            distance_cm & 0xFF,
            battery_dv,
        ]
    )
    return body + bytes([crc8(body)])


def decode_packet(data):
    """Check length, version and CRC. Return the fields as a dict."""
    data = bytes(data)
    if len(data) != PKT_LEN:
        raise PacketError("PKT001", "length " + str(len(data)))
    if data[0] != PKT_VERSION:
        raise PacketError("PKT002", "version " + str(data[0]))
    if crc8(data[:7]) != data[7]:
        raise PacketError("PKT003", "CRC mismatch")
    distance = (data[4] << 8) | data[5]
    if distance == NO_ECHO:
        distance = None
    return {
        "ver": data[0],
        "sensor_num": data[1],
        "seq": (data[2] << 8) | data[3],
        "distance_cm": distance,
        "battery_dv": data[6],
    }


def filter_readings(readings):
    """Median of the valid readings. Return None if fewer than 3 are valid."""
    valid = sorted(r for r in readings if r is not None and r != NO_ECHO)
    count = len(valid)
    if count < 3:
        return None
    mid = count // 2
    if count % 2:
        return valid[mid]
    return (valid[mid - 1] + valid[mid]) // 2


def depth_raw(mount_height_cm, distance_cm):
    """Depth with no clipping. It can be negative."""
    return mount_height_cm - distance_cm


def depth_cm(mount_height_cm, distance_cm):
    """Water depth, clipped at 0."""
    return max(0, depth_raw(mount_height_cm, distance_cm))


def trend_cm_per_10min(points):
    """Least squares slope over the last 6 points of (minutes, depth_cm).

    Fewer than 3 points give 0.0.
    """
    pts = list(points)[-TREND_POINTS:]
    n = len(pts)
    if n < 3:
        return 0.0
    mean_t = sum(p[0] for p in pts) / n
    mean_d = sum(p[1] for p in pts) / n
    den = sum((p[0] - mean_t) ** 2 for p in pts)
    if den == 0:
        return 0.0
    num = sum((p[0] - mean_t) * (p[1] - mean_d) for p in pts)
    return num / den * 10.0


def classify(cfg, distance_cm, trend, battery_dv, none_run, prev):
    """Return normal, rising, flooded, fault or unknown.

    cfg holds mount_height_cm, warn_cm and flood_cm.
    prev is the last status, used for the flooded hysteresis.
    """
    if none_run >= FAULT_NO_ECHO_RUN or battery_dv < LOW_BATTERY_DV:
        return "fault"
    if distance_cm is None:
        return prev if prev else "unknown"
    raw = depth_raw(cfg["mount_height_cm"], distance_cm)
    if raw < -10:
        return "fault"
    depth = max(0, raw)
    if depth >= cfg["flood_cm"]:
        return "flooded"
    if prev == "flooded" and depth >= cfg["flood_cm"] - HYSTERESIS_CM:
        return "flooded"
    if depth >= cfg["warn_cm"] or trend > RISING_TREND:
        return "rising"
    return "normal"


def is_stale(age_min, stale_min):
    """True when the last accepted packet is older than stale_min."""
    return age_min > stale_min


def power_average_ma(sleep_ma, active_ma, active_s, period_s):
    """Average current in mA over one period."""
    return (sleep_ma * (period_s - active_s) + active_ma * active_s) / period_s


class PacketChecker:
    """Apply the packet rules PKT001 to PKT008, one sensor at a time.

    known maps sensor_num to sensor id.
    """

    def __init__(self, known):
        self.known = known
        self.state = {}
        self.lost = {}

    def check(self, data, sensor_id=None):
        """Return the decoded packet plus a lost count. Raise PacketError."""
        pkt = decode_packet(data)
        num = pkt["sensor_num"]
        if num not in self.known or (
            sensor_id is not None and self.known[num] != sensor_id
        ):
            raise PacketError("PKT004", "unknown sensor " + str(num))
        st = self.state.get(num)
        if st is None:
            st = {"seq": None, "dist": None, "pending": None}
            self.state[num] = st
            self.lost[num] = 0
        lost = 0
        if st["seq"] is not None:
            if pkt["seq"] == st["seq"]:
                raise PacketError("PKT005", "sequence repeated")
            lost = (pkt["seq"] - st["seq"] - 1) & 0xFFFF
        st["seq"] = pkt["seq"]
        self.lost[num] += lost
        pkt["lost"] = lost
        dist = pkt["distance_cm"]
        if dist is not None:
            if dist > MAX_RANGE_CM:
                raise PacketError("PKT007", "distance " + str(dist))
            last = st["dist"]
            if last is not None and abs(dist - last) > JUMP_CM:
                pend = st["pending"]
                if pend is None or abs(dist - pend) > JUMP_AGREE_CM:
                    st["pending"] = dist
                    raise PacketError("PKT008", "jump to " + str(dist))
            st["pending"] = None
            st["dist"] = dist
        return pkt
