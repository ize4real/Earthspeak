import csv
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from modules.gates_v1 import run as gates
from modules.voxaboxen_bridge import run as bridge

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
HEADER = "\t".join(bridge.COLUMNS) + "\n"


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.inputs = self.root / "inputs"
        shutil.copytree(FIXTURES, self.inputs)
        self.manifest = self.inputs / "gates_v1/mock_manifest.json"
        self.output = self.root / "runs"
        self.upstream = self.root / "upstream"
        self.upstream.mkdir()
        self.rid = "mock_crow_01"
        self.model = {"origin": "mock_fixture", "model": {
            "name": "Synthetic engineering fixture, NOT model inference",
            "source_url": "fixture", "code_license": "fixture", "checkpoint_license": "none",
            "review_record": "unit test", "training_data_and_overlap": "none; hand-written",
            "runtime": "test", "output_mode": "forward", "detection_threshold": .5,
            "classification_threshold": .5}}
        self.model_path = self.root / "model.json"
        self.write_json(self.model_path, self.model)
        self.table = self.upstream / f"peaks_pred_{self.rid}.txt"
        self.table.write_text(HEADER + "0.01\t0.22\tUnknown\t0.6\t0.2\n"
                              "0.05\t0.25\tmock_event\t0.8\t0.7\n"
                              "0.51\t0.725\tmock_event\t0.9\t0.9\n")

    def write_json(self, path, value):
        path.write_text(json.dumps(value), encoding="utf-8")

    def prepare(self, run_id="prep"):
        result = bridge.prepare(self.manifest, self.output, run_id, input_root=self.inputs)
        self.prep = self.output / run_id / "preparation.json"
        self.sha = gates.digest(self.prep)
        return result

    def collect(self, run_id="col", **kwargs):
        result = bridge.collect(self.prep, self.sha, self.model_path, self.upstream,
                                self.output, run_id, **kwargs)
        self.receipt = self.output / run_id / "receipt.json"
        self.predictions = self.output / run_id / "predictions"
        return result

    def compare(self, run_id="cmp"):
        return bridge.compare(self.prep, self.sha, self.receipt, gates.digest(self.receipt), self.predictions,
                              self.output, run_id)

    def test_prepare_csv_contains_audio_only(self):
        r = self.prepare()
        self.assertEqual(r["status"], "prepared")
        self.assertFalse(r["inference_executed"])
        with (self.prep.parent / "inference_info.csv").open() as f:
            reader = csv.DictReader(f)
            self.assertEqual(reader.fieldnames, ["fn", "audio_fp"])
            self.assertEqual(next(reader)["fn"], self.rid)
        self.assertEqual(r["recordings"][0]["split"], "exploratory")

    def test_mock_roundtrip_overlap_and_one_to_one(self):
        self.prepare()
        self.assertEqual(self.collect()["status"], "collected")
        r = self.compare()
        self.assertEqual(r["status"], "completed")
        self.assertEqual(r["origin"], "mock_fixture")
        self.assertEqual(r["comparison"]["detector"]["matched_count"], 2)
        self.assertEqual(r["comparison"]["detector"]["proposal_count"], 3)
        self.assertIsNone(r["comparison"]["detector"]["precision"])
        self.assertEqual(r["recordings"][0]["proposals"][0]["model_label"], "Unknown")
        self.assertEqual(r["recordings"][0]["proposals"][0]["origin"], "mock_fixture")

    def test_header_only_is_zero_not_missing(self):
        self.prepare()
        self.table.write_text(HEADER)
        self.assertEqual(self.collect()["status"], "collected")
        r = self.compare()
        self.assertEqual(r["comparison"]["detector"]["matched_count"], 0)
        self.assertEqual(r["comparison"]["detector"]["proposal_count"], 0)

    def test_missing_file_quarantined(self):
        self.prepare()
        self.collect()
        (self.predictions / f"{self.rid}.tsv").unlink()
        r = self.compare()
        self.assertEqual(r["metric_scope"], "withheld")
        self.assertIsNone(r["comparison"])
        self.assertEqual(r["coverage"]["quarantined"], 1)

    def test_missing_receipt_entry_quarantined(self):
        self.prepare()
        self.collect()
        receipt = json.loads(self.receipt.read_text())
        receipt["predictions"] = []
        self.write_json(self.receipt, receipt)
        r = self.compare()
        self.assertEqual(r["status"], "quarantine")
        self.assertIn("missing prediction", r["recordings"][0]["reason"])

    def test_file_tampered(self):
        self.prepare()
        self.collect()
        (self.predictions / f"{self.rid}.tsv").write_text(HEADER)
        self.assertEqual(self.compare()["status"], "quarantine")

    def test_receipt_pin(self):
        self.prepare()
        self.collect()
        r = bridge.compare(self.prep, self.sha, self.receipt, "0"*64,
                           self.predictions, self.output, "wrongpin")
        self.assertIn("receipt digest", r["reason"])

    def test_wrong_audio_hash(self):
        self.prepare()
        self.collect()
        receipt = json.loads(self.receipt.read_text())
        receipt["predictions"][0]["audio_sha256"] = "0"*64
        self.write_json(self.receipt, receipt)
        self.assertIn("audio hash", self.compare()["reason"])

    def test_preparation_pin_and_baseline_tampering(self):
        self.prepare()
        self.collect()
        original = self.sha
        self.sha = "0"*64
        self.assertIn("preparation digest", self.compare("badprep")["reason"])
        self.sha = original
        with (self.prep.parent / "baseline/report.json").open("a") as f:
            f.write(" ")
        self.assertIn("baseline report digest", self.compare("badbase")["reason"])

    def test_reject_training_splits(self):
        m = json.loads(self.manifest.read_text())
        m["recordings"][0]["split"] = "train"
        self.write_json(self.manifest, m)
        self.assertIn("audit", self.prepare()["reason"])

    def test_mock_predictions_rejected_on_real_kind(self):
        m = json.loads(self.manifest.read_text())
        m.update(kind="real", reference_origin="published_human")
        self.write_json(self.manifest, m)
        self.assertEqual(self.prepare()["status"], "prepared")
        self.assertIn("mock predictions", self.collect()["reason"])

    def test_reject_out_of_bounds_nonfinite_and_scores(self):
        self.prepare()
        for i, row in enumerate(["-0.01\t0.22\tx\t0.6\t0.2",
                                 "0.01\t200\tx\t0.6\t0.2",
                                 "nan\t0.22\tx\t0.6\t0.2",
                                 "0.01\t0.22\tx\t1.1\t0.2",
                                 "0.01\t0.22\tx\t0.6\tnan",
                                 "0.01\t0.22\tx\t0.6",
                                 "0.22\t0.22\tx\t0.6\t0.2"]):
            self.table.write_text(HEADER + row + "\n")
            self.assertEqual(self.collect(f"bad{i}")["status"], "quarantine")

    def test_quarantined_reference_does_not_produce_csv(self):
        (self.inputs / "gates_v1/mock_reference.tsv").write_text(
            "Begin Time (s)\tEnd Time (s)\tAnnotation\n0\t999\tx\n")
        self.assertEqual(self.prepare()["status"], "quarantine")
        self.assertFalse((self.prep.parent / "inference_info.csv").exists())

    def test_ambiguous_upstream_outputs(self):
        self.prepare()
        (self.upstream / f"peaks_pred_{self.rid}-fwd.txt").write_text(HEADER)
        self.assertIn("ambiguous", self.collect()["reason"])

    def test_forward_named_output(self):
        self.prepare()
        self.table.rename(self.upstream / f"peaks_pred_{self.rid}-fwd.txt")
        self.assertEqual(self.collect()["status"], "collected")

    def test_symlink_escape_and_traversal(self):
        self.prepare()
        self.collect()
        outside = self.root / "outside.tsv"
        p = self.predictions / f"{self.rid}.tsv"
        p.rename(outside)
        p.symlink_to(outside)
        self.assertEqual(self.compare()["status"], "quarantine")
        rec = json.loads(self.receipt.read_text())
        rec["predictions"][0]["file"] = "../outside.tsv"
        self.write_json(self.receipt, rec)
        self.assertIn("filename", self.compare("traversal")["reason"])

    def test_no_overwrite(self):
        self.prepare()
        with self.assertRaises(FileExistsError):
            self.prepare()

    def test_real_external_requires_dataset_inference_review(self):
        m = json.loads(self.manifest.read_text())
        m.update(kind="real", reference_origin="published_human")
        self.write_json(self.manifest, m)
        self.prepare()
        self.model["origin"] = "external_voxaboxen"
        self.model["model"].update(upstream_commit=bridge.UPSTREAM_COMMIT,
            use_scope="private_exploratory_inference", source_url=bridge.UPSTREAM,
            code_license_url=bridge.UPSTREAM + "/blob/main/LICENSE",
            checkpoint_license_url="https://example.org/review", checkpoint_sha256="0"*64,
            params_sha256="1"*64)
        self.write_json(self.model_path, self.model)
        self.assertEqual(self.collect()["status"], "quarantine")

    def test_partial_two_recordings_withholds_aggregate(self):
        m = json.loads(self.manifest.read_text())
        second = dict(m["recordings"][0], recording_id="mock_02", audio="../second.wav")
        shutil.copy(self.inputs / "mock_crow_01.wav", self.inputs / "second.wav")
        m["recordings"].append(second)
        self.write_json(self.manifest, m)
        self.prepare()
        (self.upstream / "peaks_pred_mock_02.txt").write_text(HEADER)
        self.assertEqual(self.collect()["status"], "collected")
        (self.predictions / "mock_02.tsv").unlink()
        r = self.compare()
        self.assertEqual(r["coverage"], {"expected": 2, "evaluated": 1, "quarantined": 1})
        self.assertIsNone(r["comparison"])

    def test_external_requires_reviewed_artifacts(self):
        self.prepare()
        self.model["origin"] = "external_voxaboxen"
        self.model["model"].update(upstream_commit=bridge.UPSTREAM_COMMIT,
            use_scope="private_exploratory_inference", source_url=bridge.UPSTREAM,
            code_license_url=bridge.UPSTREAM + "/blob/main/LICENSE",
            checkpoint_license_url="https://example.org/review", checkpoint_sha256="0"*64,
            params_sha256="1"*64)
        self.write_json(self.model_path, self.model)
        self.assertIn("checkpoint and params", self.collect()["reason"])
        cp = self.root / "dummy.pt"
        pp = self.root / "dummy.yaml"
        cp.write_bytes(b"not a checkpoint")
        pp.write_bytes(b"not model params")
        self.assertIn("artifact mismatch", self.collect("wrong", checkpoint=cp, params=pp)["reason"])


if __name__ == "__main__":
    unittest.main()
