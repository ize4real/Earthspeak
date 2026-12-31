# Local engineering evidence — Gates v0.1

Tests: Python 3.12; `python -m unittest discover -s tests -v`.
16 tests passed. Covered silence, tiny/empty input, stereo anti-phase, overlapping
references, unknown callers, schema/header errors, malformed boundaries, quarantine,
append-only run IDs, split leakage, one-to-one matching, and partial annotations.

Smoke: checked-in mock_crow_01.wav (16 kHz mono, 1.56775 s) and an illustrative
reference table based on the previous archived segmenter's output. This is not
independently labeled, not field data and not a measurement of detection accuracy.
Settings: block 20 ms, RMS threshold 0.02, IoU 0.5.

| Metric | Observed |
| --- | ---: |
| Reference intervals | 3 |
| Energy proposals | 3 |
| Matched | 3 |
| Mean absolute onset error relative to mock references | 0.00333 s |
| Mean absolute offset error relative to mock references | 0.00833 s |

Proposals: [0.00, 0.22], [0.52, 0.72], [1.02, 1.26] seconds. Zero samples
test produced no proposals; very short valid audio did not crash; empty input
failed the integrity check. No field-level accuracy, precision, F1, caller identity
or semantic interpretation was established. Zenodo download endpoint timed out.
Real-data run pending.
