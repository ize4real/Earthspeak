# EarthSpeak Gates v0.1.2 — adopt, validate, refine

Status: engineering pilot, not a biological standard or a validated corvid detector.
This implements a reference-import gate for existing scientific annotations rather than
reconstructing unverified historical gate specifications.

## Run

From repository root, Python 3.12+ (no external Python dependencies):

    python -m unittest discover -s tests -v
    python -m modules.gates_v1.run --manifest fixtures/gates_v1/mock_manifest.json --input-root fixtures --out /tmp/earthspeak-gates --run-id mock-001

For real data, copy the mock manifest outside the repo, replace its details and paths
with one authorized paired recording and annotation file, and set a new run ID.
Use `format: rookid` for RookID TSV or `format: raven` for a single-recording Raven
selection table with Begin Time (s), End Time (s), Annotation. Ensure Raven times
are relative to the supplied file, not an entire multi-file Raven project.
The pilot accepts 16-bit PCM WAV and preserves channels. Other input formats need a
separate, documented conversion derivative; preserve original bytes and time origin.
Use an annotation table with the header even if there are no annotated rows.
All manifest audio/annotation paths must resolve inside the manifest directory by
default. A trusted operator can explicitly pass --input-root for a wider directory
that also contains the manifest (the historical mock fixture uses this). The
manifest itself cannot enlarge the scope, and resolved escapes including symlinks
are rejected before input reads. This is a local trust boundary, not an OS sandbox;
do not run against a concurrently modified or adversarial filesystem.

Set `kind: real`, dataset version, citation, source/rights URLs, actual permission basis,
intended use, target scope, annotation scope, source origin and explicit use approval.
Approval is a documented human assertion, not an automated license determination.
Keep reports and data outside the public repo unless individually cleared for publication.
A source's open access does not authorize every downstream use.

## First candidate: RookID

- Martin, Adam, Obin and Dufour (2022), RookID, version 2022v1:
  https://doi.org/10.5281/zenodo.6091940
- Source documents multichannel 48 kHz, 16-bit WAV with paired TSV.
  Header: Source, Start, End, Event, Comment. A single observer annotated the
  captive colony's rook vocalizations, not all sounds; source `Inc` = unknown
  individual, `Pls` = multiple unresolved callers. Preserve these codes.
- The author's thesis reports CC BY 4.0 for the dataset:
  https://cian.lis-lab.fr/pub/ManuscritThese_KillianMARTIN_CorbeauxFreux.pdf
  Verify the current record/license and any per-file conditions before ingest;
  screen recordings for incidental identifiable people.
- Prefer a small authorized subset of 1–3 original recording/TSV pairs, not bulk
  download. Keep file/session groups together. Mark the initial subset exploratory.
  Use the source's published split file as provenance, but audit session/site and
  individual leakage before claiming generalization.
- Network request to Zenodo API timed out in development; no real recording or
  reference table was acquired. Adapter tests use explicitly synthetic rows.
- Secondary candidate: ESP Voxaboxen https://github.com/earthspecies/voxaboxen
  and benchmark https://zenodo.org/records/15507508 (licenses per component).
  The Wascher corvid reference dataset is private, not an approved download.
  University of León carrion crow study is a methods reference; its linked
  Figshare collection is not an open annotated audio archive.

## Rules and outputs

Each run creates a new directory and report.json; an existing run ID cannot be
overwritten. Store these outside Git for real data. Explicit retry_of links a
new run; no automated tuning to force a pass. Every processing error is retained
in the report; invalid rows quarantine the recording and withhold its metrics.
No source audio/annotation writes. Hash both inputs, record source/session IDs,
split, protocol and code hash, sample rate/channels/duration, raw source fields,
quality checks, accepted and quarantined rows, acoustic proposals and match results.
Report timestamps differ by run. Scientific status is inconclusive for exploratory
completed runs, invalid for quarantined runs; neither is scientific disconfirmation.
No automatic deletion, label replacement or assumption of meaning.

- Manifest: explicit use permission, recording identity, source origin and scope;
  case-insensitive session groups and whole-file hashes cannot cross splits
  within a manifest. Canonical PCM SHA-256 (independent of RIFF metadata, hashing
  sample bytes) also detects identical audio content across splits and invalidates
  the whole run without evaluation metrics. This does not detect edited, resampled,
  cropped or acoustically similar clips, shared individuals under different IDs,
  or leakage across separate manifests; audit dataset-wide splits before model training.
- Audio: decodable PCM, nonempty, rate bounds, valid RIFF chunk extents and
  padding, exactly one format and one data chunk, consistent byte rate and block
  alignment, no extra bytes outside the declared RIFF container, and a data chunk whose declared byte count is divisible by channel
  count times sample width, and exact reads of every frame. Incomplete or
  truncated PCM is quarantined with an explicit AUDIO_INTEGRITY failure; no
  metrics are issued. The rule supports RIFF/WAVE, not RF64 or multiple data
  chunks. An internally consistent but incorrect sample rate cannot be inferred
  from the waveform alone; optionally supply independent source metadata in
  manifest recording fields expected_sample_rate_hz, expected_channels and/or
  expected_frames. Mismatches quarantine audio. Clipped samples and silence are flags rather than blanket rejection. A fully silent file with
  a reported vocal event is quarantined for review.
- Segmentation: finite boundaries within actual recording duration, positive
  lengths, accept overlapping intervals, preserve source row and original timeline.
- Annotation: exact source labels/fields remain separate from generated hypotheses;
  unknown/blank labels are allowed and flagged, never guessed.
- Energy baseline: simple 20 ms block maximum channel RMS, threshold 0.02 by
  default, not calibrated, not a classifier. No invented confidence scores.
- Evaluation: deterministic one-to-one maximum-cardinality matching at temporal
  IoU >= 0.5 (configurable), labeled-reference match fraction and boundary MAE.
  Unmatched energy proposals are not false positives; no precision/F1 because
  the target scopes differ and label completeness cannot be assumed.

## Existing schema alignment

The report's per-recording identity, source timestamps, duration, source row and
label layers map conceptually to the existing ontology and Data Hub v0.1. This is
a pilot evidence sidecar, not an EBS/ESO replacement. Data Hub segments.schema.json
currently requires windows_hz, onset/offset confidence, direction and NMS score;
published manual reference intervals do not provide these. Do not invent values
to satisfy it. A future review should add a separate reference-event exchange
schema or optional provenance-aware fields. The original schemas remain unchanged.

## Boundaries and follow-up

No source separation, A/V context synchronization, specialist identification,
new transformer, production data store, or persistent autonomous service yet.
This is intentionally a local pilot with a deterministic evaluation path. Later
add a version-pinned detector adapter (Voxaboxen), independent labeled reference,
a separate non-target/no-event control, and a pre-registered comparison before
any claims. Preserve positive, negative, invalid and inconclusive outcomes.

## Invocation and approval boundaries
Invalid finite/nonfinite numeric thresholds with a safe new run ID produce a
quarantine report. Invalid or unsafe run IDs, reused paths and malformed command
arguments are rejected before creating an output directory; the CLI exits 2
(or argparse usage error), by design. Never use an unsafe ID to form a report path.
Standalone gates treat use_approved as a trusted operator assertion. For
automated source acquisition, use the catalog-pinned dataset pipeline; neither
raw manifest flags nor matching checksums prove licensing rights.
