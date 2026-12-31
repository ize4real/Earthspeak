# EarthSpeak · Crowspeak

EarthSpeak is a supporting infrastructure layer for collecting, segmenting, annotating, and exchanging bioacoustic recordings with traceable provenance. Crowspeak is its corvid-first research pilot. The immediate goal is repeatable, reviewable analysis of calls. This repository does not demonstrate crow-language translation.

## Start here

- [Dataset pipeline v0.1](docs/dataset-pipeline-v1.md): candidate discovery, permission-scoped acquisition, source normalization, deterministic gates and immutable evidence.

- [Gates v0.1 pilot](docs/gates-v1.md): reference import, deterministic QA and exploratory evaluation; [local evidence](docs/gates-v1-local-evidence.md) and [R&D agent runbook](docs/rd-agent-runbook.md).

- [Project status and next step](docs/status.md): what is present in this checkout, what remains unverified, and where to pick up.
- [Prototype and archive index](archive/README.md): which bundles contain mobile, API, ML, or dashboard code and which are only design or validation artifacts.
- [Originals recovered from Drive](docs/originals-import.md): EBS schema packages, Data Hub v0.1, and additional prototype versions.
- [Drive source map](docs/drive-sources.md): ontology, standards notes, developer handoff, and the later prototype.
- [Research sources and data checklist](docs/research.md): where the Project's research materials live and what to record before adding data.
- [Evaluation helper](tools/crowspeak_post_eval_helper.py) and [mock audio fixture](fixtures/mock_crow_01.wav): existing artifacts, not a validated end-to-end pipeline.

## Returning to the code

For the old mobile demo, start with the [mobile app archive](archive/prototypes/field-app/earthspeak_mobile_app_FIXED.zip). It contains both `app-skeleton/` and `server-fastapi/`, plus its own `README_QUICKSTART.md`. The similarly named [validation archive](archive/prototypes/field-app/earthspeak_full_mvp_WITH_VALIDATION.zip) does not contain either app directory. None of the archives is treated as a currently verified release.

The existing [repository license](LICENSE) is unchanged. Check the terms for each external recording, dataset, paper, or model before copying or distributing it.
