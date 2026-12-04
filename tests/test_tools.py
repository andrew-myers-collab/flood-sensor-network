import ast
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest

import _paths
import build_site
import common
import doclint
import floodcore
import ingest
import powerbudget
import simulate

ROOT = _paths.ROOT


def run_main(mod, argv):
    """Run a tool main() with its output captured. Return (code, stdout)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = mod.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


def make_sample(scenario, folder):
    run_main(simulate, ["--scenario", scenario, "--out", folder])
    return folder


class TestPowerBudget(unittest.TestCase):
    def test_average(self):
        self.assertAlmostEqual(floodcore.power_average_ma(0.5, 80, 4, 300), 1.56)

    def test_days(self):
        self.assertAlmostEqual(powerbudget.runtime_days(2000, 1.56), 2000 * 0.8 / (1.56 * 24))

    def test_cli_and_bad_file(self):
        code, out = run_main(powerbudget, [os.path.join(ROOT, "sensor.json")])
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "average_mA=1.560 runtime_days=42.7")
        self.assertEqual(run_main(powerbudget, ["missing.json"])[0], 2)


class TestIngestStorm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = make_sample("storm", cls.tmp.name)
        cls.out = os.path.join(cls.dir, "data.json")
        args = [os.path.join(cls.dir, "packets.log"), "--sensors",
                os.path.join(cls.dir, "sensors.json"), "--out", cls.out]
        cls.args = args
        cls.code, cls.text = run_main(ingest, args + ["--max-reject", "10"])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_counts(self):
        self.assertEqual(self.code, 0)
        self.assertEqual(self.text.splitlines()[0],
                         "packets=282 accepted=275 rejected=7 sensors=4")

    def test_every_reason_planted_and_counted(self):
        entries = ingest.read_log(os.path.join(self.dir, "packets.log"))
        sensors = ingest.load_sensors(os.path.join(self.dir, "sensors.json"))
        _, stats = ingest.run(entries, sensors)
        for code in ("PKT001", "PKT002", "PKT003", "PKT004", "PKT005", "PKT007", "PKT008"):
            self.assertEqual(stats["reasons"].get(code), 1, code)
        self.assertEqual(stats["lost"], 3)  # PKT006 gap accepted

    def test_default_max_reject_gives_exit_1(self):
        self.assertEqual(run_main(ingest, self.args)[0], 1)

    def test_final_statuses(self):
        with open(self.out, encoding="utf-8") as f:
            data = json.load(f)
        self.assertTrue(data["synthetic"])
        got = {s["id"]: s["status"] for s in data["sensors"]}
        self.assertEqual(got, {"DEMO-01": "flooded", "DEMO-02": "flooded",
                               "DEMO-03": "normal", "DEMO-04": "rising"})

    def test_committed_sample_matches_simulator(self):
        for name in ("packets.log", "readings.csv", "sensors.json"):
            # Text mode uses universal newlines, so CRLF checkouts compare equal.
            with open(os.path.join(ROOT, "samples", name), encoding="utf-8") as a, \
                    open(os.path.join(self.dir, name), encoding="utf-8") as b:
                self.assertEqual(a.read(), b.read(), name)

    def test_crlf_log_gives_same_result(self):
        with open(os.path.join(self.dir, "packets.log"), "rb") as f:
            raw = f.read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        crlf = os.path.join(self.dir, "crlf.log")
        with open(crlf, "wb") as f:
            f.write(raw)
        code, text = run_main(ingest, [crlf, "--sensors", self.args[2],
                                       "--out", os.path.join(self.dir, "crlf.json"),
                                       "--max-reject", "10"])
        self.assertEqual(text.splitlines()[0], "packets=282 accepted=275 rejected=7 sensors=4")

    def test_bad_arguments_exit_2(self):
        self.assertEqual(run_main(ingest, ["nofile.log", "--sensors", "x.json", "--out", "o.json"])[0], 2)
        self.assertEqual(run_main(ingest, [])[0], 2)


class TestScenarios(unittest.TestCase):
    def ingest(self, scenario):
        with tempfile.TemporaryDirectory() as tmp:
            make_sample(scenario, tmp)
            out = os.path.join(tmp, "d.json")
            code, text = run_main(ingest, [os.path.join(tmp, "packets.log"), "--sensors",
                                           os.path.join(tmp, "sensors.json"), "--out", out])
            with open(out, encoding="utf-8") as f:
                return code, text, {s["id"]: s for s in json.load(f)["sensors"]}

    def test_calm_is_clean_and_normal(self):
        code, text, sensors = self.ingest("calm")
        self.assertEqual(code, 0)
        self.assertTrue(all(s["status"] == "normal" for s in sensors.values()))

    def test_fault_scenario_fault_and_stale(self):
        _, _, sensors = self.ingest("fault")
        self.assertEqual(sensors["DEMO-01"]["status"], "fault")  # no echo run
        self.assertEqual(sensors["DEMO-02"]["status"], "fault")  # low battery
        self.assertEqual(sensors["DEMO-03"]["status"], "unknown")  # stale
        self.assertTrue(sensors["DEMO-03"]["stale"])

    def test_stale_never_normal(self):
        _, _, sensors = self.ingest("fault")
        self.assertNotEqual(sensors["DEMO-03"]["status"], "normal")

    def test_seed_changes_output_and_same_seed_repeats(self):
        a = simulate.build("storm", 7)[1]
        self.assertEqual(a, simulate.build("storm", 7)[1])
        self.assertNotEqual(a, simulate.build("storm", 8)[1])

    def test_simulate_bad_scenario_exit_2(self):
        self.assertEqual(run_main(simulate, ["--scenario", "nope", "--out", "x"])[0], 2)


class TestSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        make_sample("storm", cls.tmp.name)
        data = os.path.join(cls.tmp.name, "data.json")
        run_main(ingest, [os.path.join(cls.tmp.name, "packets.log"), "--sensors",
                          os.path.join(cls.tmp.name, "sensors.json"), "--out", data,
                          "--max-reject", "10"])
        cls.index = os.path.join(cls.tmp.name, "index.html")
        cls.code, cls.out = run_main(build_site, [data, "--out", cls.index])
        with open(cls.index, encoding="utf-8") as f:
            cls.html = f.read()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_banner(self):
        self.assertEqual(self.code, 0)
        self.assertIn(common.BANNER, self.html)
        self.assertEqual(self.out.strip(), "wrote " + self.index)

    def test_text_labels(self):
        for label in ("FLOODED", "RISING", "NORMAL"):
            self.assertIn("<strong>%s</strong>" % label, self.html)
        self.assertIn("DEMO-01 FLOODED", self.html)  # map label, not color alone

    def test_no_external_resources(self):
        self.assertNotRegex(self.html, r"(?i)<script")
        self.assertNotIn("http", self.html)
        self.assertNotRegex(self.html, r"(?i)<link|@import|src=")

    def test_bad_data_exit_2(self):
        self.assertEqual(run_main(build_site, ["missing.json", "--out", self.index])[0], 2)


class TestDocLint(unittest.TestCase):
    def setUp(self):
        self.ids = doclint.lint_parts(os.path.join(ROOT, "parts", "parts.csv"))[1]

    def test_each_bad_doc_has_exactly_its_defect(self):
        expected = {
            "01-bad-reviewer.md": "DOC002", "01-bad-section-order.md": "DOC003",
            "02-bad-no-warning.md": "DOC004", "03-bad-first-step.md": "DOC005",
            "04-bad-step-number.md": "DOC006", "01-bad-voltage.md": "DOC011",
        }
        folder = os.path.join(ROOT, "samples", "bad_docs")
        self.assertEqual(sorted(os.listdir(folder)), sorted(expected))
        for name, code in expected.items():
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                got = [c for c, _ in doclint.lint_text(name, f.read(), self.ids)]
            self.assertEqual(got, [code], name)

    def test_header_and_forbidden_words(self):
        codes = [c for c, _ in doclint.lint_text("05-x.md", "# no header\nUse the outlet.\n")]
        self.assertEqual(codes, ["DOC001", "DOC010"])
        for word in ("mains", "120 V", "230 V", "backfeed"):
            self.assertIn("DOC010", [c for c, _ in doclint.lint_text("05-x.md", "x " + word + " y")])

    def test_unknown_part_and_orphan_part(self):
        with open(os.path.join(ROOT, "docs", "01-build.md"), encoding="utf-8") as f:
            text = f.read()
        text = text.replace("P-009 desiccant", "P-099 desiccant")
        self.assertIn("DOC007", [c for c, _ in doclint.lint_text("01-build.md", text, self.ids)])
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "docs"))
            os.makedirs(os.path.join(tmp, "parts"))
            with open(os.path.join(tmp, "parts", "parts.csv"), "w") as f:
                f.write("part_id,name,spec,qty,unit,safety_note\nP-001,a,b,1,each,c\n")
            results = doclint.lint_dir(os.path.join(tmp, "docs"), os.path.join(tmp, "parts"))
            self.assertIn("DOC008", [r[1] for r in results])

    def test_parts_csv_defects(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "parts.csv")
            body = ("part_id,name,spec,qty,unit,safety_note\n"
                    "P-001,a,b,0,each,c\nP-001,a,b,1,each,c\nP-2,a,b,1,each,\nP-003,a,b\n")
            with open(path, "w") as f:
                f.write(body)
            found, _ = doclint.lint_parts(path)
            self.assertEqual({c for c, _ in found}, {"DOC009"})
            self.assertGreaterEqual(len(found), 4)

    def test_safety_banner_and_sensor_rules(self):
        self.assertIn("DOC012", [c for c, _ in doclint.lint_text("02-mounting-and-safety.md", "x")])
        self.assertIn("DOC013", [c for c, _ in doclint.lint_text("00-read-first.md", "x")])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sensor.json")
            with open(path, "w") as f:
                json.dump({"warn_cm": 50, "flood_cm": 45, "mount_height_cm": 250}, f)
            self.assertEqual([c for c, _ in doclint.lint_sensor(path)], ["DOC014"])

    def test_real_docs_have_zero_errors(self):
        results = doclint.lint_dir(os.path.join(ROOT, "docs"), os.path.join(ROOT, "parts"))
        self.assertEqual(results, [])
        code, _ = run_main(doclint, [os.path.join(ROOT, "docs"), os.path.join(ROOT, "parts")])
        self.assertEqual(code, 0)

    def test_cli_exit_codes(self):
        bad = os.path.join(ROOT, "samples", "bad_docs")
        self.assertEqual(run_main(doclint, [bad, os.path.join(ROOT, "parts")])[0], 1)
        self.assertEqual(run_main(doclint, ["nodir", "noparts"])[0], 2)


class TestProject(unittest.TestCase):
    def test_floodcore_imports_nothing_outside_stdlib(self):
        with open(os.path.join(ROOT, "floodcore.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        names = [a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        names += [n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
        self.assertEqual([n for n in names if n not in sys.stdlib_module_names], [])
        self.assertNotIn("dataclasses", names)
        self.assertNotIn("typing", names)

    def test_firmware_compiles(self):
        with open(os.path.join(ROOT, "firmware", "code.py"), encoding="utf-8") as f:
            compile(f.read(), "code.py", "exec")

    def test_readme_banner_first_and_no_mains_text(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            lines = [x for x in f.read().splitlines() if x.strip()]
        self.assertIn(common.README_BANNER, lines[0])
        for name in ("README.md", "sensor.json", "firmware/code.py", "floodcore.py"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                text = f.read()
            for pattern in doclint.FORBIDDEN:
                self.assertIsNone(re.search(pattern, text, re.IGNORECASE), (name, pattern))


if __name__ == "__main__":
    unittest.main()
