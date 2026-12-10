# EarthSpeak Spec v0.1 — A Unified Data Standard for Bioacoustics ML
**EarthSpeak Foundation** • Maintainer: **Israel V. Ortiz**

## Abstract
Fragmentation of data formats in bioacoustics and animal communication ML prevents interoperability across detection, separation, captioning, and syntax models. We present **EarthSpeak**, an open JSON-based standard defining five artifacts—`recording.json`, `segments.json`, `prompts.jsonl`, `labels.jsonl`, and `dataset.json`—with validators and reference tooling. EarthSpeak enables plug‑and‑play exchange between independent pipelines (e.g., source separation, few/zero‑shot detection, audio→language models, sequence models), accelerating reproducible research and field‑to‑lab collaboration.

## Background
Recent advances combine specialized components: source separation (e.g., U‑Net/PIT), overlap‑robust detection (onset/offset boxes), audio embeddings (BEATs), instruction‑following audio‑language models, and Transformer‑based sequence modeling of animal syllables. However, absent a shared data contract, each model family emits incompatible outputs, raising the activation energy for cross‑model analysis and meta‑studies.

## Methods — Schema Design
EarthSpeak defines minimal, composable JSON artifacts:
- **`recording.json`** — acquisition metadata (sample rate, device, time/GPS, privacy, license).
- **`segments.json`** — time‑localized events (start/end in seconds), confidences, and optional class predictions; supports overlap via independent “boxes” and records detector provenance.
- **`prompts.jsonl`** — instruction examples for audio→language tasks with contextual fields (taxonomy, habitat, time); one JSON per line for streaming.
- **`labels.jsonl`** — human/model annotations with method and confidence, allowing consensus and audit trails.
- **`dataset.json`** — manifest of recording paths and checksums for reproducibility.

All schemas are Draft‑07 JSON Schema with SemVer via `spec_version`. Vendors may attach **namespaced extensions** (`x-org-*`) without breaking base semantics.

## Implementation
We provide: (i) JSON Schemas, (ii) a CLI validator, and (iii) empty examples directory for dataset authors. Reference producers include the CrowSpeak Pilot (field recordings → segments/prompts) and converters from common lab tools (Praat TextGrid, Raven tables) planned for v0.2.

## Interoperability Examples
- *Detection & Separation*: `segments.json` aligns with onset/offset “box” practices and can ingest outputs from overlap‑aware detectors and source‑separation post‑processing.
- *Audio→Language*: `prompts.jsonl` supports captioning, call‑type, and counting tasks consumed by instruction‑tuned audio‑language models.
- *Sequence Modeling*: `segments.json` + tokenization metadata (future `tokens.json`) enable Transformer decoders to learn vocal syntax.
- *Benchmarking*: Manifests allow packaging EarthSpeak datasets for standardized evaluation sets.

## Discussion
A common exchange format lowers friction among labs and citizen‑science platforms, enabling meta‑analysis across species and environments. We argue that open standards are **multipliers**: they turn isolated model improvements into ecosystem‑level progress. Governance via a lightweight GitHub workflow balances stability with extensibility.

## Conclusion
EarthSpeak Spec v0.1 offers a practical foundation for planetary‑scale bioacoustic collaboration. By converging on a small set of interoperable artifacts, we enable faster learning loops between field collection and advanced ML systems. Future releases will add `tokens.json`, embedding containers, and formal converters for popular tools.

---
*Organization: EarthSpeak Foundation* • *Maintainer: Israel V. Ortiz* • *Version: v0.1.0*
