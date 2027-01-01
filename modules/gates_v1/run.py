"""Single-command, local-only reference ingestion and deterministic QA.

No model API, network access, destructive processing or automatic biological labels.
"""
import argparse
import array
import csv
import hashlib
import json
import math
import re
import struct
import sys
import wave
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.1.2"
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
FORMATS = {
    "rookid": ("Start", "End", ("Source", "Event", "Comment")),
    "raven": ("Begin Time (s)", "End Time (s)", ("Annotation",)),
}
SPLITS = {"train", "calibration", "test", "exploratory"}
SCOPES = {"partial", "target_exhaustive", "unknown"}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check(code, ok, detail, severity="error"):
    return {"rule_id": code, "rule_version": VERSION, "status": "pass" if ok else
            ("warning" if severity == "warning" else "fail"), "evidence": detail}


def text_field(obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a nonempty string")
    return value


def valid_id(obj, key):
    v = text_field(obj, key)
    if not ID_RE.fullmatch(v):
        raise ValueError(f"invalid {key}")
    return v


def validate_manifest(m):
    if not isinstance(m, dict):
        raise ValueError("manifest must be an object")
    for key in ("dataset_id", "dataset_version"):
        valid_id(m, key)
    for key in ("source_url", "citation", "license", "license_url", "permission_basis", "intended_use", "target_scope"):
        text_field(m, key)
    if m.get("use_approved") is not True:
        raise ValueError("explicit source-use approval is required; public access alone is not permission")
    if m.get("kind") not in {"real", "mock", "synthetic"}:
        raise ValueError("kind must be real, mock or synthetic")
    if m.get("annotation_scope") not in SCOPES:
        raise ValueError("unknown annotation_scope")
    if m.get("reference_origin") not in {"published_human", "published_model", "mock", "unknown"}:
        raise ValueError("reference_origin must distinguish human, model and mock")
    if m["kind"] == "real" and m["reference_origin"] == "mock":
        raise ValueError("real dataset cannot declare mock references")
    if m["kind"] != "real" and m["reference_origin"] == "published_human":
        raise ValueError("non-real fixture cannot claim published human labels")
    recs = m.get("recordings")
    if not isinstance(recs, list) or not recs:
        raise ValueError("recordings must be a nonempty list")
    ids, paths, sessions = set(), set(), {}
    for r in recs:
        if not isinstance(r, dict):
            raise ValueError("recording must be an object")
        rid, session = valid_id(r, "recording_id"), valid_id(r, "session_id")
        if rid in ids:
            raise ValueError("duplicate recording_id")
        ids.add(rid)
        for field in ("audio", "annotations", "species_taxon"):
            text_field(r, field)
        if r["audio"] in paths:
            raise ValueError("duplicate recording path")
        paths.add(r["audio"])
        if r.get("format") not in FORMATS or r.get("split") not in SPLITS:
            raise ValueError("unknown annotation format or split")
        # Preserve source spelling in reports but conservatively group case variants.
        session_key = session.casefold()
        if session_key in sessions and sessions[session_key] != r["split"]:
            raise ValueError("session crosses data splits (case-insensitive ID)")
        sessions[session_key] = r["split"]
        for field in ("expected_sample_rate_hz", "expected_channels", "expected_frames"):
            if field in r and (type(r[field]) is not int or r[field] <= 0):
                raise ValueError(f"{field} must be a positive integer when supplied")


def pcm_data_size(stream):
    """Validate RIFF chunk bounds and return the *declared* PCM data byte count.

    The public wave.getnframes() API rounds down incomplete sample frames.
    Read RIFF chunk headers independently, respecting padding and metadata,
    without loading audio into memory or relying on wave's private attributes.
    Only the single-data-chunk RIFF/WAVE layout supported by this pilot is accepted.
    """
    header = stream.read(12)
    if len(header) != 12 or header[:4] != b"RIFF" or header[8:] != b"WAVE":
        raise ValueError("expected RIFF/WAVE header")
    riff_end = 8 + struct.unpack_from("<I", header, 4)[0]
    stream.seek(0, 2)
    if riff_end < 12 or riff_end > stream.tell():
        raise ValueError("truncated RIFF container")
    if riff_end != stream.tell():
        raise ValueError("unexpected bytes outside declared RIFF container")
    pos, data_bytes, fmt_seen = 12, None, False
    while pos < riff_end:
        if riff_end - pos < 8:
            raise ValueError("incomplete RIFF chunk header")
        stream.seek(pos)
        raw = stream.read(8)
        if len(raw) != 8:
            raise ValueError("incomplete RIFF chunk header")
        chunk_id, size = struct.unpack("<4sI", raw)
        payload_end = pos + 8 + size
        next_pos = payload_end + (size & 1)
        if payload_end > riff_end or next_pos > riff_end:
            raise ValueError("truncated RIFF chunk or missing padding")
        if chunk_id == b"fmt ":
            if fmt_seen:
                raise ValueError("multiple WAV format chunks are unsupported")
            if data_bytes is not None or size < 16:
                raise ValueError("invalid WAV format chunk placement or size")
            # Verify redundant format fields; a consistently wrong rate cannot be
            # detected without independent source metadata.
            fmt = stream.read(16)
            if len(fmt) != 16:
                raise ValueError("truncated WAV format header")
            _, channels, rate, byte_rate, alignment, bits = struct.unpack("<HHIIHH", fmt)
            if not 1 <= channels <= 32 or not 8000 <= rate <= 384000 or bits != 16:
                raise ValueError("unsupported PCM format fields")
            if alignment != channels * 2 or byte_rate != rate * alignment:
                raise ValueError("inconsistent WAV sample rate, byte rate, or block alignment")
            fmt_seen = True
        if chunk_id == b"data":
            if not fmt_seen:
                raise ValueError("WAV data chunk before format chunk")
            if data_bytes is not None:
                raise ValueError("multiple WAV data chunks are unsupported")
            data_bytes = size
        pos = next_pos
    if data_bytes is None:
        raise ValueError("WAV data chunk missing")
    return data_bytes


def audio_scan(path, threshold):
    """Scan complete 20 ms PCM blocks; max channel RMS prevents stereo cancellation.
    This is an energy proposal baseline, not a crow detector.
    """
    events, total, clipped, zero, start = [], 0, 0, 0, None
    pcm_hash = hashlib.sha256()
    with path.open("rb") as stream:
        data_bytes = pcm_data_size(stream)
        stream.seek(0)
        with wave.open(stream, "rb") as w:
            sr, channels, width, frames = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
            if width != 2 or w.getcomptype() != "NONE":
                raise ValueError("pilot accepts uncompressed 16-bit PCM WAV only")
            if not 8000 <= sr <= 384000 or not 1 <= channels <= 32 or frames <= 0:
                raise ValueError("invalid sample rate, channel count or empty recording")
            frame_bytes = width * channels
            if data_bytes % frame_bytes or data_bytes != frames * frame_bytes:
                raise ValueError(f"incomplete PCM sample frame: {data_bytes} data bytes, {frame_bytes} bytes per frame")
            block = max(1, round(sr * .02))
            while total < frames:
                expected = min(block, frames-total)
                raw = w.readframes(expected)
                if len(raw) != expected * frame_bytes:
                    raise ValueError("truncated PCM payload")
                samples = array.array("h", raw)
                # Hash canonical little-endian PCM samples, independent of RIFF metadata.
                if sys.byteorder == "little":
                    pcm_hash.update(raw)
                else:
                    le = array.array("h", samples)
                    le.byteswap()
                    pcm_hash.update(le.tobytes())
                n = len(samples)//channels
                sums = [0]*channels
                for i, x in enumerate(samples):
                    sums[i % channels] += x*x
                    clipped += x in (-32768, 32767)
                    zero += x == 0
                rms = max(math.sqrt(s/n)/32768 for s in sums)
                if rms >= threshold:
                    if start is None:
                        start = total
                elif start is not None:
                    events.append((start/sr, total/sr))
                    start = None
                total += n
            if w.readframes(1):
                raise ValueError("unexpected bytes after declared complete PCM frames")
            if start is not None:
                events.append((start/sr, total/sr))
    return {"sr_hz": sr, "channels": channels, "frames": total, "duration_s": total/sr,
            "pcm_data_bytes": data_bytes, "pcm_frame_bytes": frame_bytes, "pcm_sha256": pcm_hash.hexdigest(),
            "zero_sample_fraction": zero/(total*channels), "clipped_sample_fraction": clipped/(total*channels)}, events


def import_rows(path, fmt, duration, rid, origin):
    begin, end, label_fields = FORMATS[fmt]
    accepted, rejected, checks = [], [], []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t", strict=True)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or not set((begin, end, *label_fields)).issubset(fields):
            raise ValueError(f"expected unique columns: {begin}, {end}, {', '.join(label_fields)}")
        for line, row in enumerate(reader, 2):
            event_id = f"{rid}:row{line}"
            record = {"event_id": event_id, "recording_id": rid, "source_row": line,
                      "source_fields": row, "reference_origin": origin}
            try:
                if None in row or any(v is None for v in row.values()):
                    raise ValueError("missing/extra columns")
                s, e = float(row[begin]), float(row[end])
                if not (math.isfinite(s) and math.isfinite(e) and 0 <= s < e <= duration):
                    raise ValueError("nonfinite, reversed, zero-length or out-of-recording boundary")
                record.update(start_s=s, end_s=e)
                # Retain the source fields verbatim. Blank/ambiguous labels are not guessed.
                record["source_labels"] = {k: row[k] if row[k].strip() else None for k in label_fields}
                if fmt == "rookid":
                    source = row["Source"].strip()
                    record["caller_status"] = ("unknown" if source in ("", "Inc") else
                                               "multiple_unresolved" if source == "Pls" else "source_identity")
                record["annotation_status"] = "source_reference_only"
                missing = [k for k, v in record["source_labels"].items() if v is None]
                row_checks = [check("SEG_BOUNDARY", True, {"event_id": event_id, "start_s": s, "end_s": e}),
                              check("ANN_SOURCE_FIELDS", True, {"event_id": event_id, "missing_optional_values": missing})]
                if missing:
                    row_checks.append(check("ANN_UNKNOWN_ALLOWED", False, {"event_id": event_id, "fields": missing}, "warning"))
                checks.extend(row_checks)
                accepted.append(record)
            except (ValueError, TypeError) as ex:
                checks.append(check("SEG_OR_ANN_ROW_INVALID", False, {"event_id": event_id, "reason": str(ex)}))
                rejected.append({**record, "reason": str(ex)})
    # Preserve source row order and all overlaps; no clip deletion or merging.
    return accepted, rejected, checks


def overlap_iou(a, b):
    intersection = max(0, min(a[1], b[1])-max(a[0], b[0]))
    return intersection/(max(a[1], b[1])-min(a[0], b[0]))


def evaluate(refs, proposals, scope, threshold):
    """Maximum-cardinality one-to-one matching with IoU threshold.
    Report reference match fraction, not species accuracy or recall on unlabelled events.
    """
    rs = [(r["start_s"], r["end_s"]) for r in refs]
    # Sorted proposals allow candidates to be limited to intervals which can overlap.
    ordered = sorted(enumerate(proposals), key=lambda v: v[1][0])
    graph = []
    for a in rs:
        row = []
        for j, b in ordered:
            if b[0] >= a[1]:
                break
            if b[1] > a[0]:
                score = overlap_iou(a, b)
                if score >= threshold:
                    row.append((j, score))
        graph.append([j for j, _ in sorted(row, key=lambda v: (-v[1], v[0]))])
    matched = {}
    # Iterative augmenting paths avoid recursion limits for dense overlaps.
    for i in range(len(rs)):
        queue, seen_r, parents = [i], {i}, {}
        free = None
        for u in queue:
            for j in graph[u]:
                if j in parents:
                    continue
                parents[j] = u
                if j not in matched:
                    free = j
                    break
                v = matched[j]
                if v not in seen_r:
                    seen_r.add(v)
                    queue.append(v)
            if free is not None:
                break
        if free is not None:
            previous = {r: p for p, r in matched.items()}
            while free is not None:
                u = parents[free]
                matched[free] = u
                free = previous.get(u)
    pairs = [{"reference_event_id": refs[i]["event_id"], "proposal_index": j,
              "iou": overlap_iou(rs[i], proposals[j]),
              "onset_error_s": proposals[j][0]-rs[i][0],
              "offset_error_s": proposals[j][1]-rs[i][1]} for j, i in sorted(matched.items())]
    n = len(pairs)
    return {"reference_scope": scope, "reference_count": len(refs), "proposal_count": len(proposals),
            "matched_count": n, "reference_match_fraction": n/len(refs) if refs else None,
            "unmatched_reference_count": len(refs)-n, "unmatched_proposal_count": len(proposals)-n,
            "onset_mae_s": sum(abs(p["onset_error_s"]) for p in pairs)/n if n else None,
            "offset_mae_s": sum(abs(p["offset_error_s"]) for p in pairs)/n if n else None,
            "precision": None, "f1": None, "pairs": pairs,
            "limitations": "Energy proposals are not target-specific; unmatched proposals are not classified as false positives. Reference completeness and caller scope are not assumed."}


def input_path(manifest_path, value, root):
    """Resolve inputs before reading; a manifest cannot grant access outside root."""
    try:
        p = (manifest_path.parent / value).resolve()
    except (OSError, RuntimeError) as exc:
        raise ValueError("cannot resolve manifest input path") from exc
    if not p.is_relative_to(root):
        raise ValueError("manifest input path escapes authorized input root")
    return p


def valid_threshold(value):
    return type(value) in (int, float) and 0 < value <= 1 and math.isfinite(value)


def config_value(value):
    # JSON cannot encode NaN/Inf; preserve an invalid attempted value as text.
    return value if type(value) is int or (type(value) is float and math.isfinite(value)) else repr(value)


def run(manifest_path, out, run_id, energy_threshold=.02, iou_threshold=.5, retry_of=None, *, input_root=None):
    if not isinstance(run_id, str) or not ID_RE.fullmatch(run_id) or (retry_of is not None and
            (not isinstance(retry_of, str) or not ID_RE.fullmatch(retry_of))):
        raise ValueError("invalid run ID")
    if retry_of == run_id:
        raise ValueError("retry must be a new run")
    dest = out / run_id
    dest.mkdir(parents=True, exist_ok=False)
    report = {"run_id": run_id, "retry_of": retry_of, "protocol_version": VERSION,
              "created_at_utc": datetime.now(timezone.utc).isoformat(), "analysis_type": "exploratory",
              "primary_metric": "reference_match_fraction_at_iou", "result_status": "inconclusive",
              "code_sha256": digest(Path(__file__)), "configuration": {"energy_threshold_rms": config_value(energy_threshold),
              "frame_ms": 20, "iou_threshold": config_value(iou_threshold)}, "recordings": [], "checks": [],
              "limitations": ["No species-specific detector or expert semantic validation.",
                              "Not a confirmatory experiment; no performance threshold registered."]}
    try:
        if not (valid_threshold(energy_threshold) and valid_threshold(iou_threshold)):
            report["checks"].append(check("CONFIGURATION", False, {"reason": "thresholds must be finite and in (0,1]"}))
            report["status"] = "quarantine"
            return report
        manifest_path = manifest_path.resolve()
        root = (input_root if input_root is not None else manifest_path.parent).resolve()
        if not root.is_dir() or not manifest_path.is_relative_to(root):
            raise ValueError("manifest must be inside authorized input root")
        if not manifest_path.is_file():
            raise ValueError("manifest must be a regular file")
        report["input_root_policy"] = "explicit_operator_root" if input_root is not None else "manifest_directory"
        report["manifest_sha256"] = digest(manifest_path)
        m = json.loads(manifest_path.read_text(encoding="utf-8"))
        validate_manifest(m)
        report["dataset"] = {k: v for k, v in m.items() if k != "recordings"}
        report["checks"].append(check("MANIFEST", True, {"dataset_id": m["dataset_id"]}))
        # Preflight actual file hashes across splits to prevent aliases/copies leaking.
        hashes, hash_splits, resolved = {}, {}, {}
        pcm_splits, pcm_conflicts = {}, []
        # Resolve all paths first, so no input is read if any path escapes the root.
        for r in m["recordings"]:
            rid = r["recording_id"]
            resolved[rid] = tuple(input_path(manifest_path, r[key], root) for key in ("audio", "annotations"))
        for r in m["recordings"]:
            p = resolved[r["recording_id"]][0]
            if p.is_file():
                h = digest(p)
                hashes[r["recording_id"]] = h
                if h in hash_splits and hash_splits[h] != r["split"]:
                    raise ValueError("identical recording content crosses data splits")
                hash_splits[h] = r["split"]
        for r in m["recordings"]:
            rid = r["recording_id"]
            rec = {"recording_id": rid, "session_id": r["session_id"], "species_taxon": r["species_taxon"],
                   "split": r["split"], "format": r["format"], "checks": [], "reference_events": [],
                   "quarantined_rows": [], "energy_proposals": [], "status": "quarantine"}
            report["recordings"].append(rec)
            try:
                ap, lp = resolved[rid]
                if not ap.is_file() or not lp.is_file():
                    raise ValueError("audio and annotations must be regular files")
                rec["source_audio_sha256"] = hashes[rid] if rid in hashes else digest(ap)
                rec["source_annotations_sha256"] = digest(lp)
                try:
                    quality, proposals = audio_scan(ap, energy_threshold)
                    for expected, actual in (("expected_sample_rate_hz", "sr_hz"),
                                             ("expected_channels", "channels"), ("expected_frames", "frames")):
                        if expected in r and r[expected] != quality[actual]:
                            raise ValueError(f"{expected} does not match decoded WAV")
                except (OSError, ValueError, wave.Error, EOFError) as ex:
                    rec["checks"].append(check("AUDIO_INTEGRITY", False, {"reason": str(ex)}))
                    continue
                rec["audio_metadata"] = quality
                if digest(ap) != rec["source_audio_sha256"]:
                    raise ValueError("audio changed during run")
                pcm_digest = quality["pcm_sha256"]
                previous = pcm_splits.get(pcm_digest)
                if previous is not None and previous[0] != r["split"]:
                    pcm_conflicts.append({"recording_id": rid, "other_recording_id": previous[1],
                                          "pcm_sha256": pcm_digest, "reason": "identical PCM content crosses data splits"})
                else:
                    pcm_splits[pcm_digest] = (r["split"], rid)
                rec["checks"].append(check("AUDIO_INTEGRITY", True, quality))
                rec["checks"].append(check("AUDIO_ZERO_SAMPLES", quality["zero_sample_fraction"] < 1,
                                            {"fraction": quality["zero_sample_fraction"]}, "warning"))
                rec["checks"].append(check("AUDIO_CLIPPING", quality["clipped_sample_fraction"] == 0,
                                            {"fraction": quality["clipped_sample_fraction"]}, "warning"))
                refs, rejects, checks = import_rows(lp, r["format"], quality["duration_s"], rid, m["reference_origin"])
                if digest(lp) != rec["source_annotations_sha256"]:
                    raise ValueError("annotations changed during run")
                rec.update(reference_events=refs, quarantined_rows=rejects,
                           energy_proposals=[{"start_s": a, "end_s": b, "class": None} for a, b in proposals])
                rec["checks"].extend(checks)
                rec["checks"].append(check("SEG_SILENT_REFERENCE", quality["zero_sample_fraction"] < 1 or not refs,
                                            {"reference_events": len(refs)}))
                if rejects or any(c["status"] == "fail" for c in rec["checks"]):
                    continue  # no biased metric from silently dropping malformed references
                rec["evaluation"] = evaluate(refs, proposals, m["annotation_scope"], iou_threshold)
                rec["status"] = "accepted_reference"
            except (OSError, ValueError, KeyError, wave.Error, EOFError, csv.Error) as ex:
                rec["checks"].append(check("RECORDING_PROCESSING", False, {"reason": str(ex)}))
        if pcm_conflicts:
            report["checks"].append(check("PCM_SPLIT_LEAKAGE", False, {"conflicts": pcm_conflicts}))
            for rec in report["recordings"]:
                rec.pop("evaluation", None)
                if rec["status"] == "accepted_reference":
                    rec["status"] = "quarantine"
                    rec["checks"].append(check("PCM_SPLIT_LEAKAGE", False, {"reason": "run has cross-split PCM leakage"}))
        report["status"] = ("completed" if all(r["status"] == "accepted_reference" for r in report["recordings"])
                            else "quarantine")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, json.JSONDecodeError) as ex:
        report["checks"].append(check("MANIFEST_OR_SPLIT", False, {"reason": str(ex)}))
        report["status"] = "quarantine"
    finally:
        report["result_status"] = "invalid" if report.get("status") != "completed" else "inconclusive"
        with (dest / "report.json").open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False, allow_nan=False)
            f.write("\n")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--input-root", type=Path, help="explicit trusted root containing manifest and its inputs")
    p.add_argument("--run-id", required=True)
    p.add_argument("--retry-of")
    p.add_argument("--energy-threshold", type=float, default=.02)
    p.add_argument("--iou-threshold", type=float, default=.5)
    a = p.parse_args()
    try:
        report = run(a.manifest, a.out, a.run_id, a.energy_threshold, a.iou_threshold, a.retry_of, input_root=a.input_root)
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        print(json.dumps({"status": "rejected_invocation", "reason": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps({"run_id": a.run_id, "status": report["status"], "recordings": len(report["recordings"]),
                      "report": str(a.out / a.run_id / "report.json")}))
    return 0 if report["status"] == "completed" else 2


if __name__ == "__main__":
    sys.exit(main())
