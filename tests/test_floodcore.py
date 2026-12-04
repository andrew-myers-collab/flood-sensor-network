import unittest

import _paths  # noqa: F401
import floodcore as fc

CFG = {"mount_height_cm": 250, "warn_cm": 20, "flood_cm": 45}


def pkt(num=1, seq=1, dist=200, dv=39):
    return fc.encode_packet(num, seq, dist, dv)


def status(distance, trend=0.0, dv=39, none_run=0, prev=None):
    return fc.classify(CFG, distance, trend, dv, none_run, prev)


class TestCrc(unittest.TestCase):
    def test_empty_is_zero(self):
        self.assertEqual(fc.crc8(b""), 0x00)

    def test_single_byte(self):
        self.assertEqual(fc.crc8(b"\x01"), 0x07)

    def test_check_string(self):
        self.assertEqual(fc.crc8(b"123456789"), 0xF4)


class TestCodec(unittest.TestCase):
    def test_round_trip(self):
        d = fc.decode_packet(fc.encode_packet(7, 513, 321, 39))
        self.assertEqual(d["sensor_num"], 7)
        self.assertEqual(d["seq"], 513)
        self.assertEqual(d["distance_cm"], 321)
        self.assertEqual(d["battery_dv"], 39)

    def test_length_and_crc_position(self):
        p = pkt()
        self.assertEqual(len(p), 8)
        self.assertEqual(p[7], fc.crc8(p[:7]))

    def test_none_is_ffff(self):
        p = fc.encode_packet(1, 1, None, 39)
        self.assertEqual(p[4:6], b"\xff\xff")
        self.assertIsNone(fc.decode_packet(p)["distance_cm"])

    def test_big_endian(self):
        p = fc.encode_packet(1, 0x0102, 0x0304, 39)
        self.assertEqual(p[2:6], b"\x01\x02\x03\x04")

    def test_field_limits(self):
        for args in [(256, 1, 1, 1), (1, 65536, 1, 1), (1, 1, 65536, 1),
                     (1, 1, 1, 256), (-1, 1, 1, 1)]:
            with self.assertRaises(ValueError):
                fc.encode_packet(*args)
        fc.encode_packet(255, 65535, 65534, 255)


class TestPacketRules(unittest.TestCase):
    def setUp(self):
        self.ck = fc.PacketChecker({1: "DEMO-01"})

    def code(self, data, sid="DEMO-01"):
        with self.assertRaises(fc.PacketError) as cm:
            self.ck.check(data, sid)
        return cm.exception.code

    def test_pkt001_length(self):
        self.assertEqual(self.code(pkt()[:7]), "PKT001")

    def test_pkt002_version(self):
        self.assertEqual(self.code(fc.encode_packet(1, 1, 200, 39, ver=2)), "PKT002")

    def test_pkt003_crc(self):
        p = pkt()
        self.assertEqual(self.code(p[:7] + bytes([p[7] ^ 1])), "PKT003")

    def test_pkt004_unknown(self):
        self.assertEqual(self.code(pkt(num=9)), "PKT004")
        self.assertEqual(self.code(pkt(num=1), sid="DEMO-77"), "PKT004")

    def test_pkt005_duplicate(self):
        self.ck.check(pkt(seq=5))
        self.assertEqual(self.code(pkt(seq=5)), "PKT005")

    def test_pkt006_gap_accepts_and_counts(self):
        self.ck.check(pkt(seq=5))
        got = self.ck.check(pkt(seq=9))
        self.assertEqual(got["lost"], 3)
        self.assertEqual(self.ck.lost[1], 3)

    def test_pkt007_range(self):
        self.ck.check(pkt(seq=1, dist=450))
        self.assertEqual(self.code(pkt(seq=2, dist=451)), "PKT007")

    def test_pkt008_jump_rejected_once_then_agreed(self):
        self.ck.check(pkt(seq=1, dist=100))
        self.assertEqual(self.code(pkt(seq=2, dist=300)), "PKT008")
        got = self.ck.check(pkt(seq=3, dist=310))  # agrees within 20 cm
        self.assertEqual(got["distance_cm"], 310)

    def test_pkt008_spike_then_return(self):
        self.ck.check(pkt(seq=1, dist=100))
        self.assertEqual(self.code(pkt(seq=2, dist=300)), "PKT008")
        got = self.ck.check(pkt(seq=3, dist=102))
        self.assertEqual(got["distance_cm"], 102)


class TestFilter(unittest.TestCase):
    def test_median_of_five(self):
        self.assertEqual(fc.filter_readings([100, 103, 99, 140, 101]), 101)

    def test_drops_no_echo(self):
        self.assertEqual(fc.filter_readings([0xFFFF, 100, None, 102, 101]), 101)

    def test_fewer_than_three_is_none(self):
        self.assertIsNone(fc.filter_readings([0xFFFF, 0xFFFF, 100, 101, None]))


class TestStatus(unittest.TestCase):
    def test_normal(self):
        self.assertEqual(status(240), "normal")

    def test_rising_by_depth_and_trend(self):
        self.assertEqual(status(225), "rising")  # depth 25
        self.assertEqual(status(240, trend=5.1), "rising")

    def test_flooded(self):
        self.assertEqual(status(205), "flooded")  # depth 45

    def test_hysteresis_holds_flooded(self):
        self.assertEqual(status(208, prev="flooded"), "flooded")  # depth 42
        self.assertEqual(status(205 + 6, prev="flooded"), "rising")  # depth 39

    def test_fault_rules(self):
        self.assertEqual(status(None, none_run=3), "fault")
        self.assertEqual(status(240, dv=32), "fault")
        self.assertEqual(status(262), "fault")  # depth -12
        self.assertEqual(status(255), "normal")  # depth -5 clips to 0

    def test_short_no_echo_keeps_previous(self):
        self.assertEqual(status(None, none_run=2, prev="rising"), "rising")
        self.assertEqual(status(None, none_run=1), "unknown")


class TestTrend(unittest.TestCase):
    def test_slope(self):
        pts = [(0, 0), (5, 5), (10, 10)]
        self.assertAlmostEqual(fc.trend_cm_per_10min(pts), 10.0)

    def test_needs_three_points(self):
        self.assertEqual(fc.trend_cm_per_10min([(0, 0), (5, 50)]), 0.0)

    def test_uses_last_six(self):
        old = [(i, 100) for i in range(4)]
        new = [(10 + 5 * i, 2 * i) for i in range(6)]
        self.assertAlmostEqual(fc.trend_cm_per_10min(old + new), 4.0)


class TestStale(unittest.TestCase):
    def test_boundary(self):
        self.assertFalse(fc.is_stale(30, 30))
        self.assertTrue(fc.is_stale(30.1, 30))

    def test_depth_clip(self):
        self.assertEqual(fc.depth_cm(250, 260), 0)
        self.assertEqual(fc.depth_cm(250, 200), 50)


if __name__ == "__main__":
    unittest.main()
