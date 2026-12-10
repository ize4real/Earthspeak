# Research sources and data checklist

The **Crowspeak Bird Language Decoder** ChatGPT Project is the working research library. Start with `EarthSpeak_Research_Registry.xlsx` for literature tracking and the ESP datasets overview notes for candidate sources. The notes describe ALP dataset selection, data splits, and source metadata; check the original provider and per-recording terms before use. The workbook, screenshots, and third-party paper were not copied here. Any schema or gate artifact added later should be linked with its exact version, not reconstructed from a summary.

## Before a recording joins a test set

- Record source ID/URL, creator, exact license and attribution, dataset version, species label and confidence, and a checksum for the file used.
- Record only the location granularity needed for the test, plus recording/session identifier, sample rate, and a basic quality note. Keep precise collection locations and contributor details out of the repository.
- Document preprocessing, segment boundaries, reviewer status, and assignment to training, calibration, or held-out evaluation. Keep clips from the same recording or session together.
- Track manifests and derived evaluation outputs in Git. Keep bulk audio, unreviewed uploads, and model weights in controlled storage. Verify that intended use and any redistribution are permitted.

A [study of vocal variation across corvids](https://www.bioacoustics.info/article/geography-and-evolutionary-history-shape-vocal-divergence-ravens-magpies-and-jays) motivates testing across regions. It is not evidence that the same pattern holds in American Crows or that the current segmenter generalizes.
