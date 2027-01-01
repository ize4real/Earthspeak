"""Dataset discovery and intake. No LLM-generated licenses or biological labels."""
import argparse
import csv
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import wave
from datetime import datetime, timezone
from pathlib import Path

from modules.gates_v1 import run as gates

VERSION = "0.1.1"
CATALOG = Path(__file__).resolve().parents[2] / "config" / "dataset_catalog_v1.json"
# Pin the reviewed policy input, not arbitrary status fields in a local file.
REVIEWED_CATALOG_SHA256 = "e9b2c71d94b7254da911501ab643da2d28a2428088cf27d9c59771188cf86a3b"
MAX_FILE = 25 * 1024 * 1024
MAX_TOTAL = 100 * 1024 * 1024
MAX_FILES = 100
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
CLIP = re.compile(r"(Recording_(\d+)_Segment_\d+)_(\d+)s\.mp3")


def now():
    return datetime.now(timezone.utc).isoformat()


def dump(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def identifier(value):
    if not isinstance(value, str) or not gates.ID_RE.fullmatch(value):
        raise ValueError("invalid identifier")
    return value


def safe_name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}", value):
        raise ValueError("unsafe filename")
    return value


def safe_remote(value):
    if not isinstance(value, str) or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", p) for p in value.split("/")):
        raise ValueError("unsafe source path")
    return value


def require_text(obj, name):
    return gates.text_field(obj, name)


def load_catalog(path):
    raw = path.read_bytes()
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("catalog too large")
    catalog = json.loads(raw)
    if catalog.get("schema_version") != 1 or not isinstance(catalog.get("datasets"), list):
        raise ValueError("unsupported catalog")
    entries = {}
    for item in catalog["datasets"]:
        key = identifier(item["id"])
        if key in entries or item.get("status") not in {"approved", "pending", "rejected"}:
            raise ValueError("duplicate ID or invalid status")
        require_text(item, "title")
        entries[key] = item
    return entries, sha(raw)


def validate_approval(item):
    if item.get("status") != "approved":
        raise ValueError("dataset not approved; discovery metadata is not permission")
    a = item["approval"]
    if a.get("scope") != "private_exploratory_gate_qa":
        raise ValueError("approval does not cover private exploratory gate QA")
    for k in ("basis", "review_record"):
        require_text(a, k)
    if not isinstance(a.get("evidence"), list) or not a["evidence"]:
        raise ValueError("missing approval evidence")
    for url in a["evidence"]:
        if not isinstance(url, str) or urllib.parse.urlsplit(url).scheme != "https":
            raise ValueError("approval evidence must be HTTPS URLs")
    for k in ("version", "source_url", "citation", "license", "license_url"):
        require_text(item, k)
    identifier(item["version"])
    if item.get("adapter") not in {"potato_raven_v1", "paired_wav_tsv_v1"}:
        raise ValueError("unimplemented source adapter")
    if item.get("kind") not in {"real", "mock", "synthetic"}:
        raise ValueError("invalid source kind")
    if item.get("reference_origin") not in {"published_human", "published_model", "mock", "unknown"}:
        raise ValueError("invalid reference origin")
    if item["kind"] == "real" and item["reference_origin"] == "mock" or item["kind"] != "real" and item["reference_origin"] == "published_human":
        raise ValueError("source kind conflicts with reference origin")
    if item.get("annotation_scope") not in gates.SCOPES:
        raise ValueError("invalid annotation scope")
    source = item["source"]
    files = source["files"]
    if not isinstance(files, list) or not 0 < len(files) <= MAX_FILES:
        raise ValueError("invalid file count")
    names, total = set(), 0
    repo, commit = source.get("repository"), source.get("commit")
    if (repo is None) != (commit is None):
        raise ValueError("incomplete GitHub source pin")
    if repo is not None and (not REPO.fullmatch(repo) or not HEX40.fullmatch(commit)):
        raise ValueError("source requires a full immutable GitHub commit")
    for f in files:
        name = safe_name(f["file"])
        if name in names:
            raise ValueError("duplicate source file")
        names.add(name)
        size = f["bytes"]
        if type(size) is not int or not 0 < size <= MAX_FILE or not HEX64.fullmatch(f["sha256"]):
            raise ValueError("invalid file size/hash")
        total += size
        if repo is not None:
            safe_remote(f["remote_path"])
            if not HEX40.fullmatch(f["git_blob"]):
                raise ValueError("missing pinned Git blob hash")
        elif "git_blob" in f or "remote_path" in f:
            raise ValueError("GitHub metadata without pinned repository")
    if total > MAX_TOTAL:
        raise ValueError("source exceeds total acquisition cap")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("redirects refused")


def https_get(url, limit, timeout=15):
    # Only fixed public service hosts; no credentials, redirects or arbitrary URLs.
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in {"api.datacite.org", "raw.githubusercontent.com"} or parsed.fragment:
        raise ValueError("network host not permitted")
    opener = urllib.request.build_opener(NoRedirect())
    req = urllib.request.Request(url, headers={"User-Agent": "EarthSpeak-dataset-pipeline/0.1"})
    with opener.open(req, timeout=timeout) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("download exceeds byte cap")
    return data


def discover(catalog_path, query, live=False, fetch=https_get):
    entries, catalog_hash = load_catalog(catalog_path)
    terms = set(re.findall(r"[a-z0-9]+", query.lower()))
    if not terms or len(query) > 200:
        raise ValueError("query must contain terms and be at most 200 characters")
    matches = []
    for item in entries.values():
        haystack = set(re.findall(r"[a-z0-9]+", (item["title"] + " " + " ".join(item.get("keywords", []))).lower()))
        score = len(terms & haystack)
        if score:
            matches.append({"id": item["id"], "title": item["title"], "status": item["status"],
                            "source_url": item["source_url"], "score": score, "note": item.get("note")})
    report = {"schema_version": 1, "created_at": now(), "query": query, "catalog_sha256": catalog_hash,
              "catalog_matches": sorted(matches, key=lambda x: (-x["score"], x["id"])),
              "external_candidates": [], "external_status": "not_requested",
              "policy": "Discovered records are unapproved; rights text is not authorization."}
    if live:
        try:
            params = urllib.parse.urlencode({"query": " AND ".join(sorted(terms)) + " AND types.resourceTypeGeneral:Dataset", "page[size]": 20})
            url = "https://api.datacite.org/dois?" + params
            raw = json.loads(fetch(url, 2 * 1024 * 1024))
            for obj in raw["data"][:20]:
                a = obj["attributes"]
                doi = a.get("doi")
                titles = a.get("titles") or []
                if not isinstance(doi, str) or not titles or not titles[0].get("title"):
                    continue
                report["external_candidates"].append({"doi": doi, "title": titles[0]["title"], "source_url": a.get("url"),
                                                      "rights_metadata": a.get("rightsList", []), "status": "pending"})
            report["external_status"] = "completed"
        except (OSError, ValueError, KeyError, TypeError) as exc:
            report["external_status"] = "failed"
            report["external_error"] = f"{type(exc).__name__}: {exc}"
    return report


def acquire(item, dest, local, network, report, fetch=https_get):
    if (local is None) == (not network):
        raise ValueError("choose exactly one local source directory or explicit network mode")
    source = item["source"]
    if network and not source.get("repository"):
        raise ValueError("network acquisition needs a pinned GitHub source")
    if local is not None and not local.is_dir():
        raise ValueError("source directory missing")
    dest.mkdir()
    receipts = report["acquisition"]
    for f in source["files"]:
        name = f["file"]
        receipt = {"file": name, "expected_sha256": f["sha256"], "expected_bytes": f["bytes"], "status": "started"}
        receipts.append(receipt)
        try:
            if local is not None:
                p = local / name
                if p.is_symlink() or not p.is_file():
                    raise ValueError("missing regular source file or symlink")
                with p.open("rb") as stream:
                    data = stream.read(f["bytes"] + 1)
                receipt["transport"] = "local_snapshot"
            else:
                url = f"https://raw.githubusercontent.com/{source['repository']}/{source['commit']}/{f['remote_path']}"
                receipt.update(transport="pinned_https", url=url)
                data = fetch(url, f["bytes"])
            # Preserve the acquired bounded bytes even if verification fails.
            with (dest / name).open("xb") as stream:
                stream.write(data)
            receipt.update(actual_sha256=sha(data), actual_bytes=len(data))
            if "git_blob" in f:
                receipt.update(expected_git_blob=f["git_blob"], actual_git_blob=git_blob(data))
            if len(data) != f["bytes"] or sha(data) != f["sha256"] or ("git_blob" in f and git_blob(data) != f["git_blob"]):
                raise ValueError("source size/hash mismatch")
            receipt["status"] = "verified"
        except (OSError, ValueError) as exc:
            receipt.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            raise


def manifest_base(item, view):
    return dict(dataset_id=item["id"] + "-" + view["id"], dataset_version=item["version"],
                kind=item["kind"], source_url=item["source_url"], citation=item["citation"],
                license=item["license"], license_url=item["license_url"],
                permission_basis=item["approval"]["basis"], intended_use="Private exploratory gate QA only",
                use_approved=True, annotation_scope=item["annotation_scope"],
                reference_origin=item["reference_origin"], target_scope=view["target_scope"],
                recordings=[], source_pin=item["source"].get("commit"), approval_evidence=item["approval"]["evidence"])


def decode_mp3(source, out):
    # No shell, scripts, remote protocols, gain or resampling.
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-protocol_whitelist", "file,pipe",
                    "-f", "mp3", "-i", str(source), "-map", "0:a:0", "-c:a", "pcm_s16le", "-fs", "8000000", "-n", str(out)],
                   check=True, timeout=60, capture_output=True)
    with wave.open(str(out)) as w:
        duration = w.getnframes() / w.getframerate()
        if abs(duration - 10) > .03 or w.getsampwidth() != 2:
            raise ValueError("unexpected excerpt length or PCM width")
        return {"duration_s": duration, "sample_rate": w.getframerate(), "channels": w.getnchannels()}


def normalize_potato(item, dest, report):
    source, derived = dest / "source", dest / "derived"
    rows = read_json(source / "sample-data.json")
    expected = {f["file"] for f in item["source"]["files"]} - {"sample-data.json"}
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise ValueError("annotation clip inventory differs from approved audio inventory")
    views = item["views"]
    manifests = {}
    for view in views:
        key = identifier(view["id"])
        if key in manifests or not isinstance(view.get("label_filter"), (str, type(None))):
            raise ValueError("invalid or duplicate view")
        manifests[key] = manifest_base(item, view)
    seen_ids, seen_files = set(), set()
    for row in rows:
        rid = identifier(row["id"])
        filename = safe_name(row["recording"])
        clip = CLIP.fullmatch(filename)
        if rid in seen_ids or filename in seen_files or filename not in expected or clip is None:
            raise ValueError("duplicate, unapproved or malformed clip")
        seen_ids.add(rid); seen_files.add(filename)
        if row["source_segment"] != clip[1] + ".wav" or type(row["offset_s"]) is not int or row["offset_s"] != int(clip[3]):
            raise ValueError("source segment/time offset conflicts with pinned filename")
        calls = row["predictions"]["calls"]
        if not isinstance(calls, list):
            raise ValueError("invalid annotation list")
        for call in calls:
            if call.get("source") != "import" or call.get("import_format") != "raven" or not isinstance(call.get("label"), str):
                raise ValueError("reference must be an imported Raven label, not a model prediction")
            for k in ("start_s", "end_s", "low_hz", "high_hz"):
                if type(call[k]) not in (int, float) or not math.isfinite(call[k]):
                    raise ValueError("invalid source numeric field")
        wav = derived / f"{rid}.wav"
        metadata = decode_mp3(source / filename, wav)
        lineage = {"recording_id": rid, "source_file": filename, "original_segment": row["source_segment"],
                   "excerpt_offset_s": row["offset_s"], "source_sha256": gates.digest(source / filename),
                   "decoded_sha256": gates.digest(wav), "audio": metadata, "views": {}}
        report["normalization"].append(lineage)
        for view in views:
            key, filter_label = view["id"], view["label_filter"]
            table = derived / f"{rid}_{key}.tsv"
            selected = [(i, c) for i, c in enumerate(calls, 1) if filter_label is None or c["label"] == filter_label]
            with table.open("x", encoding="utf-8", newline="") as f:
                w = csv.writer(f, delimiter="\t", lineterminator="\n")
                w.writerow(["Begin Time (s)", "End Time (s)", "Annotation", "Low Freq (Hz)", "High Freq (Hz)",
                            "Original excerpt call index", "Original segment", "Excerpt offset (s)", "Source"])
                for i, c in selected:
                    w.writerow([c["start_s"], c["end_s"], c["label"], c["low_hz"], c["high_hz"],
                                i, row["source_segment"], row["offset_s"], c["source"]])
            lineage["views"][key] = {"rows": len(selected), "table_sha256": gates.digest(table)}
            manifests[key]["recordings"].append(dict(recording_id=rid, session_id="powdermill_recording_" + clip[2],
                species_taxon="mixed avian soundscape", audio=wav.name, annotations=table.name, format="raven",
                split="exploratory", source_file=filename, source_segment=row["source_segment"], excerpt_offset_s=row["offset_s"],
                original_mp3_sha256=lineage["source_sha256"]))
    if seen_files != expected:
        raise ValueError("missing approved audio")
    return manifests


def normalize_pairs(item, dest, report):
    # Native paired files: no timing change, decoding, or relabeling.
    source, derived = dest / "source", dest / "derived"
    view = {"id": "references", "target_scope": require_text(item, "target_scope")}
    m = manifest_base(item, view)
    files = {f["file"] for f in item["source"]["files"]}
    used = set()
    for rec in item["recordings"]:
        r = dict(rec)
        for field in ("audio", "annotations"):
            name = safe_name(r[field])
            if name not in files or name in used:
                raise ValueError("unapproved or duplicate paired file")
            used.add(name)
            shutil.copyfile(source / name, derived / name)
        if r["split"] != "exploratory":
            raise ValueError("intake is exploratory only")
        report["normalization"].append({"recording_id": r["recording_id"], "source_audio_sha256": gates.digest(source / r["audio"]),
                                        "source_annotation_sha256": gates.digest(source / r["annotations"]),
                                        "transform": "byte-identical copy"})
        m["recordings"].append(r)
    if used != files:
        raise ValueError("pair inventory differs from approved source files")
    return {"references": m}


def stage(report, name, status, **detail):
    report["events"].append({"stage": name, "status": status, "timestamp": now(), **detail})


def run_pipeline(catalog_path, dataset_id, out, run_id, *, local=None, network=False, retry_of=None, fetch=https_get,
                 trusted_catalog_sha256=REVIEWED_CATALOG_SHA256):
    identifier(run_id); identifier(dataset_id)
    out = out.resolve()
    if any((p / ".git" / "HEAD").is_file() or (p / ".git").is_file() for p in (out, *out.parents)):
        raise ValueError("evidence output must be outside a Git checkout")
    if retry_of is not None:
        identifier(retry_of)
        if retry_of == run_id:
            raise ValueError("retry must use a new ID")
        prior = read_json(out / retry_of / "pipeline_report.json")
        if prior.get("dataset_id") != dataset_id:
            raise ValueError("retry must refer to same dataset")
    dest = out / run_id
    dest.mkdir(parents=True, exist_ok=False)
    report = {"protocol_version": VERSION, "run_id": run_id, "retry_of": retry_of, "dataset_id": dataset_id,
              "created_at": now(), "status": "quarantine", "result_status": "invalid",
              "code_sha256": gates.digest(Path(__file__)), "events": [], "acquisition": [], "normalization": [],
              "gate_runs": {}, "limitations": ["Exploratory reference QA, not biological validation.",
                                              "No semantic label generation or automatic license determination."]}
    active = "approval"
    try:
        stage(report, active, "started")
        entries, catalog_hash = load_catalog(catalog_path)
        report["catalog_sha256"] = catalog_hash
        if not isinstance(trusted_catalog_sha256, str) or not HEX64.fullmatch(trusted_catalog_sha256):
            raise ValueError("trusted catalog digest must be a SHA-256")
        report["trusted_catalog_sha256"] = trusted_catalog_sha256
        if catalog_hash != trusted_catalog_sha256:
            raise ValueError("catalog does not match reviewed policy digest; approval required")
        item = entries[dataset_id]
        dump(dest / "dataset_snapshot.json", item)
        validate_approval(item)
        stage(report, active, "completed", scope=item["approval"]["scope"])
        active = "acquisition"; stage(report, active, "started")
        acquire(item, dest / "source", local, network, report, fetch)
        stage(report, active, "completed", files=len(report["acquisition"]))
        active = "normalization"; stage(report, active, "started")
        (dest / "derived").mkdir()
        if item["adapter"] == "potato_raven_v1":
            manifests = normalize_potato(item, dest, report)
        else:
            manifests = normalize_pairs(item, dest, report)
        if not manifests:
            raise ValueError("no normalized views")
        for key, manifest in manifests.items():
            gates.validate_manifest(manifest)
            dump(dest / "derived" / f"manifest_{key}.json", manifest)
        stage(report, active, "completed", views=list(manifests))
        active = "gate_execution"; stage(report, active, "started")
        for key in manifests:
            result = gates.run(dest / "derived" / f"manifest_{key}.json", dest / "gates", key)
            metrics = [r["evaluation"] for r in result["recordings"] if "evaluation" in r]
            subset = {name: sum(m[name] for m in metrics) for name in ("reference_count", "proposal_count", "matched_count")}
            expected = {r["recording_id"] for r in manifests[key]["recordings"]}
            processed = {r["recording_id"] for r in result["recordings"]}
            accepted = [r["recording_id"] for r in result["recordings"] if r["status"] == "accepted_reference"]
            quarantined = [r["recording_id"] for r in result["recordings"] if r["status"] != "accepted_reference"]
            complete = (result["status"] == "completed" and len(metrics) == len(expected) and expected == processed)
            # Never make a partially evaluated view look like a complete benchmark.
            counts = subset if complete else {name: None for name in subset}
            path = dest / "gates" / key / "report.json"
            report["gate_runs"][key] = {"status": result["status"], "result_status": result["result_status"],
                "report": str(path.relative_to(dest)), "report_sha256": gates.digest(path), **counts,
                "metric_scope": "complete_view" if complete else "withheld_due_to_quarantine",
                "coverage": {"expected_recordings": len(expected), "processed_recordings": len(processed),
                             "evaluated_recordings": len(metrics), "quarantined_recordings": len(quarantined),
                             "not_processed_recordings": len(expected - processed)},
                "evaluated_subset_counts": subset if metrics else None,
                "accepted_recordings": accepted, "quarantined_recordings": quarantined,
                "not_processed_recordings": sorted(expected - processed)}
        good = all(x["metric_scope"] == "complete_view" for x in report["gate_runs"].values())
        stage(report, active, "completed" if good else "quarantine")
        if good:
            report.update(status="accepted_reference", result_status="inconclusive")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, wave.Error, EOFError, subprocess.SubprocessError) as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        stage(report, active, "failed", error=report["error"])
    finally:
        stage(report, "disposition", report["status"])
        # Immutable per-run evidence; no move/delete of raw source or failed attempts.
        dump(dest / "pipeline_report.json", report)
    return report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest="command", required=True)
    d = subs.add_parser("discover")
    d.add_argument("--catalog", type=Path, default=CATALOG)
    d.add_argument("--query", required=True)
    d.add_argument("--live", action="store_true")
    d.add_argument("--out", type=Path, required=True, help="new discovery JSON path")
    r = subs.add_parser("run")
    r.add_argument("--catalog", type=Path, default=CATALOG)
    r.add_argument("--trusted-catalog-sha256", default=REVIEWED_CATALOG_SHA256,
                   help="operator-reviewed catalog digest, supplied through a trusted channel")
    r.add_argument("--dataset-id", required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--run-id", required=True)
    r.add_argument("--retry-of")
    mode = r.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source-dir", type=Path)
    mode.add_argument("--network", action="store_true")
    a = p.parse_args(argv)
    try:
        if a.command == "discover":
            report = discover(a.catalog, a.query, a.live)
            a.out.parent.mkdir(parents=True, exist_ok=True)
            dump(a.out, report)
            print(json.dumps({"catalog_matches": len(report["catalog_matches"]), "external_candidates": len(report["external_candidates"]),
                              "external_status": report["external_status"], "report": str(a.out)}))
            return 2 if report["external_status"] == "failed" else 0
        report = run_pipeline(a.catalog, a.dataset_id, a.out, a.run_id, local=a.source_dir,
                              network=a.network, retry_of=a.retry_of, trusted_catalog_sha256=a.trusted_catalog_sha256)
        print(json.dumps({"run_id": a.run_id, "status": report["status"], "gate_runs": report["gate_runs"],
                          "report": str(a.out / a.run_id / "pipeline_report.json")}))
        return 0 if report["status"] == "accepted_reference" else 2
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
