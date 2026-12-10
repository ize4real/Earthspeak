# Contributing to EarthSpeak and Crowspeak

Use this repository for reproducible work on bioacoustic data collection, segmentation, annotation, and interoperability. This guide adapts the draft contributor notes for EBS to the files actually present here.

- For a bug, describe the input, expected result, actual result, and software or schema version. Use a synthetic or redistributable test fixture rather than attaching unreviewed field recordings.
- For a schema or vocabulary change, explain the problem, show a small before/after record, and state whether older records remain valid. Record the exact schema ID and version only once the authoritative schema has been verified; historical prototype schemas are not a substitute.
- For a new dataset or standards mapping, record provenance, per-item rights and attribution, the target vocabulary, and any information lost in the mapping. Keep precise locations, secrets, personal data, and bulk audio out of Git.
- For segmentation or annotation changes, note the test fixture, how boundaries were reviewed, what was measured, and what could not yet be verified.

See the [project status](docs/status.md), the [data checklist](docs/research.md), and the repository [license](LICENSE). The existing license was not changed by this guide; external assets may have different terms.
