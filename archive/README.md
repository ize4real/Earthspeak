# Archive index

These are historical snapshots. Bundle descriptions below are based on file listings, not on successful installation or execution. Do not combine overlapping snapshots without comparing versions and configuration.

| Area | Bundle | What is inside |
| --- | --- | --- |
| Combined prototype | [Full stack, October 2025](prototypes/CrowSpeak_Full_Stack_20251021_012734.zip) | ML v2, Next.js dashboard, notebooks, and contributor notes. Contains repeated member paths, so inspect before extracting over existing files. |
| Field app | [Mobile app and server](prototypes/field-app/earthspeak_mobile_app_FIXED.zip) | Expo app skeleton, FastAPI example, validation tools, and a quick-start guide. |
| Field app | [Validation supplement](prototypes/field-app/earthspeak_full_mvp_WITH_VALIDATION.zip) | Validation runner, sample CSV, Makefile, and notes. No app or server source directories. |
| Field app | [Architecture notes](prototypes/field-app/earthspeak_fieldapp_mvp_architecture.zip) · [OpenAPI/SQLite option](prototypes/field-app/earthspeak_fieldapp_option2_openapi_sqlite.zip) | Architecture and upload-worker notes; alternative API contract and local schema. |
| Field app | [Staging snapshot](prototypes/field-app/earthspeak_staging_bundle_v0_1.zip) | Schema and notes plus an environment file. Do not use or redistribute before separately reviewing configuration and secrets. |
| API | [API starter](prototypes/api/crowspeak-api-starter.zip) | Python API entry point and a segment/embed worker; independent of the mobile demo server. |
| ML | [Merged starter](prototypes/ml/crowspeak-ml-starter-merged.zip) · [Standalone ML v2](prototypes/ml/crowspeak-ml-v2.zip) | Starter segmentation, annotator and sanity test; a separate version with embeddings and audio/text experiments. |
| Pilot | [Pilot update v1](prototypes/ml/crowspeak-pilot-update-v1.zip) | Segment and prompt exporters, JSON schemas, and export validation. |
| Dashboard | [Dashboard extensions](prototypes/dashboard/CrowSpeak_Dashboard_Extensions.zip) | Ingest route, metrics page, schema, and label normalization. Also has a repeated member path. |

## Additional original versions

See the [originals import index](../docs/originals-import.md#files-added) for the EBS packages and the additional field app, dashboard, and legacy ML snapshots. It distinguishes standalone work from repackaged duplicates.

## Historical documents

[Scope map](project-docs/crowspeak-mvp-v1-scope-map.pdf) · [Bug notes](project-docs/bugs-and-issues.docx) · [Datasets and pretrained models](project-docs/datasets-and-pretrained-models.docx) · [IKONIC notes](project-docs/ikonic-must-haves.docx) · [Original image](project-docs/image-3.png) · [Previous repository README](original-readme.md)
