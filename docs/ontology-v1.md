# EarthSpeak Ontology v1: implementation reference

This is a concise reference to the formalized v1 section of [EarthSpeak Ontology v1](https://docs.google.com/document/d/1VOEIsGe2A9eZ_6Lf0cthhHvgFhmOEhvuZPEEXHC9jto). It is a corvid-first, species-general **conceptual design**, not the machine-readable EarthSpeak Bioacoustics Schema (EBS) or a new data contract. Names below are design concepts, not a claim that warehouse tables or API fields already exist.

| Layer | Design objects | What to preserve |
| --- | --- | --- |
| Observation | RecordingEvent, Soundscape, ActorObservation | A recording and its provenance are separate from a possibly uncertain species or actor observation. |
| Segmentation | VocalSegment | Start and end times, quality flags, and the relationship to the recording. A segment is an acoustic unit; it carries no assumed meaning. |
| Patterns | ClusterSet, CallUnitHypothesis | Record the model and method version. A provisional interpretation can change without replacing the underlying cluster identity. |
| Context and sequence | ContextVector, call sequences and contextual hypotheses | Preserve order, timing, and context separately from a proposed behavioral interpretation. |
| Function | FunctionalRole and probabilistic role mappings | Keep proposed functions conditional and uncertain where the evidence is ambiguous. |
| Evidence and review | EvidenceBundle, HumanValidation | Attach supporting or contradictory evidence and record reviewer decisions separately from the original observation or model output. |

## First alignment check

Start with one recording, one reviewable set of segment boundaries, one quality decision, and a record of the tool and settings that produced it. Map those four pieces to a verified machine-readable schema before adding clusters or labels. Do not assume the export schema in the old pilot bundle is the current EBS schema. Keep precise locations and contributor information out of Git.
