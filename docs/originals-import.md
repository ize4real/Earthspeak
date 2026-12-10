# EarthSpeak originals recovered from Drive

This import preserves the bytes of 32 technical files and archives copied from iCloud to Google Drive. It does not declare any of the historical artifacts a current release. The [checksum manifest](originals-import.sha256) records the imported files.

## Schema and validator

- The [EBS skeleton](../archive/standards/ebs/EBS_repo_skeleton_universal_language.zip) contains `schema/ebs.schema.json`, `tools/ebs_check.py`, a crow example, OpenAPI, and governance files.
- The [extended EBS bundle](../archive/standards/ebs/EBS_universal_language-repo_extended_v2.zip) uses the same schema identifier but has different schema contents, with annotation, QA and ethics sections, additional examples, and a standards crosswalk. Its validator is byte-identical to the skeleton’s. Treat the two as distinct drafts and pin the exact bundle when comparing results; neither is marked canonical here.
- The [SQL test pack](../archive/standards/ebs/ebs_v1_testpack.zip) is a separate fixture for local Postgres. Its documented connection examples point to localhost. It was not run.
- The [Universal Data Hub v0.1](../formats/universal-data-hub/v0.1/README.md) is separate from those EBS packages. The [spec](../formats/universal-data-hub/v0.1/SPEC_v0.1.md), five JSON Schemas, and export validator are checked in as original files. The ZIP contains identical copies of these eight files, so it is not committed a second time.

Both EBS schema documents passed a JSON Schema structure check; each bundled crow, finch, and whale example validated against the schema shipped with that example. The five Data Hub schemas also passed a structure check. No archived scripts or applications were executed.

## What was skipped

- **2** exact duplicates within the Drive folder and **16** exact matches already in this repo or the companion private MVP repo.
- **10** redundant representations: the standalone ML notebooks bundle is already covered by the full-stack archive; three old-computer wrappers contained already accounted-for nested bundles; five loose validation files duplicate an existing archive; the Data Hub ZIP duplicates the eight imported source files.
- **50** other files stay in Drive, including raw chat exports, third-party papers, bulk media, business or licensing material, and logs. Nothing in Drive was deleted or moved. Standalone Segmentation and Annotation Gate specs were not confirmed by this import.

## Files added

### Standards and formats

- [README.md](../formats/universal-data-hub/v0.1/README.md)
- [SPEC_v0.1.md](../formats/universal-data-hub/v0.1/SPEC_v0.1.md)
- [ebs_v1_testpack.zip](../archive/standards/ebs/ebs_v1_testpack.zip)
- [EBS_repo_skeleton_universal_language.zip](../archive/standards/ebs/EBS_repo_skeleton_universal_language.zip)
- [EBS_universal_language-repo_extended_v2.zip](../archive/standards/ebs/EBS_universal_language-repo_extended_v2.zip)
- [validate_exports.py](../formats/universal-data-hub/v0.1/tools/validate_exports.py)
- [dataset.schema.json](../formats/universal-data-hub/v0.1/schemas/dataset.schema.json)
- [labels_line.schema.json](../formats/universal-data-hub/v0.1/schemas/labels_line.schema.json)
- [prompts_line.schema.json](../formats/universal-data-hub/v0.1/schemas/prompts_line.schema.json)
- [recording.schema.json](../formats/universal-data-hub/v0.1/schemas/recording.schema.json)
- [segments.schema.json](../formats/universal-data-hub/v0.1/schemas/segments.schema.json)

### Prototype snapshots

- [crowspeak-next-dashboard.zip](../archive/prototypes/dashboard/crowspeak-next-dashboard.zip)
- [crowspeak-ml-starter.zip](../archive/prototypes/ml/crowspeak-ml-starter.zip)
- [crowspeak-dashboard.zip](../archive/prototypes/dashboard/crowspeak-dashboard.zip)
- [crowspeak-app-starter.zip](../archive/prototypes/dashboard/crowspeak-app-starter.zip)
- [earthspeak_full_mvp_FULL.zip](../archive/prototypes/field-app/earthspeak_full_mvp_FULL.zip)
- [earthspeak_field_app_v2.zip](../archive/prototypes/field-app/earthspeak_field_app_v2.zip)
- [earthspeak_full_mvp_bundle_for_test.zip](../archive/prototypes/field-app/earthspeak_full_mvp_bundle_for_test.zip)
- [earthspeak_ml_backbone_scaffold.zip](../archive/prototypes/legacy-ml/earthspeak_ml_backbone_scaffold.zip)
- [earthspeak_mvp_dev_bundle.zip](../archive/prototypes/legacy-ml/earthspeak_mvp_dev_bundle.zip)
- [earthspeak-ml-system_v1_full_colab.zip](../archive/prototypes/legacy-ml/earthspeak-ml-system_v1_full_colab.zip)
- [earthspeak_mvp_dev_bundle_with_embeddings.zip](../archive/prototypes/legacy-ml/earthspeak_mvp_dev_bundle_with_embeddings.zip)

### Technical notes and tools

- [Agent for Dataset Search.pdf](../archive/project-docs/technical/Agent%20for%20Dataset%20Search.pdf)
- [Gemini App prototype V1 (Independant).pdf](../archive/project-docs/technical/Gemini%20App%20prototype%20V1%20%28Independant%29.pdf)
- [CrowSpeak_Import_Mapping.ipynb](../archive/project-docs/technical/CrowSpeak_Import_Mapping.ipynb)
- [EarthSpeak_Field_Kit_Whitepaper_Phase2.5.pdf](../archive/project-docs/technical/EarthSpeak_Field_Kit_Whitepaper_Phase2.5.pdf)
- [EarthSpeak_Gamification_Design_Bible_v2.pdf](../archive/project-docs/technical/EarthSpeak_Gamification_Design_Bible_v2.pdf)
- [Research Monitoring Agent CLAUDE.pdf](../archive/project-docs/technical/Research%20Monitoring%20Agent%20CLAUDE.pdf)
- [rebrand_crowspeak_to_earthspeak.mjs](../archive/project-docs/technical/rebrand_crowspeak_to_earthspeak.mjs)
- [EarthSpeak_Computational_Biosemiotics_Primer.pdf](../archive/project-docs/technical/EarthSpeak_Computational_Biosemiotics_Primer.pdf)
- [EarthSpeak_Scientific_Evidence_of_Feasibility_2025.pdf](../archive/project-docs/technical/EarthSpeak_Scientific_Evidence_of_Feasibility_2025.pdf)
- [EarthSpeak_Scientific_Alignment_Notes  FinchGPT (.pdf](../archive/project-docs/technical/EarthSpeak_Scientific_Alignment_Notes%20%20FinchGPT%20%28.pdf)
