# Sprint 03a — external Voxaboxen exchange (v0.1.0)

## Intent and status

EarthSpeak uses published tools instead of reimplementing the detector. This
independent file-based adapter **does not implement or run Voxaboxen itself**.
It prepares the exact audio accepted by Gates v0.1.2, imports externally emitted
Raven-compatible forward prediction tables, and compares their temporal boxes
with the energy baseline against the same references with the same one-to-one
IoU matcher. It needs no PyTorch, GPU, model API, or network in CI.

Upstream source: [Earth Species Project / Voxaboxen](https://github.com/earthspecies/voxaboxen),
pinned reviewed source contract at commit
`20cf96636620aba466d393fd84ffb272667d3611` (AGPL-3.0; inspect the pinned
[LICENSE](https://github.com/earthspecies/voxaboxen/blob/20cf96636620aba466d393fd84ffb272667d3611/LICENSE),
[README](https://github.com/earthspecies/voxaboxen/blob/20cf96636620aba466d393fd84ffb272667d3611/README.md),
[inference implementation](https://github.com/earthspecies/voxaboxen/blob/20cf96636620aba466d393fd84ffb272667d3611/voxaboxen/inference/inference.py),
and [export implementation](https://github.com/earthspecies/voxaboxen/blob/20cf96636620aba466d393fd84ffb272667d3611/voxaboxen/evaluation/evaluation.py)).
No upstream source, model weights, or dependencies are copied into EarthSpeak.
The paper is Hoffman et al., [Robust detection of overlapping bioacoustic sound
events](https://arxiv.org/abs/2503.02389). The software and checkpoints, underlying
encoder, and each dataset component have distinct license and provenance
requirements. Keep the external process isolated; comply with the upstream
license and obtain review before distribution or service deployment. The
bridge is not a legal determination of compatibility.

A trained task-specific detection checkpoint and matching params YAML are
required; an encoder checkpoint alone is not a detector. No compatible trained
corvid detector or separately reviewed model artifact is available in this
implementation. The authors show training first, then inference. Their
[benchmark archive](https://zenodo.org/records/15507508) includes Powdermill:
any detector trained/evaluated on that corpus may overlap our existing excerpts.
The two Powdermill reference views remain exploratory; no training or
confirmatory split is enabled before issue #6. Do not download the full
benchmark archive merely to prepare this bridge. Review each source's license
and training-use terms separately. The current approved 10-excerpt subset was
approved for private gate QA; explicitly record an inference-use decision
before any external inference and never use it for training on that approval.

## 1. Prepare (works now)

From the EarthSpeak root, e.g. after the dataset pipeline produced the local
Powdermill run directory (use its actual path):

```sh
python -m modules.voxaboxen_bridge.run prepare \
  --manifest /private/powdermill/derived/manifest_all.json \
  --input-root /private/powdermill \
  --out /private/vox-runs --run-id powdermill-all-prep
```

The new run contains `preparation.json`, `baseline/report.json` and
`inference_info.csv` (columns `fn,audio_fp`; no reference labels).
Record the printed preparation SHA-256 in trusted run notes. All recordings
must pass existing gates and be marked exploratory. The bridge does not alter
or resample audio; the pinned upstream loader controls its own preprocessing.
The input CSV contains local absolute paths, so run on the same machine or
regenerate preparation on the authorized target machine. Keep all inputs,
CSV, and evidence private. Re-run preparation if audio or bridge code changes.
No detector execution happens in this step.

## 2. External model execution (not executed by this PR)

After source/weights/encoder/runtime and training data provenance are reviewed,
run the pinned upstream code in a separate isolated environment with matching
dependencies, hardware, and a new private experiment output directory. Review
params paths, clip length, encoder dependencies, and upstream deserialization
risk. Treat model/checkpoint files as executable-risk inputs; never deserialize
untrusted checkpoints just because they have a hash. Use only independently
trusted artifacts, no credentials/network in the model process where feasible.

The pinned upstream CLI accepts a checkpoint override and forward-only mode.
Illustrative command, after setup of the separate reviewed environment:

```sh
cd /path/to/reviewed/voxaboxen
python main.py inference \
  --model-args-fp=/private/model/params.yaml \
  --model-checkpoint-fp=/private/model/final-model.pt \
  --file-info-for-inference=/private/vox-runs/powdermill-all-prep/inference_info.csv \
  --detection-threshold=0.5 --classification-threshold=0.5 \
  --disable-bidirectional
```

This first adapter intentionally uses forward outputs only. The pinned
upstream bidirectional combination branch has apparent naming/argument
mismatches; its combined output is not assumed to work. Verify actual
runtime behavior before supporting it. Some upstream clips may be skipped
(e.g. too short, unreadable); absence of a TSV must never become zero events.
The inference directory is under the experiment directory specified in the
model params. Use a fresh output directory: stale or ambiguous files fail
collection, and a stale single file cannot be detected from filenames alone.
Keep actual command, environment, logs, and hashes in the run record.

## 3. Collect and compare

Create a reviewed model metadata JSON with this structure (placeholders are
NOT approvals or model artifacts; replace them with verified records).
```json
{
  "origin": "external_voxaboxen",
  "model": {
    "name": "Reviewed detector ID/version",
    "source_url": "https://example.org/actual-model-source",
    "upstream_commit": "20cf96636620aba466d393fd84ffb272667d3611",
    "code_license": "AGPL-3.0",
    "code_license_url": "https://github.com/earthspecies/voxaboxen/blob/20cf96636620aba466d393fd84ffb272667d3611/LICENSE",
    "checkpoint_license": "Actual reviewed checkpoint terms",
    "checkpoint_license_url": "https://example.org/actual-terms",
    "checkpoint_sha256": "actual 64-character lowercase SHA-256",
    "params_sha256": "actual 64-character lowercase SHA-256",
    "review_record": "Model, encoder, runtime and rights review reference",
    "training_data_and_overlap": "Source datasets/splits and known or unknown overlap",
    "runtime": "Actual environment, device, command and log reference",
    "output_mode": "forward",
    "use_scope": "private_exploratory_inference",
    "detection_threshold": 0.5,
    "classification_threshold": 0.5
  },
  "dataset_inference_review": {
    "dataset_id": "powdermill-potato-v1",
    "use_scope": "private_exploratory_inference",
    "review_record": "Separate reviewed data-use decision reference"
  }
}
```

```sh
python -m modules.voxaboxen_bridge.run collect \
  --preparation /private/vox-runs/powdermill-all-prep/preparation.json \
  --expected-preparation-sha256 PREPARATION_SHA_FROM_STEP_1 \
  --model-metadata /private/model/reviewed_metadata.json \
  --checkpoint /private/model/final-model.pt --params /private/model/params.yaml \
  --upstream-root /private/model/experiment/inference \
  --out /private/vox-runs --run-id powdermill-all-collect

python -m modules.voxaboxen_bridge.run compare \
  --preparation /private/vox-runs/powdermill-all-prep/preparation.json \
  --expected-preparation-sha256 PREPARATION_SHA_FROM_STEP_1 \
  --receipt /private/vox-runs/powdermill-all-collect/receipt.json \
  --expected-receipt-sha256 RECEIPT_SHA_FROM_COLLECTION_JSON \
  --predictions-root /private/vox-runs/powdermill-all-collect/predictions \
  --out /private/vox-runs --run-id powdermill-all-compare
```

Collection verifies reviewed checkpoint and params hashes without loading
them, expects exactly one forward table per recording, and copies validated
tables to canonical names with source and audio hashes in a receipt.
A trusted external runner can instead produce the same receipt structure
(schema_version: 1, preparation_sha256, origin, model, dataset_inference_review,
predictions: list of recording_id, audio_sha256, file: ID.tsv, sha256).
Check and pin the receipt digest independently. Hashes validate bytes against
the supplied reviewed pins; they cannot attest that the model actually produced
them or determine legal rights. Use a trusted isolated runner and preserve logs;
the bridge does not attest execution. No model is downloaded, executed or
approved by this PR.

Raw detection/class scores and model labels are kept separate from source
annotations and may be uncalibrated. Reject malformed/nonfinite/out-of-range
times or probabilities, missing tables and mismatched hashes; retain overlaps.
Header-only valid table is zero detections. Missing output is a failure.
Explicitly marked mock predictions are allowed only on mock/synthetic input.
No aggregate comparison is emitted unless every recording is evaluated.
Both methods report labeled-reference match fraction and onset/offset error
at the same fixed IoU (default 0.5). No precision, F1, classification accuracy,
claimed biological semantics, or model improvement threshold; labels may be
incomplete and unmatched proposals may be legitimate events. A completed
comparison remains inconclusive as a scientific result. Use a separate crow
view with the same audio and references filtered to AMCR; class-agnostic
temporal matching against that view is **not** crow detection accuracy.

## Evidence and next gate

Local and CI tests use only checked-in mock/generated fixtures. The same approved
private Powdermill source was used for local preparation (10/10 recordings,
100 all-bird reference intervals / 1 energy match and 8 crow intervals / 0
energy matches). No neural outputs were manufactured for real audio. Nothing
is trained and no model comparison number exists yet.

Next: identify and approve a compatible trained detector, or acquire a
separately training-authorized annotated corvid corpus and implement issue #6
(dataset-wide near-duplicate audit, channel-copy equivalence, negative control
policy and grouping) before training. Run first real inference with
immutable logs, report failure/skip coverage, then compare. A trained
Powdermill model would only be a smoke/exploratory comparison here.
