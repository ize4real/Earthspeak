"""No external network or real recordings; exercise orchestration and safety controls."""
import array
import copy
import hashlib
import json
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

from modules.dataset_pipeline import run as pipeline


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.out = self.root / "runs"
        wav = self.source / "test.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
            w.writeframes(array.array("h", [1000] * 8000).tobytes())
        (self.source / "ref.tsv").write_text("Begin Time (s)\tEnd Time (s)\tAnnotation\n0.1\t0.6\tfixture\n")
        self.item = dict(id="fixture", version="01", title="Synthetic corvid test", keywords=["crow"],
            status="approved", kind="synthetic", reference_origin="mock", annotation_scope="partial",
            source_url="https://example.org/fixture", citation="Synthetic test only", license="fixture",
            license_url="https://example.org/license", target_scope="mock acoustic events",
            approval=dict(scope="private_exploratory_gate_qa", basis="test fixture only", review_record="unit-test",
                          evidence=["https://example.org/license"]),
            source={"files": [self.file("test.wav"), self.file("ref.tsv")]},
            adapter="paired_wav_tsv_v1",
            recordings=[dict(recording_id="r1", session_id="s1", species_taxon="mock",
                audio="test.wav", annotations="ref.tsv", format="raven", split="exploratory")])
        self.catalog = self.root / "catalog.json"
        self.save()

    def file(self, name, remote=False):
        data = (self.source / name).read_bytes()
        f = dict(file=name, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        if remote:
            f.update(remote_path="demo/" + name, git_blob=pipeline.git_blob(data))
        return f

    def save(self):
        pending = dict(id="pending", title="Crow dataset candidate", status="pending",
                       keywords=["crow", "corvid"], source_url="https://example.org/pending")
        self.catalog.write_text(json.dumps({"schema_version": 1, "datasets": [self.item, pending]}))

    def run_it(self, run_id="run", **kwargs):
        return pipeline.run_pipeline(self.catalog, kwargs.pop("dataset_id", "fixture"),
            self.out, run_id, local=kwargs.pop("local", self.source),
            trusted_catalog_sha256=kwargs.pop("trusted_catalog_sha256", pipeline.gates.digest(self.catalog)), **kwargs)

    def test_native_pair_full_workflow(self):
        result = self.run_it()
        self.assertEqual(result["status"], "accepted_reference")
        self.assertEqual(result["result_status"], "inconclusive")
        self.assertEqual(result["gate_runs"]["references"]["reference_count"], 1)
        self.assertEqual([x["status"] for x in result["acquisition"]], ["verified", "verified"])
        self.assertEqual((self.out / "run/source/ref.tsv").read_bytes(), (self.source / "ref.tsv").read_bytes())
        self.assertEqual((self.out / "run/derived/ref.tsv").read_bytes(), (self.source / "ref.tsv").read_bytes())
        self.assertTrue((self.out / "run/gates/references/report.json").exists())
        self.assertEqual(result["events"][-1]["status"], "accepted_reference")

    def test_pending_blocks_before_io(self):
        result = self.run_it(dataset_id="pending")
        self.assertEqual(result["status"], "quarantine")
        self.assertEqual(result["acquisition"], [])
        self.assertFalse((self.out / "run/source").exists())

    def test_invalid_approval_scope_blocks(self):
        self.item["approval"]["scope"] = "public_redistribution"
        self.save()
        result = self.run_it()
        self.assertEqual(result["status"], "quarantine")
        self.assertEqual(result["events"][-2]["stage"], "approval")

    def test_tampering_preserved_no_normalization(self):
        (self.source / "ref.tsv").write_text("corrupted data")
        result = self.run_it()
        self.assertEqual(result["status"], "quarantine")
        self.assertEqual(result["acquisition"][-1]["status"], "failed")
        self.assertEqual((self.out / "run/source/ref.tsv").read_text(), "corrupted data")
        self.assertFalse((self.out / "run/derived").exists())

    def test_invalid_boundary_gate_quarantines(self):
        (self.source / "ref.tsv").write_text("Begin Time (s)\tEnd Time (s)\tAnnotation\n0.1\t999\tfixture\n")
        self.item["source"]["files"][1] = self.file("ref.tsv")
        self.save()
        result = self.run_it()
        self.assertEqual(result["status"], "quarantine")
        self.assertEqual(result["gate_runs"]["references"]["quarantined_recordings"], ["r1"])
        self.assertEqual(result["gate_runs"]["references"]["result_status"], "invalid")

    def test_pinned_incomplete_pcm_quarantines_pipeline(self):
        # Matching checksums prove identity, not audio validity.
        audio = self.source / "test.wav"
        with wave.open(str(audio), "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(8000)
            w.writeframes(array.array("h", [1000, 1000, 1000]).tobytes())
        self.item["source"]["files"][0] = self.file("test.wav")
        self.save()
        result = self.run_it()
        self.assertEqual(result["status"], "quarantine")
        self.assertEqual(result["acquisition"][0]["status"], "verified")
        view = result["gate_runs"]["references"]
        self.assertEqual(view["quarantined_recordings"], ["r1"])
        self.assertIsNone(view["matched_count"])
        self.assertEqual(view["metric_scope"], "withheld_due_to_quarantine")
        report = json.loads((self.out / "run" / view["report"]).read_text())
        self.assertNotIn("evaluation", report["recordings"][0])
        self.assertEqual(report["recordings"][0]["checks"][-1]["rule_id"], "AUDIO_INTEGRITY")
        self.assertEqual(report["recordings"][0]["checks"][-1]["status"], "fail")
        self.assertEqual((self.out / "run/source/test.wav").read_bytes(), audio.read_bytes())

    def test_quarantine_withholds_whole_view_counts_and_reports_coverage(self):
        # One fully valid recording with one perfect match and one malformed recording.
        (self.source / "ref.tsv").write_text("Begin Time (s)\tEnd Time (s)\tAnnotation\n0\t1\tfixture\n")
        bad=self.source/"bad.wav"
        with wave.open(str(bad),"wb") as w:
            w.setnchannels(2);w.setsampwidth(2);w.setframerate(8000)
            w.writeframes(array.array("h",[1000,1000,1000]).tobytes())
        (self.source/"bad.tsv").write_bytes((self.source/"ref.tsv").read_bytes())
        self.item["source"]["files"]=[self.file(n) for n in ("test.wav","ref.tsv","bad.wav","bad.tsv")]
        self.item["recordings"].append(dict(self.item["recordings"][0],recording_id="broken",session_id="s2",audio="bad.wav",annotations="bad.tsv"))
        self.save()
        result=self.run_it()
        view=result["gate_runs"]["references"]
        self.assertEqual(result["status"],"quarantine")
        self.assertIsNone(view["reference_count"])
        self.assertIsNone(view["matched_count"])
        self.assertEqual(view["metric_scope"],"withheld_due_to_quarantine")
        self.assertEqual(view["coverage"],{"expected_recordings":2,"processed_recordings":2,
            "evaluated_recordings":1,"quarantined_recordings":1,"not_processed_recordings":0})
        self.assertEqual(view["evaluated_subset_counts"]["reference_count"],1)
        self.assertEqual(view["evaluated_subset_counts"]["matched_count"],1)

    def test_unreviewed_catalog_and_changed_approved_catalog_blocked(self):
        # A file cannot authorize itself just by claiming "approved".
        result=self.run_it("unreviewed",trusted_catalog_sha256=pipeline.REVIEWED_CATALOG_SHA256)
        self.assertEqual(result["status"],"quarantine")
        self.assertEqual(result["acquisition"],[])
        self.assertIn("reviewed policy digest",result["error"])
        trusted=pipeline.gates.digest(self.catalog)
        self.item["approval"]["evidence"]=["https://example.org/fabricated"]
        self.save()
        result=self.run_it("tampered-catalog",trusted_catalog_sha256=trusted)
        self.assertEqual(result["status"],"quarantine")
        self.assertEqual(result["acquisition"],[])
        self.assertIn("reviewed policy digest",result["error"])

    def test_retry_is_append_only(self):
        first = self.run_it()
        old = (self.out / "run/pipeline_report.json").read_bytes()
        with self.assertRaises(FileExistsError):
            self.run_it()
        second = self.run_it("retry", retry_of="run")
        self.assertEqual(first["status"], second["status"])
        self.assertEqual(second["retry_of"], "run")
        self.assertEqual(old, (self.out / "run/pipeline_report.json").read_bytes())
        with self.assertRaises(ValueError):
            self.run_it("other", dataset_id="pending", retry_of="run")

    def test_path_traversal_refused(self):
        self.item["source"]["files"][0]["file"] = "../test.wav"
        self.save()
        self.assertEqual(self.run_it()["status"], "quarantine")
        self.assertFalse((self.out / "run/source").exists())

    def test_symlink_refused(self):
        p = self.source / "test.wav"
        backup = self.root / "backup.wav"
        p.rename(backup)
        p.symlink_to(backup)
        self.assertEqual(self.run_it()["status"], "quarantine")

    def test_git_checkout_output_refused(self):
        checkout = self.root / "checkout"
        (checkout / ".git").mkdir(parents=True)
        (checkout / ".git/HEAD").write_text("ref: refs/heads/main")
        with self.assertRaises(ValueError):
            pipeline.run_pipeline(self.catalog, "fixture", checkout / "evidence", "x", local=self.source)

    def test_network_mode_pinned_and_verified(self):
        self.item["source"] = {"repository":"valid/repo", "commit":"a"*40,
            "files":[self.file("test.wav", True), self.file("ref.tsv", True)]}
        self.save()
        calls = []
        def fetch(url, size):
            calls.append(url)
            self.assertTrue(url.startswith("https://raw.githubusercontent.com/valid/repo/" + "a"*40 + "/demo/"))
            data = (self.source / url.rsplit("/", 1)[-1]).read_bytes()
            self.assertEqual(size, len(data))
            return data
        result = self.run_it(local=None, network=True, fetch=fetch)
        self.assertEqual(result["status"], "accepted_reference")
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(x["transport"] == "pinned_https" for x in result["acquisition"]))

    def test_network_not_pinned_fails(self):
        result = self.run_it(local=None, network=True, fetch=lambda *_: self.fail("must not fetch"))
        self.assertEqual(result["status"], "quarantine")
        self.assertEqual(result["acquisition"], [])

    def test_live_discovery_never_approves(self):
        def fetch(url, cap):
            self.assertTrue(url.startswith("https://api.datacite.org/dois?"))
            return json.dumps({"data":[{"attributes":{"doi":"10.1234/mock","titles":[{"title":"Mock"}],
                "url":"https://example.org/new","rightsList":[{"rights":"CC0"}]}}]}).encode()
        result = pipeline.discover(self.catalog, "crow", live=True, fetch=fetch)
        self.assertEqual({x["status"] for x in result["catalog_matches"]}, {"approved", "pending"})
        self.assertEqual(result["external_candidates"][0]["status"], "pending")
        self.assertEqual(result["external_status"], "completed")
        self.assertEqual(self.run_it(dataset_id="pending")["status"], "quarantine")

    def test_discovery_failure_preserved(self):
        def fetch(*_):
            raise TimeoutError("fixture")
        result = pipeline.discover(self.catalog, "crow", live=True, fetch=fetch)
        self.assertEqual(result["external_status"], "failed")
        self.assertIn("TimeoutError", result["external_error"])

    def test_potato_adapter_synthetic_mp3(self):
        name = "Recording_1_Segment_01_000s.mp3"
        wav = self.root / "ten-second-fixture.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
            w.writeframes(array.array("h", [500] * 80000).tobytes())
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(wav), "-b:a", "64k", str(self.source / name)], check=True)
        calls = [{"start_s":0.1,"end_s":1.2,"low_hz":100,"high_hz":200,"label":label,"source":"import","import_format":"raven"}
                 for label in ["AMCR","EATO"]]
        row = {"id":"pdm_001","recording":name,"source_segment":"Recording_1_Segment_01.wav","offset_s":0,
               "predictions":{"calls":calls}}
        (self.source / "sample-data.json").write_text(json.dumps([row]))
        self.item.update(adapter="potato_raven_v1", source={"files":[self.file("sample-data.json"),self.file(name)]},
               views=[{"id":"all","target_scope":"mock all","label_filter":None},{"id":"crow","target_scope":"mock crow","label_filter":"AMCR"}])
        self.save()
        result = self.run_it()
        self.assertEqual(result["status"], "accepted_reference", result)
        self.assertEqual(result["gate_runs"]["all"]["reference_count"], 2)
        self.assertEqual(result["gate_runs"]["crow"]["reference_count"], 1)
        self.assertIn("AMCR", (self.out / "run/derived/pdm_001_crow.tsv").read_text())
        # Model output cannot impersonate source labels: copy with pinned modified metadata, no conversion.
        calls[0]["source"] = "model"
        (self.source / "sample-data.json").write_text(json.dumps([row]))
        self.item["source"]["files"][0] = self.file("sample-data.json")
        self.save()
        bad = self.run_it("model")
        self.assertEqual(bad["status"], "quarantine")
        self.assertEqual(bad["events"][-2]["stage"], "normalization")


if __name__ == "__main__":
    unittest.main()
