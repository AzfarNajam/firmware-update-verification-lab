import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from freeze import protocol
from observe import evaluate
from emulator import preload, sha
from build_images import source_hash
from experiment import seed_pair

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "evidence/study-01"


class StudyTests(unittest.TestCase):
    def test_recorded_sources_and_control_evidence(self):
        env = json.loads((STUDY / "environment.json").read_text())
        self.assertEqual(source_hash(), env["manifest"]["source"])
        self.assertEqual(sha(ROOT / "protocol.json"), env["protocol_sha256"])
        for script, digest in env["scripts"].items():
            # The measurement harness can evolve independently of archived results.
            original = subprocess.check_output(
                ["git", "show", f"{env['base_commit']}:{script}"], cwd=ROOT)
            self.assertEqual(hashlib.sha256(original).hexdigest(), digest)
        for case, message in [("07", "Checksum failed"), ("08", "signature verification failed"),
                              ("09", "ESP_ERR_OTA_SMALL_SEC_VER"), ("10", "0.9-older")]:
            self.assertIn(message, (STUDY / f"logs/controls-{case}.log").read_text())

    def test_missing_boot_reports_emulator_status(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "test-seed1.log").write_text("no UART output\n")
            with patch("experiment.provision"), patch("experiment.launch", return_value={"status": "timeout"}):
                with self.assertRaisesRegex(RuntimeError, r"No boot event .*status=timeout"):
                    seed_pair(folder / "seed", folder, "test")

    def test_repeats_preserve_original_inputs_and_timeouts(self):
        original = {r["id"]: r for r in map(json.loads, (STUDY / "inventory.jsonl").read_text().splitlines())}
        self.assertEqual({k for k, v in original.items() if v["status"] == "timeout"},
                         {"main-04", "main-23"})
        extra = STUDY.parent / "supplement"
        records = [json.loads(s) for s in (extra / "inventory.jsonl").read_text().splitlines()]
        self.assertEqual([r["id"] for r in records], ["main-03", "main-04", "main-23", "main-24"])
        for rec in records:
            log = extra / (rec["id"] + ".log")
            self.assertEqual(sha(log), rec["log_sha256"])
            self.assertEqual(rec["initial"], original[rec["id"]]["initial"])
            self.assertEqual(evaluate(rec, log, protocol())["error"], "")

    def test_freeze_and_pairing(self):
        plan = json.loads((ROOT / "protocol.json").read_text())
        self.assertEqual(plan, protocol())
        self.assertEqual(len(plan["main"]), 60)
        self.assertEqual(len(plan["controls"]), 10)
        self.assertEqual(len(set(tuple(v) for v in plan["traces"].values())), 10)
        for t, gaps in plan["traces"].items():
            self.assertEqual(len(gaps), 100)
            for b in ("healthy", "silent", "delayed"):
                self.assertCountEqual([row[2] for row in plan["main"] if row[:2] == [b, t]], ["P0", "P1"])

    def test_slot_overflow(self):
        with self.assertRaises(ValueError):
            preload(Path("unused"), 0x200000, 10, b"x" * 11)

    def test_tool_error_cannot_count_as_rejection(self):
        record = dict(fixture="wrong", trace="fast1", policy="P1", reset="none", status="emulator_exit")
        row = evaluate(record, None, protocol())
        self.assertEqual(row["error"], "emulator_exit")
        self.assertEqual(row["decision"], "unknown")

    def test_replay_measured_evidence(self):
        inventory = (STUDY / "inventory.jsonl").read_text().splitlines()
        records = [json.loads(line) for line in inventory]
        plan = protocol()
        self.assertEqual(len(records), 102)
        for rec in records:
            with self.subTest(run=rec["id"]):
                log = STUDY / "logs" / (rec["id"] + ".log")
                row = evaluate(rec, log, plan)
                if rec["status"] != "ok":
                    self.assertEqual(row["error"], rec["status"])
                    self.assertIsNone(row["observed"])
                    self.assertEqual(row["decision"], "unknown")
                    continue
                self.assertEqual(row["error"], "")
                if rec["fixture"] == "delayed":
                    self.assertEqual(row["loss"], 5)
                    self.assertIsNone(row["correct_ms"])
                if rec["fixture"] == "silent" and rec["policy"] == "P1":
                    self.assertEqual((row["final_build"], row["observed"]), ("A", 100))

    def test_observer_uses_external_truth(self):
        rec = json.loads((STUDY / "inventory.jsonl").read_text().splitlines()[0])
        raw = (STUDY / "logs/pilot-01.log").read_text()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "uart.log"
            path.write_text(raw.replace("seen=100 count=100", "seen=100 count=99"))
            row = evaluate(rec, path, protocol())
            self.assertEqual(row["loss"], 1)
            self.assertEqual(row["error"], "unexpected_outcome")
            self.assertIsNone(row["correct_ms"])
            path.write_text(raw.replace("seen=100 count=100", "seen=99 count=99"))
            self.assertEqual(evaluate(rec, path, protocol())["error"], "unverified_service")
            path.write_text(raw.replace("LAB confirmed", "LAB missing"))
            self.assertTrue(evaluate(rec, path, protocol())["error"])
