import copy
import json
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from modules.gates_v1.run import audio_scan, evaluate, import_rows, run, validate_manifest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "fixtures/gates_v1/mock_manifest.json"


class GateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)

    def wav(self, name, samples, channels=1):
        p = self.dir / name
        with wave.open(str(p), "wb") as f:
            f.setparams((channels, 2, 16000, 0, "NONE", "not compressed"))
            f.writeframes(struct.pack("<"+"h"*len(samples), *samples))
        return p

    def table(self, rows):
        p = self.dir / "labels.tsv"
        p.write_text(rows, encoding="utf-8")
        return p

    def manifest(self, audio, table, **updates):
        m = json.loads(MANIFEST.read_text())
        m.update(updates)
        m["recordings"][0].update(audio=str(audio), annotations=str(table))
        p = self.dir / "manifest.json"
        p.write_text(json.dumps(m))
        return p

    def test_smoke(self):
        result = run(MANIFEST, self.dir, "smoke")
        self.assertEqual(result["status"], "completed")
        rec = result["recordings"][0]
        self.assertEqual(len(rec["reference_events"]), 3)
        self.assertEqual(rec["audio_metadata"]["sr_hz"], 16000)
        self.assertEqual(result["dataset"]["reference_origin"], "mock")
        self.assertIsNone(rec["evaluation"]["precision"])
        self.assertEqual(result["result_status"], "inconclusive")

    def test_repeat_and_no_overwrite(self):
        a = run(MANIFEST, self.dir, "first")
        b = run(MANIFEST, self.dir, "second", retry_of="first")
        self.assertEqual(a["recordings"], b["recordings"])
        self.assertEqual(b["retry_of"], "first")
        with self.assertRaises(FileExistsError):
            run(MANIFEST, self.dir, "first")

    def test_silence_never_detected(self):
        p = self.wav("silent.wav", [0]*16000)
        q, proposals = audio_scan(p, .02)
        self.assertEqual(q["zero_sample_fraction"], 1)
        self.assertEqual(proposals, [])

    def test_short_and_empty(self):
        q, proposals = audio_scan(self.wav("short.wav", [0]*8), .02)
        self.assertEqual(q["frames"], 8)
        self.assertFalse(proposals)
        with self.assertRaises(ValueError):
            audio_scan(self.wav("empty.wav", []), .02)

    def test_stereo_antiphase(self):
        _, proposals = audio_scan(self.wav("stereo.wav", [9000,-9000]*320, 2), .02)
        self.assertEqual(proposals, [(0,.02)])

    def riff(self, name, chunks):
        # RIFF chunks can carry odd-sized metadata followed by one pad byte.
        body = b"WAVE"
        for tag, payload in chunks:
            body += tag + struct.pack("<I", len(payload)) + payload + (b"\x00" if len(payload) & 1 else b"")
        p = self.dir / name
        p.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
        return p

    def fmt(self, channels=1):
        return struct.pack("<HHIIHH", 1, channels, 16000, 16000 * channels * 2, channels * 2, 16)

    def test_stereo_incomplete_frame_quarantines(self):
        # Reproduce Codex P2: 6 data bytes is not divisible by 4 bytes/frame.
        audio = self.wav("incomplete-stereo.wav", [1000, 1000, 1000], 2)
        self.assertEqual(struct.unpack_from("<I", audio.read_bytes(), 40)[0], 6)
        with self.assertRaisesRegex(ValueError, "incomplete PCM sample frame"):
            audio_scan(audio, .02)
        t = self.table("Begin Time (s)\tEnd Time (s)\tAnnotation\n")
        original = audio.read_bytes()
        report = run(self.manifest(audio, t), self.dir, "bad-audio")
        rec = report["recordings"][0]
        self.assertEqual(report["status"], "quarantine")
        self.assertEqual(report["result_status"], "invalid")
        self.assertNotIn("evaluation", rec)
        self.assertEqual(rec["checks"][-1]["rule_id"], "AUDIO_INTEGRITY")
        self.assertEqual(rec["checks"][-1]["status"], "fail")
        self.assertEqual(original, audio.read_bytes())

    def test_odd_mono_pcm_payload_refused_even_with_padding(self):
        audio = self.riff("odd.wav", [(b"fmt ", self.fmt()), (b"data", b"\x01\x00\x02")])
        with self.assertRaisesRegex(ValueError, "incomplete PCM sample frame"):
            audio_scan(audio, .02)

    def test_declared_payload_truncated_on_disk(self):
        p = self.wav("truncated.wav", [1000] * 8, 2)
        p.write_bytes(p.read_bytes()[:-2])
        with self.assertRaisesRegex(ValueError, "truncated RIFF"):
            audio_scan(p, .02)

    def test_data_chunk_outside_declared_riff(self):
        p = self.wav("overdeclared.wav", [1000] * 8, 2)
        data = bytearray(p.read_bytes())
        struct.pack_into("<I", data, 40, 1000)
        p.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "truncated RIFF chunk"):
            audio_scan(p, .02)

    def test_valid_pcm_with_padded_metadata_before_and_after(self):
        p = self.riff("metadata.wav", [(b"JUNK", b"abc"), (b"fmt ", self.fmt(2)),
            (b"data", struct.pack("<hhhh", 1000, -1000, 2000, -2000)), (b"JUNK", b"abcde")])
        q, _ = audio_scan(p, .02)
        self.assertEqual(q["frames"], 2)
        self.assertEqual(q["pcm_data_bytes"], 8)
        self.assertEqual(q["pcm_frame_bytes"], 4)

    def test_multiple_data_chunks_refused(self):
        p = self.riff("multiple.wav", [(b"fmt ",self.fmt()),(b"data", b"\x01\x00"),(b"data", b"\x01\x00")])
        with self.assertRaisesRegex(ValueError,"multiple WAV data chunks"):
            audio_scan(p,.02)

    def test_rook_overlap_and_unknown(self):
        p = self.table("Source\tStart\tEnd\tEvent\tComment\nInc\t0.1\t0.4\t\tuncertain\nPls\t0.2\t0.5\tsing\tgroup\n")
        refs, rejects, checks = import_rows(p, "rookid", 1, "r", "published_human")
        self.assertFalse(rejects)
        self.assertEqual(len(refs), 2)
        self.assertEqual(refs[0]["caller_status"], "unknown")
        self.assertEqual(refs[1]["caller_status"], "multiple_unresolved")
        self.assertIsNone(refs[0]["source_labels"]["Event"])
        self.assertEqual(refs[1]["source_fields"]["Comment"], "group")

    def test_invalid_boundaries_are_retained(self):
        p = self.table("Begin Time (s)\tEnd Time (s)\tAnnotation\nNaN\t0.2\tx\n0.4\t0.1\ty\n0.1\t1.1\tz\n0.2\t0.2\tq\n")
        refs, rejects, _ = import_rows(p, "raven", 1, "r", "mock")
        self.assertFalse(refs)
        self.assertEqual(len(rejects), 4)

    def test_invalid_reference_run_quarantines_no_metrics(self):
        audio = self.wav("s.wav", [1000]*16000)
        t = self.table("Begin Time (s)\tEnd Time (s)\tAnnotation\n0\t0.2\tx\n0\t2\tz\n")
        result = run(self.manifest(audio, t), self.dir, "bad")
        self.assertEqual(result["status"], "quarantine")
        self.assertEqual(result["result_status"], "invalid")
        self.assertNotIn("evaluation", result["recordings"][0])
        self.assertEqual(len(result["recordings"][0]["quarantined_rows"]), 1)
        self.assertTrue((self.dir/"bad/report.json").exists())

    def test_incompatible_columns(self):
        p = self.table("Start\tEnd\n0.1\t0.2\n")
        with self.assertRaises(ValueError):
            import_rows(p, "rookid", 1, "r", "mock")

    def test_unapproved_manifest(self):
        m = json.loads(MANIFEST.read_text())
        m["use_approved"] = False
        with self.assertRaises(ValueError):
            validate_manifest(m)

    def test_session_split_leakage(self):
        m = json.loads(MANIFEST.read_text())
        m["recordings"].append(dict(m["recordings"][0], recording_id="r2", audio="other.wav", split="test"))
        with self.assertRaisesRegex(ValueError, "session crosses"):
            validate_manifest(m)

    def test_duplicate_bytes_cross_split(self):
        audio = self.wav("a.wav", [1000]*16000)
        other = self.dir/"b.wav"
        other.write_bytes(audio.read_bytes())
        t = self.table("Begin Time (s)\tEnd Time (s)\tAnnotation\n0\t0.2\tx\n")
        p = self.manifest(audio, t)
        m = json.loads(p.read_text())
        m["recordings"].append(dict(m["recordings"][0], audio=str(other), recording_id="b",
                                    session_id="another", split="test"))
        p.write_text(json.dumps(m))
        result = run(p, self.dir, "leak")
        self.assertEqual(result["status"], "quarantine")
        self.assertIn("content crosses", result["checks"][-1]["evidence"]["reason"])

    def test_no_false_positive_claim_on_partial(self):
        refs = [{"event_id":"a","start_s":0,"end_s":1}]
        r = evaluate(refs, [(0,1),(2,3)], "partial", .5)
        self.assertEqual(r["matched_count"], 1)
        self.assertEqual(r["unmatched_proposal_count"], 1)
        self.assertIsNone(r["precision"])
        self.assertIsNone(r["f1"])

    def test_matching_uses_augmenting_path(self):
        refs = [{"event_id":"a","start_s":0,"end_s":2},{"event_id":"b","start_s":0,"end_s":1}]
        r = evaluate(refs, [(0,1.5),(1,2)], "partial", .5)
        self.assertEqual(r["matched_count"], 2)

    def test_empty_annotations_not_negative_evidence(self):
        r = evaluate([], [(0,1)], "unknown", .5)
        self.assertIsNone(r["reference_match_fraction"])
        self.assertIsNone(r["precision"])

    def test_silence_with_reference_quarantines(self):
        audio = self.wav("s.wav", [0]*16000)
        t = self.table("Begin Time (s)\tEnd Time (s)\tAnnotation\n0\t0.2\tx\n")
        result = run(self.manifest(audio, t), self.dir, "silent")
        self.assertEqual(result["status"], "quarantine")

if __name__ == "__main__":
    unittest.main()
