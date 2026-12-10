# EarthSpeak Spec v0.1
**EarthSpeak Foundation** • Maintainer: **Israel V. Ortiz**

EarthSpeak is an **open data standard** for bioacoustics and cross-species communication research.
It defines a small set of interoperable JSON artifacts so independent models and datasets can plug-and-play.

## Core Artifacts
- **recording.json** — file-level metadata (device, time, GPS, privacy, license)
- **segments.json** — onset/offset event boxes (overlap-friendly; confidences; Voxaboxen-compatible)
- **prompts.jsonl** — instruction lines for audio→language tasks (caption, call_type, count)
- **labels.jsonl** — human/model annotations with provenance
- **dataset.json** — top-level manifest listing included recordings and paths

See `/schemas/*.json` for exact definitions.

## Validation
Use the included CLI (requires `jsonschema`):
```bash
python tools/validate_exports.py --recording examples/recording.json
python tools/validate_exports.py --segments  examples/segments.json
python tools/validate_exports.py --prompts   examples/prompts.jsonl
python tools/validate_exports.py --labels    examples/labels.jsonl
python tools/validate_exports.py --dataset   examples/dataset.json
```

## Versioning
Semantic Versioning (SemVer). This release is **v0.1.x**. Non-breaking additions may appear in the patch version (0.1.1, 0.1.2). Breaking changes will be batched into v0.2.

## Extensions
Vendors and labs may add namespaced extension keys, e.g. `x-esp-*`, `x-tohoku-*`.
Extensions MUST NOT break base-field meanings.

## Relationship to CrowSpeak
**CrowSpeak** is the pilot implementation that generates EarthSpeak-compliant exports from field recordings (crows first, more species later).

## License
Schemas and docs © EarthSpeak Foundation — permissive open license (to be finalized).
