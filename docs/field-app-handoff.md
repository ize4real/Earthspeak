# Field app developer handoff

## Which bundle to use

- The [older mobile ZIP in this repository](../archive/prototypes/field-app/earthspeak_mobile_app_FIXED.zip) contains the Expo skeleton and a FastAPI example together. Use it to reproduce the original quick-start.
- The [December 2025 consolidated snapshot](https://github.com/ize4real/earthspeak-mvp/blob/main/EarthSpeak_MainBuild_Consolidated_2025-12-25.zip) is in a separate private repo. Its ZIP contains an Expo app under `apps/field-app/`, Python segmentation/captioning under `ml/`, database/RLS/RPC definitions under `supabase/`, and onboarding and volunteer task docs. Those are file-list findings, not proof that the snapshot installs, that the backend is deployed, or that its segmentation is the canonical gate.

## Which design checks still matter

The [technical handoff](https://docs.google.com/document/d/1PgCAak-_-aUTjR8gy03UuqR57QuyhEKK0_j9ypjx-Bw), [stack map](https://docs.google.com/document/d/1tmJjWiQDrTABFG_A-cXjDKtFJ2V35bE9Wnu0LIX_LTE), and [field app roadmap](https://docs.google.com/document/d/13YopyD0Icr2L7yRcEO_zM4Kz_9s-s8whUU1LNiXbCoQ) describe the intended capture-to-review loop. Use them to prioritize these checks before adding new features:

1. **Capture and persist.** Record a clip, keep it through an offline app restart, and avoid losing or copying it when connectivity returns.
2. **Identify and validate.** Tie the clip and metadata to a stable ID or hash. Record clipping/noise and deduplication outcomes without treating the historical upload thresholds as Segmentation Gate thresholds.
3. **Respect consent and location privacy.** Check contributor permissions and license metadata before any publication. Verify access boundaries rather than assuming database policy files were deployed.
4. **Segment and review.** Produce boundaries, QA flags, and a versioned run log. Keep human review and model outputs distinct.

The older Drive documents describe multiple storage and upload choices. Verify what a specific snapshot implements before documenting it as the deployed architecture. Keep separate-repo artifacts linked instead of duplicating the ZIP.
