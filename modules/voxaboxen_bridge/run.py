"""Prepare approved exploratory audio and compare externally produced Voxaboxen tables.

No network, training, checkpoint deserialization, external commands, or fabricated
model predictions. The upstream model runs separately under its own terms.
"""
import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path

from modules.gates_v1 import run as gates
from modules.dataset_pipeline.run import dump, now

VERSION = "0.1.0"
UPSTREAM = "https://github.com/earthspecies/voxaboxen"
UPSTREAM_COMMIT = "20cf96636620aba466d393fd84ffb272667d3611"
HEX64 = re.compile(r"[a-f0-9]{64}")
COLUMNS = ("Begin Time (s)", "End Time (s)", "Annotation", "Detection Prob", "Class Prob")
MAX_JSON = 32 * 1024 * 1024
MAX_TABLE = 8 * 1024 * 1024
MAX_EVENTS = 10000
MAX_RECORDINGS = 100
ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, OverflowError, csv.Error)


def sha_field(value):
    if not isinstance(value, str) or not HEX64.fullmatch(value):
        raise ValueError("expected lowercase SHA-256")
    return value


def strict_json(path):
    if not path.is_file() or path.stat().st_size > MAX_JSON:
        raise ValueError("missing or oversized JSON")
    def pairs(values):
        obj = {}
        for k, v in values:
            if k in obj:
                raise ValueError("duplicate JSON key")
            obj[k] = v
        return obj
    def nonfinite(value):
        raise ValueError(f"nonfinite JSON value: {value}")
    obj = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=pairs, parse_constant=nonfinite)
    if not isinstance(obj, dict):
        raise ValueError("JSON object required")
    return obj


def run_dest(out, run_id):
    gates.valid_id({"run_id": run_id}, "run_id")
    dest = out / run_id
    dest.mkdir(parents=True, exist_ok=False)
    return dest


def root_file(root, name):
    # Exact fixed filenames, not arbitrary paths from a receipt.
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}", name):
        raise ValueError("unsafe prediction filename")
    p = (root / name).resolve()
    if not p.is_relative_to(root) or not p.is_file():
        raise ValueError(f"missing or unauthorized file: {name}")
    return p


def prepare(manifest, out, run_id, *, input_root=None, energy=.02, iou=.5):
    dest = run_dest(out, run_id)
    report = {"schema_version": 1, "bridge_version": VERSION, "run_id": run_id,
              "created_at": now(), "status": "quarantine", "analysis_type": "exploratory",
              "result_status": "invalid", "upstream_commit": UPSTREAM_COMMIT,
              "bridge_sha256": gates.digest(Path(__file__)), "recordings": [],
              "inference_executed": False}
    try:
        manifest = manifest.resolve()
        root = (input_root or manifest.parent).resolve()
        if not manifest.is_relative_to(root):
            raise ValueError("manifest outside authorized root")
        manifest_sha = gates.digest(manifest)
        m = strict_json(manifest)
        gates.validate_manifest(m)
        if len(m["recordings"]) > MAX_RECORDINGS:
            raise ValueError("recording count exceeds exploratory bridge cap")
        if any(r["split"] != "exploratory" for r in m["recordings"]):
            raise ValueError("training/calibration/test splits disabled until dataset-wide audit")
        baseline = gates.run(manifest, dest, "baseline", energy, iou, input_root=root)
        if baseline["status"] != "completed" or baseline["manifest_sha256"] != manifest_sha or gates.digest(manifest) != manifest_sha:
            raise ValueError("baseline gates rejected input or manifest changed")
        index = {r["recording_id"]: r for r in baseline["recordings"]}
        rows = []
        inventory = []
        for r in m["recordings"]:
            rid = r["recording_id"]
            # Prevent record names that become case-insensitive filename aliases.
            if any(x["recording_id"].casefold() == rid.casefold() for x in inventory):
                raise ValueError("case-variant recording IDs")
            b = index[rid]
            audio = gates.input_path(manifest, r["audio"], root)
            if gates.digest(audio) != b["source_audio_sha256"]:
                raise ValueError("audio changed after gate")
            inventory.append({"recording_id": rid, "audio_sha256": b["source_audio_sha256"],
                              "annotations_sha256": b["source_annotations_sha256"],
                              "duration_s": b["audio_metadata"]["duration_s"],
                              "sample_rate_hz": b["audio_metadata"]["sr_hz"],
                              "channels": b["audio_metadata"]["channels"],
                              "session_id": r["session_id"], "split": "exploratory"})
            rows.append({"fn": rid, "audio_fp": str(audio)})
        with (dest / "inference_info.csv").open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["fn", "audio_fp"])
            writer.writeheader()
            writer.writerows(rows)
        report.update(status="prepared", result_status="not_run", dataset_id=m["dataset_id"],
                      dataset_kind=m["kind"], reference_origin=m["reference_origin"],
                      annotation_scope=m["annotation_scope"], target_scope=m["target_scope"],
                      manifest_sha256=manifest_sha, baseline_sha256=gates.digest(dest / "baseline/report.json"),
                      csv_sha256=gates.digest(dest / "inference_info.csv"),
                      baseline_configuration=baseline["configuration"], recordings=inventory,
                      limitations=["Local private I/O preparation only; no model or training run.",
                                   "Reference labels are not passed in the inference CSV.",
                                   "Do not treat the exploratory subset as independent validation."])
    except ERRORS as exc:
        report["reason"] = str(exc)
    dump(dest / "preparation.json", report)
    return report


def probability(value):
    if isinstance(value, bool):
        raise ValueError("boolean probability")
    v = float(value)
    if not math.isfinite(v) or not 0 <= v <= 1:
        raise ValueError("probability outside [0,1]")
    return v


def read_table(path, duration):
    if path.stat().st_size > MAX_TABLE:
        raise ValueError("prediction table exceeds byte cap")
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t", strict=True)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or not set(COLUMNS).issubset(fields):
            raise ValueError("missing or duplicate Voxaboxen prediction columns")
        for line, row in enumerate(reader, 2):
            if len(rows) >= MAX_EVENTS:
                raise ValueError("prediction event cap exceeded")
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f"ragged prediction row {line}")
            a, b = float(row[COLUMNS[0]]), float(row[COLUMNS[1]])
            if not math.isfinite(a) or not math.isfinite(b) or not 0 <= a < b <= duration:
                raise ValueError(f"invalid prediction boundary at row {line}")
            label = gates.text_field(row, "Annotation")
            rows.append({"start_s": a, "end_s": b, "model_label": label,
                         "detection_score": probability(row["Detection Prob"]),
                         "class_score": probability(row["Class Prob"]),
                         "source_row": line, "source_fields": row,
                         "origin": "external_model_proposal"})
    return rows


def validate_receipt(receipt, prep, preparation_sha):
    if receipt.get("schema_version") != 1 or receipt.get("preparation_sha256") != preparation_sha:
        raise ValueError("receipt not bound to this preparation")
    origin = receipt.get("origin")
    if origin not in {"external_voxaboxen", "mock_fixture"}:
        raise ValueError("unknown prediction origin")
    if origin == "mock_fixture" and prep["dataset_kind"] == "real":
        raise ValueError("mock predictions cannot be evaluated as real audio model results")
    model = receipt["model"]
    model_fields = ("name", "source_url", "code_license", "checkpoint_license", "review_record",
                    "training_data_and_overlap", "runtime", "output_mode")
    for k in model_fields:
        gates.text_field(model, k)
    if model["output_mode"] != "forward":
        raise ValueError("this pinned adapter supports forward output only")
    if origin == "external_voxaboxen":
        if model.get("upstream_commit") != UPSTREAM_COMMIT or model.get("use_scope") != "private_exploratory_inference":
            raise ValueError("unreviewed upstream version or model scope")
        if prep["dataset_kind"] == "real":
            review = receipt["dataset_inference_review"]
            if (review.get("dataset_id") != prep["dataset_id"] or
                    review.get("use_scope") != "private_exploratory_inference"):
                raise ValueError("dataset inference use must be separately reviewed")
            gates.text_field(review, "review_record")
        for k in ("checkpoint_sha256", "params_sha256"):
            sha_field(model[k])
        for k in ("source_url", "code_license_url", "checkpoint_license_url"):
            if not gates.text_field(model, k).startswith("https://"):
                raise ValueError("model provenance URL must be HTTPS")
    for k in ("detection_threshold", "classification_threshold"):
        v = model[k]
        if type(v) not in (int, float):
            raise ValueError("model threshold must be numeric")
        probability(v)
    entries = receipt["predictions"]
    if not isinstance(entries, list):
        raise ValueError("prediction inventory must be a list")
    expected = {r["recording_id"]: r for r in prep["recordings"]}
    found = {}
    for e in entries:
        rid = gates.valid_id(e, "recording_id")
        if rid not in expected or rid in found:
            raise ValueError("unexpected or duplicate prediction recording")
        if e["audio_sha256"] != expected[rid]["audio_sha256"]:
            raise ValueError("prediction receipt audio hash mismatch")
        sha_field(e["sha256"])
        # Canonical exchange names, regardless of upstream output naming.
        if e["file"] != f"{rid}.tsv":
            raise ValueError("unexpected prediction filename")
        found[rid] = e
    return expected, found


def collect(preparation, expected_preparation_sha, model_path, upstream_root, out, run_id,
            *, checkpoint=None, params=None):
    """Snapshot forward TSVs from a trusted external inference directory."""
    dest = run_dest(out, run_id)
    result = {"status": "quarantine", "run_id": run_id, "created_at": now()}
    try:
        prep_sha = gates.digest(preparation)
        if prep_sha != sha_field(expected_preparation_sha):
            raise ValueError("preparation digest mismatch")
        prep = strict_json(preparation)
        if prep["status"] != "prepared" or prep["bridge_sha256"] != gates.digest(Path(__file__)):
            raise ValueError("incompatible preparation")
        model_sha = gates.digest(model_path)
        meta = strict_json(model_path)
        if gates.digest(model_path) != model_sha:
            raise ValueError("model metadata changed during read")
        receipt = {"schema_version": 1, "preparation_sha256": prep_sha,
                   "origin": meta["origin"], "model": meta["model"],
                   "model_metadata_sha256": model_sha, "predictions": []}
        if "dataset_inference_review" in meta:
            receipt["dataset_inference_review"] = meta["dataset_inference_review"]
        validate_receipt(receipt, prep, prep_sha)
        if meta["origin"] == "external_voxaboxen":
            if checkpoint is None or params is None:
                raise ValueError("locally accessible reviewed checkpoint and params required to collect")
            for path, key in ((checkpoint, "checkpoint_sha256"), (params, "params_sha256")):
                if not path.is_file() or gates.digest(path) != meta["model"][key]:
                    raise ValueError(f"model artifact mismatch: {key}")
        root = upstream_root.resolve()
        exports = dest / "predictions"
        exports.mkdir()
        for inv in prep["recordings"]:
            rid = inv["recording_id"]
            # Upstream unidirectional and forward-only bidirectional exports use
            # different names. Never silently choose if both exist.
            names = [f"peaks_pred_{rid}.txt", f"peaks_pred_{rid}-fwd.txt"]
            available = [n for n in names if (root / n).exists() or (root / n).is_symlink()]
            if len(available) != 1:
                raise ValueError(f"missing or ambiguous upstream output for {rid}")
            p = root_file(root, available[0])
            if p.stat().st_size > MAX_TABLE:
                raise ValueError("prediction table exceeds byte cap")
            # Validate the exact bytes that will be included in the receipt.
            data = p.read_bytes()
            if len(data) > MAX_TABLE:
                raise ValueError("prediction table exceeds byte cap")
            dest_path = exports / f"{rid}.tsv"
            with dest_path.open("xb") as f:
                f.write(data)
            read_table(dest_path, inv["duration_s"])
            receipt["predictions"].append({"recording_id": rid, "audio_sha256": inv["audio_sha256"],
                                            "file": dest_path.name, "sha256": gates.digest(dest_path),
                                            "upstream_filename": p.name})
        validate_receipt(receipt, prep, prep_sha)
        dump(dest / "receipt.json", receipt)
        result.update(status="collected", receipt_sha256=gates.digest(dest / "receipt.json"),
                      recordings=len(receipt["predictions"]))
    except ERRORS as exc:
        result["reason"] = str(exc)
    dump(dest / "collection.json", result)
    return result


def metrics(refs, proposals, scope, iou):
    e = gates.evaluate(refs, proposals, scope, iou)
    e["limitations"] = ("Temporal overlap only, class-agnostic. Incompletely annotated intervals are "
                        "not negatives; unmatched proposals do not establish false positives.")
    return e


def aggregate(rows, key):
    es = [r[key] for r in rows]
    count = sum(e["reference_count"] for e in es)
    matched = sum(e["matched_count"] for e in es)
    return {"reference_count": count, "proposal_count": sum(e["proposal_count"] for e in es),
            "matched_count": matched, "reference_match_fraction": matched / count if count else None,
            "onset_mae_s": sum(e["onset_mae_s"] * e["matched_count"] for e in es if e["matched_count"]) / matched if matched else None,
            "offset_mae_s": sum(e["offset_mae_s"] * e["matched_count"] for e in es if e["matched_count"]) / matched if matched else None,
            "precision": None, "f1": None}


def compare(preparation, expected_preparation_sha, receipt_path, expected_receipt_sha,
            predictions_root, out, run_id):
    dest = run_dest(out, run_id)
    report = {"schema_version": 1, "bridge_version": VERSION, "run_id": run_id,
              "created_at": now(), "analysis_type": "exploratory", "status": "quarantine",
              "result_status": "invalid", "metric_scope": "withheld", "comparison": None,
              "recordings": [], "model_inference_executed_by_bridge": False,
              "bridge_sha256": gates.digest(Path(__file__))}
    try:
        prep_sha = gates.digest(preparation)
        if prep_sha != sha_field(expected_preparation_sha):
            raise ValueError("preparation digest mismatch")
        prep = strict_json(preparation)
        if prep["status"] != "prepared" or prep["bridge_version"] != VERSION or prep["bridge_sha256"] != report["bridge_sha256"]:
            raise ValueError("incompatible or incomplete preparation")
        baseline_path = (preparation.resolve().parent / "baseline/report.json").resolve()
        if not baseline_path.is_relative_to(preparation.resolve().parent) or gates.digest(baseline_path) != sha_field(prep["baseline_sha256"]):
            raise ValueError("baseline report digest mismatch")
        baseline = strict_json(baseline_path)
        if baseline["status"] != "completed" or baseline["manifest_sha256"] != prep["manifest_sha256"]:
            raise ValueError("baseline not bound to prepared input")
        iou = baseline["configuration"]["iou_threshold"]
        if not gates.valid_threshold(iou):
            raise ValueError("invalid baseline matching threshold")
        receipt_sha = gates.digest(receipt_path)
        if receipt_sha != sha_field(expected_receipt_sha):
            raise ValueError("receipt digest mismatch")
        receipt = strict_json(receipt_path)
        if gates.digest(receipt_path) != receipt_sha:
            raise ValueError("receipt changed during read")
        expected, found = validate_receipt(receipt, prep, prep_sha)
        index = {r["recording_id"]: r for r in baseline["recordings"]}
        if set(index) != set(expected) or len(index) != len(baseline["recordings"]):
            raise ValueError("baseline recording inventory mismatch")
        root = predictions_root.resolve()
        if not root.is_dir():
            raise ValueError("prediction root must be a directory")
        report.update(preparation_sha256=prep_sha, receipt_sha256=receipt_sha,
                      origin=receipt["origin"], model=receipt["model"], dataset_id=prep["dataset_id"],
                      dataset_kind=prep["dataset_kind"], iou_threshold=iou,
                      coverage={"expected": len(expected), "evaluated": 0, "quarantined": 0},
                      limitations=["External receipt is a reviewed operator assertion, not execution attestation.",
                                   "No model scores or labels are expert-validated; all are proposals.",
                                   "No confirmatory evaluation, precision, F1, or training here."])
        if "dataset_inference_review" in receipt:
            report["dataset_inference_review"] = receipt["dataset_inference_review"]
        for rid, inv in expected.items():
            row = {"recording_id": rid, "status": "quarantine"}
            report["recordings"].append(row)
            try:
                b = index[rid]
                if b["source_audio_sha256"] != inv["audio_sha256"] or b["source_annotations_sha256"] != inv["annotations_sha256"] or b["status"] != "accepted_reference" or b["audio_metadata"]["duration_s"] != inv["duration_s"]:
                    raise ValueError("baseline identity mismatch")
                if rid not in found:
                    raise ValueError("missing prediction receipt for recording; not a zero-detection result")
                e = found[rid]
                p = root_file(root, e["file"])
                if gates.digest(p) != e["sha256"]:
                    raise ValueError("prediction digest mismatch")
                proposals = read_table(p, inv["duration_s"])
                if gates.digest(p) != e["sha256"]:
                    raise ValueError("prediction file changed during read")
                refs = b["reference_events"]
                energy = [(x["start_s"], x["end_s"]) for x in b["energy_proposals"]]
                model = [(x["start_s"], x["end_s"]) for x in proposals]
                if receipt["origin"] == "mock_fixture":
                    for proposal in proposals:
                        proposal["origin"] = "mock_fixture"
                row.update(status="evaluated", prediction_sha256=e["sha256"], proposals=proposals,
                           energy=metrics(refs, energy, prep["annotation_scope"], iou),
                           detector=metrics(refs, model, prep["annotation_scope"], iou))
            except ERRORS as exc:
                row["reason"] = str(exc)
        rows = report["recordings"]
        evaluated = [r for r in rows if r["status"] == "evaluated"]
        report["coverage"].update(evaluated=len(evaluated), quarantined=len(rows)-len(evaluated))
        if len(evaluated) == len(expected) and expected:
            report.update(status="completed", result_status="inconclusive", metric_scope="complete_view",
                          comparison={"energy": aggregate(evaluated, "energy"), "detector": aggregate(evaluated, "detector")})
    except ERRORS as exc:
        report["reason"] = str(exc)
    dump(dest / "comparison.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    prep = subs.add_parser("prepare")
    prep.add_argument("--manifest", type=Path, required=True)
    prep.add_argument("--input-root", type=Path)
    prep.add_argument("--energy-threshold", type=float, default=.02)
    prep.add_argument("--iou-threshold", type=float, default=.5)
    coll = subs.add_parser("collect")
    coll.add_argument("--preparation", type=Path, required=True)
    coll.add_argument("--expected-preparation-sha256", required=True)
    coll.add_argument("--model-metadata", type=Path, required=True)
    coll.add_argument("--upstream-root", type=Path, required=True)
    coll.add_argument("--checkpoint", type=Path)
    coll.add_argument("--params", type=Path)
    comp = subs.add_parser("compare")
    comp.add_argument("--preparation", type=Path, required=True)
    comp.add_argument("--expected-preparation-sha256", required=True)
    comp.add_argument("--receipt", type=Path, required=True)
    comp.add_argument("--expected-receipt-sha256", required=True)
    comp.add_argument("--predictions-root", type=Path, required=True)
    for sub in (prep, coll, comp):
        sub.add_argument("--out", type=Path, required=True)
        sub.add_argument("--run-id", required=True)
    a = parser.parse_args()
    try:
        if a.command == "prepare":
            report = prepare(a.manifest, a.out, a.run_id, input_root=a.input_root,
                             energy=a.energy_threshold, iou=a.iou_threshold)
            path = a.out / a.run_id / "preparation.json"
        elif a.command == "collect":
            report = collect(a.preparation, a.expected_preparation_sha256, a.model_metadata,
                             a.upstream_root, a.out, a.run_id, checkpoint=a.checkpoint, params=a.params)
            path = a.out / a.run_id / "collection.json"
        else:
            report = compare(a.preparation, a.expected_preparation_sha256, a.receipt, a.expected_receipt_sha256,
                             a.predictions_root, a.out, a.run_id)
            path = a.out / a.run_id / "comparison.json"
        print(json.dumps({"run_id": a.run_id, "status": report["status"], "report": str(path),
                          "sha256": gates.digest(path)}))
        return 0 if report["status"] in {"prepared", "collected", "completed"} else 2
    except ERRORS as exc:
        print(json.dumps({"status": "rejected_invocation", "reason": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
