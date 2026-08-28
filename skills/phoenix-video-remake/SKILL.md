---
name: phoenix-video-remake
description: Turn local or user-authorized reference videos into evidence-backed, source-neutral shot timelines, reusable production profiles, provider-ready prompts, generated takes, and QC packages. Use for AI video remake, reference-video reverse engineering, shot-logic replication, or recreating pacing, camera, lighting, motion, sound, and editing methods without copying source-specific people, brands, dialogue, music, or plot.
---

# Phoenix Video Remake / 凤凰视频复刻

Build a new video from the production grammar of a reference, not from its protected identity or story. MiniMax H3 is the primary generation family. Seedance 2.5 and Seedance 2.0 are explicit fallbacks; never switch provider silently.

## Route the request

Choose the smallest mode that completes the request:

- **Analyze:** produce evidence, a complete chronological shot timeline, and a neutralized reusable profile. Do not generate video.
- **Prompt:** analyze as needed, then produce an asset ledger and copy-ready prompts. Do not submit a job.
- **Validate:** generate only 2–3 representative shots after the user approves provider, inputs, settings, and estimated cost.
- **Produce:** generate all approved shots, select takes, assemble, and run QC. A request to analyze or write prompts is not authorization to generate.
- **Resume:** read the existing project ledger and continue only the approved incomplete stage. Never silently resubmit an existing task ID.

For detailed shot evidence and labeling, read [references/analysis-method.md](references/analysis-method.md). For provider selection or execution, read [references/provider-routing.md](references/provider-routing.md). For deliverables, read [references/output-contract.md](references/output-contract.md). Before downloading, generating, uploading, or publishing, read [references/safety-and-authority.md](references/safety-and-authority.md).

## Ingest safely

1. Prefer a local MP4/MOV or an uploaded file.
2. For a public URL, first confirm that the user is authorized to use the video. Apply `video-download` to obtain a local file; test metadata before downloading. Do not treat browser playback or webpage screenshots as complete video evidence.
3. Record source provenance, local path, size, SHA-256, duration, frame rate, resolution, audio streams, and analysis-tool versions.
4. Preserve the source file. Write all derived assets under a new versioned project directory.

## Build evidence before interpretation

Apply `video-understand` for deterministic frame extraction and optional local transcription. Apply `minimax-h3-profile-distiller` when installed to produce scene evidence and a reusable H3 production profile. If the tools disagree, preserve both results and flag the discrepancy.

On Windows, force Python and JSON subprocesses to UTF-8 so Chinese paths and transcripts are not decoded through the legacy console code page.

Separate every conclusion into:

- **Measured:** container metadata, timestamps, frame count, scene score, audio levels, file hashes.
- **Observed:** visible framing, action, expression, camera behavior, lighting, material, transition, or spatial relationship.
- **Inferred:** likely focal length, camera rig, lighting intent, narrative function, or off-screen sound source.
- **Requested:** user preferences and overrides.

Automatic scene boundaries are candidates. Visually inspect both sides of every candidate cut and add missed cuts caused by motion, flash, occlusion, or low contrast.

## Neutralize the source

Unless the user owns and explicitly asks to retain them, exclude source-specific:

- real or fictional identities and likeness anchors;
- logos, trademarks, packaging copy, watermarks, and distinctive product dress;
- dialogue, captions, slogans, plot events, jokes, and calls to action;
- music melody, lyrics, voice identity, and signature sound recordings;
- distinctive locations or props that would reproduce the same story.

Retain only transferable production grammar: shot order, duration pattern, spatial blocking, action cadence, camera logic, lighting logic, color relationships, material behavior, edit rhythm, caption behavior, sound-design function, and QC rules.

## Create the remake package

1. Write a complete chronological timeline using the schema in `analysis-method.md`.
2. Distill the strongest reusable rules, variants, weak-confidence claims, and failure risks.
3. Convert the user's new brief into new subjects, environment, product, actions, and story beats.
4. Create an asset ledger. Give every image, video, and audio reference one positive job, preservation details, and excluded influence.
5. Write each shot separately with: starting frame, subject/action trajectory, expression change, camera movement, ending frame, transition, audio, and negative constraints.
6. Add global locks for identity, wardrobe, product geometry, screen direction, location layout, lighting continuity, and audio continuity.
7. Validate prompt duration arithmetic and reference numbering before offering generation.

## Select a provider

Use MiniMax H3 by default:

- `minimax-h3-frame-to-video` for exact first or first/last frames.
- `minimax-h3-reference-to-video` for bounded image, video, or audio references.
- `minimax-h3-video-editor` for precise source-video changes.
- `minimax-h3-drama-producer` for an approved multi-shot production.
- `minimax-h3-comfyui` only for an explicitly authorized local execution.

If local H3 is unavailable or the requested capability better matches a fallback, explain the tradeoff and ask before switching:

- Seedance 2.5 for longer multimodal reference generation, timestamp editing, or complex reference packs.
- Seedance 2.0 for shorter prompt-led generation or an already configured compatible endpoint.

Provider availability, model parameters, pricing, and reference limits are mutable. Resolve them from the active official endpoint immediately before a paid submission; do not rely on remembered limits.

## Require an execution gate

Immediately before any generation submission, present and obtain approval for:

- provider and exact model or endpoint;
- prompt version and reference-file hashes;
- duration, aspect ratio, resolution, number of shots, and number of takes;
- estimated charge or credit consumption;
- whether uploads leave the local machine;
- the exact validation scope or full-production scope.

One approval covers only the listed batch. It does not authorize retries, extra takes, duration extension, resolution upgrades, provider changes, or publication.

## Validate and deliver

For generated media, verify the returned file locally before claiming success. Compare production grammar rather than source-specific content similarity. Check identity, wardrobe, anatomy, product geometry, occlusion, contact, reflections, shadows, screen direction, background stability, action continuity, cut points, audio sync, and caption safety.

Return the files required by `output-contract.md`, including unresolved issues and the exact boundary between completed analysis, prompt preparation, generated media, QC, and publication. Never call a prompt package a finished video or a queued task a successful render.
