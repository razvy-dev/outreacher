# Razvan's implementation plan: shared contracts for a dubbed-video prototype

**Owner:** Razvan  
**Task:** T01 — Contracts and persistence foundation (prototype slice)  
**Goal:** Give Alex a stable, minimal backend contract to turn one user-owned video into a dubbed MP4, and give the UI a stable way to show progress and play/download the result.

## The prototype we are enabling

For the first showable prototype, a user can provide an owned video and a target language, start a dubbing job, see whether it is queued/running/failed/finished, and preview or download the resulting MP4. “Dubbed” means the source speech is replaced or covered by a licensed generic target-language voice track, with timing handled by Alex's media pipeline. This plan covers the shared IDs, records, state, and API shapes that connect upload, job execution, and output. It does not implement speech recognition, translation, text-to-speech, FFmpeg rendering, or the upload UI.

The fast demo path can begin with a known input asset and a manually supplied edit plan. It should still produce a real playable MP4. A storyboard, fake completed status, or metadata-only placeholder does not meet the demo goal.

## Ownership boundaries

| Person | Owns | Handoff to/from this task |
|---|---|---|
| Sebi | Account/organization onboarding and the account forms (T06/T07). | His work supplies an authenticated organization context. He should not need to own job execution or renderer records. |
| Alex | Video analysis and media pipeline (T12/T31/T32/T35), including dubbing/render execution. | Alex consumes the asset/run/plan contracts below and writes render outputs through the agreed artifact interface. |
| Alex, per Razvan's stated team split | Bucket and file upload/storage jobs. | The task file still lists shared private asset infrastructure as T04 with Sebi accountable and Alex contributing media constraints. Confirm the ownership change with them and update the task allocation before implementation. This plan assumes Alex owns bucket operations, while Razvan owns cross-feature record/ownership contracts. |
| Razvan | T01 shared contracts, persistence and ownership constraints; later T03 durable workflow and T48 integration. | Provide the minimal records and transitions that let Alex's media job and Sebi's UI refer to the same run and output safely. |

## The exact first slice to implement

Keep the first slice small enough to get Alex rendering against it immediately. Prefer existing project conventions and module boundaries; do not create a second job framework or a new storage system.

### 1. Agree the shared identifiers and ownership chain

Use UUID IDs and UTC timestamps, following the technical spec. The prototype needs these links:

```text
authenticated user
  └── organization
       └── source asset (opaque asset ID; blob lives in Alex's private bucket)
            └── dubbing run
                 ├── input/plan artifact versions
                 ├── render stage/job
                 └── output video artifact → output asset ID
```

Every organization-owned row must carry `org_id`. Whenever a row references another organization-owned row (for example a run references a source asset), verify both belong to the authenticated organization. Do not expose bucket names, object keys, or public URLs in API responses. The opaque asset ID is the application reference; storage resolution stays behind Alex's storage adapter.

**Example:** if organization A submits its asset UUID while authenticated as organization B, reject the request before queueing work. Do not let the worker discover this only after opening the bucket object.

### 2. Define the minimum typed records

Reuse existing shared models if the repository already has equivalents. For the prototype slice, agree and persist only the information needed to queue, execute, and retrieve one render:

- **Asset reference:** `id`, `org_id`, `mime_type`, `size_bytes`, optional probed `duration_ms`, processing status, and rights-attestation status. The actual blob key is private to the storage adapter.
- **Run:** `id`, `org_id`, source asset ID, target language tag, state, creation/update timestamps, and a stable idempotency/input hash. Store enough configuration/version info to identify what was rendered.
- **Stage/job:** run ID, stage name, status, attempt, timestamps, actionable error code/message, and produced artifact IDs. Initially the media stage can be the only stage, but model it so the larger run lifecycle can add stages without replacing the API.
- **Artifact version:** `id`, `org_id`, `run_id`, kind, schema version, typed JSON payload, parent artifact IDs, creation timestamp, and content hash. Never overwrite a prior artifact version in place.
- **Output video reference:** an artifact or asset record identifying the rendered MP4, MIME type, size, duration, and optional checksum. The bytes are served using an authenticated endpoint or short-lived authorized mechanism, not a public bucket URL.

Do not implement the full set of research, strategy, approval, export, and deletion tables merely to get this video slice running. T01 eventually supports them, but the prototype's immediate records are the minimum above, shaped so later tasks can extend them.

### 3. Agree the smallest render input and output schemas with Alex

Alex owns the actual edit plan and renderer. Razvan's job is to make the persisted boundary explicit and versioned, not to dictate model prompts or FFmpeg internals.

An initial plan payload can be as small as:

```json
{
  "schema_version": "1",
  "source_asset_id": "<source-asset-uuid>",
  "target_language": "ro",
  "audio_action": "replace_voiceover",
  "voiceover_asset_id": "<licensed-voiceover-asset-uuid>",
  "caption_language": "ro",
  "approved_by_user": true
}
```

This is an example of a shared handoff shape, not a mandate that Alex use these exact internal fields. The production plan may need per-scene timing, captions, text overlays, edits, voice rights, or a more precise approval record. Any plan must reference owned assets by IDs, have a schema version, and be validated before the worker executes it. Never store or execute model-generated shell command strings.

Example success result:

```json
{
  "schema_version": "1",
  "output_asset_id": "<rendered-mp4-uuid>",
  "mime_type": "video/mp4",
  "duration_ms": 18400,
  "checksum": "<sha256>",
  "warnings": []
}
```

Example unsupported-audio failure:

```json
{
  "code": "SOURCE_AUDIO_NOT_SEPARABLE",
  "message": "Speech cannot be separated from the music track for this prototype.",
  "retryable": false,
  "details": {"run_id": "<run-uuid>", "stage": "render"}
}
```

Errors should use the existing shared `AppError`/`ErrorResponse` conventions. Keep detailed provider or filesystem internals out of client-visible messages and logs.

### 4. Specify run state for the thin media path

Align to the technical spec's run states. The smallest useful demo progression is:

```text
queued → analyzing (if Alex needs extraction) → rendering → validating → awaiting_final_review → ready
                                                            ↘ failed
Any active state → cancelled (when cancellation is implemented)
```

If the prototype temporarily skips analysis, record that stage as `skipped` and go from `queued` to `rendering`; do not invent a separate state vocabulary such as `done_ok` or report `ready` before the output has passed basic validation. Each stage record needs a status, attempt number, input hash, timestamps, output IDs, and actionable error. The initial prototype can expose `queued`, `running`/stage, `failed`, and `ready` in the UI while retaining the canonical backend state.

`ready` means the output MP4 exists, belongs to the same organization, is playable/decodable according to Alex's initial validation, and has no unresolved critical issue. A generated subtitle or storyboard without MP4 bytes must never count as ready.

### 5. Persist before enqueueing and make duplicate delivery safe

The video worker is asynchronous. Create the run/stage and an outbox event in one database transaction; dispatch the event only after commit. The worker must be safe if the queue delivers the same event twice.

For the prototype, define an idempotency key from organization, operation, input hash, and implementation version. A retry of the same request should return or resume the same run rather than create a second output. If the same key is reused with materially different inputs, reject it. A worker must compare the run/stage revision and current state before publishing an output so a cancelled or superseded run cannot unexpectedly become ready.

This persistence/outbox behavior is T03 territory in the contributor table. For this plan, implement the minimum needed to support the first media execution, and explicitly coordinate with Alex because he is setting up file jobs. If the proper T03 pieces cannot fit in the prototype spike, keep the direct enqueue path clearly temporary and do not claim durable/retry-safe execution.

### 6. Expose a minimal contract to the UI and renderer

The UI needs a stable way to create a run, poll it, and obtain an authorized preview/download. Prefer the route conventions in the technical spec and follow current module patterns:

- `POST /runs` or the agreed campaign-run route: source asset ID, target language, and approved minimum inputs → run ID/state.
- `GET /runs/{run_id}`: canonical state, current stage, warnings, and safe progress information. Do not fabricate a percentage or ETA.
- `GET /runs/{run_id}/artifacts`: typed artifact references and metadata, not media bytes embedded in JSON.
- `GET /assets/{asset_id}/content` (or agreed route): authenticate and check organization ownership before streaming the MP4.
- A cancellation route can wait until the worker supports cancellation; do not expose a fake cancel button.

The renderer should receive asset IDs and a validated plan/artifact ID. It should not have to query arbitrary tables or know UI-specific fields. Agree exact request and response schemas with Alex before writing either side.

### 7. Make one explicit rights and limitation decision

For a demo, use a video the team owns or has permission to process and a licensed generic voice. Persist a rights-attestation/status reference before processing. Do not enable voice cloning. If the source speech cannot be separated from music or there is no lawful/approved voice track, fail with a visible blocker or ask for an approved mute/replace plan; never silently lay translated speech over intelligible source speech.

Do not silently treat proposed limits in the technical spec (60 seconds / 100 MB) as approved product rules. Alex can run a feasibility spike with a specific owned sample; then record the measured prototype limit in config and surface it as a product assumption.

## Suggested implementation order

1. **30-minute contract sync:** Alex, Sebi and Razvan confirm who owns T04, the first owned video fixture, output endpoint, target language, and whether voiceover audio is already available or needs TTS. Capture field names and state transitions in a short interface note.
2. **Inspect current code:** locate existing domain model, API error, auth/org context, Taskiq outbox/job and asset abstractions. Reuse the current architecture and identify what T01/T03 already has in practice.
3. **Write schemas first:** define the shared asset reference, run/stage response, versioned render-plan artifact and render-result artifact. Generate or inspect OpenAPI so Alex and the UI can consume stable contracts.
4. **Add minimum persistence:** add the required SQLModel tables/columns and Alembic migration only after checking for existing equivalent models. Enforce organization ownership on references.
5. **Add create/get/read paths:** let an authorized user create a run from an owned source asset, poll state, list artifacts, and stream/download an owned rendered asset.
6. **Connect the worker boundary:** persist before enqueue; hand Alex a run/stage/plan ID and resolve input/output through the shared asset abstraction. Make duplicate delivery a no-op/resume for the same idempotency key.
7. **Integrate on one sample:** Alex runs the media path; Sebi can render a simple progress/result view from the API contract. Fix contract mismatches before broadening inputs.

## Done means this thin contract works end to end

- An authenticated user in organization A can start a dubbing run using an asset in A.
- A user in organization B cannot use A's asset or read A's run/output, including through worker and download paths.
- The run is durably represented with canonical state and a stage record before work is queued.
- Alex can consume the source asset and approved/versioned render-plan ID without exposing bucket details.
- A duplicate job delivery does not create multiple output assets or artifact versions for one idempotency key.
- A failed media operation reports a safe, actionable error and can be retried only when classified retryable.
- A completed run exposes an authenticated, playable MP4 and its metadata; a storyboard-only result cannot become ready.
- The output, plan, and source references retain organization ownership and lineage.

## Keep out of this first implementation

- The bucket/provider implementation, multipart upload UI, FFmpeg commands, transcription/translation/TTS logic, subtitles/overlay design, model prompts, market research, full campaign onboarding, and complete export package. These have named owners elsewhere.
- The full durable workflow, sophisticated cancellation, multi-stage recovery, complete deletion lifecycle, and final product acceptance suite unless the prototype slice reveals they are required. These remain T03/T10/T48 and should be coordinated with their owners.
- New infrastructure or architecture that changes storage, job, or artifact contracts without agreement from Alex and Sebi.

## Decisions and open points to resolve before coding

1. **T04 ownership:** the spec currently assigns T04 to Sebi with Alex contributing media constraints; Razvan's current team understanding is that Alex is setting up bucket and file jobs. Update the ownership record with the team before implementation.
2. **Audio input for the first demo:** pre-generated licensed voiceover fixture (fastest) or live TTS integration. Alex owns provider feasibility; the contract can support either as an audio asset reference.
3. **What “dubbed only” shows:** translated audio only, or translated audio plus captions. The underlying render result supports either; decide with Alex before making captions required.
4. **Rights record shape:** agree what attestation is available in the prototype and who records it in the UI. Do not infer consent from upload.
5. **Temporary durable-job boundary:** decide whether T03's outbox/idempotency minimum is included immediately or Alex's queue setup is explicitly a temporary demo path.
