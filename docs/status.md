# Project status

## What is on GitHub

| Area | Current evidence |
| --- | --- |
| Field app and API | Historical mobile and server prototypes are indexed in the [archive](../archive/README.md). A later consolidated snapshot is identified in the [developer handoff](field-app-handoff.md). Neither has been retested. |
| ML and segmentation | The pilot drop-in includes a segmentation script and export schemas; the older ML starter includes another segmentation implementation. Neither is established here as the canonical Segmentation Gate. |
| Annotation and evaluation | Dashboard and annotation prototypes are archived. The [standalone evaluation helper](../tools/crowspeak_post_eval_helper.py) is tracked as code. No evaluation results are claimed here. |
| EarthSpeak schema and gates | The [Ontology v1 design](ontology-v1.md) is mapped. The [originals import](originals-import.md#schema-and-validator) recovered two EBS ZIPs with distinct schema variants and the same validator, plus Universal Data Hub v0.1. Standalone gate specs and the authoritative EBS revision are still unverified. |
| Research and data | The research registry and literature are kept with the ChatGPT Project. The checked-in [mock recording](../fixtures/mock_crow_01.wav) can be used as a smoke-test input, not evidence of field performance. |

## Gates v0.1 pilot

A reference-import and validation pilot is now proposed in [Gates v0.1](gates-v1.md). Local regression tests and a mock fixture passed; see [the evidence](gates-v1-local-evidence.md). It does not yet establish field performance or the canonical historical gate specification, nor does it export invented confidence values into the Data Hub schema. Next: obtain a small authorized real RookID subset, run the gates unchanged, and independently review the results.

## Next engineering step (historical baseline plan)

**Establish one repeatable Segmentation Gate baseline.** Locate the current gate spec and choose or implement one segmenter entry point. Record its version, configuration, inputs, output schema, and review procedure. Run one fixture through it and save the resulting segment boundaries and validation log. Keep the original audio unchanged.

Only after that baseline is reproducible, try the proposed cross-region experiment: freeze the settings after a local pilot, score them on separately sourced American Crow recordings from another region, and compare missed calls, incorrect splits or merges, and timing errors against manually reviewed boundaries. Separate recordings by site or session and track recording quality so differences in microphone or noise are not mistaken for geography. This experiment is proposed, not started.
