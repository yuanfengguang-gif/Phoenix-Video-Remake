# Provider routing

## Default order

1. MiniMax H3 prompt-only or official API.
2. MiniMax H3 local ComfyUI when compatible hardware and all required weights are verified.
3. Seedance 2.5 after explicit provider-switch approval.
4. Seedance 2.0 after explicit provider-switch approval.

Never downgrade or switch silently after a model rejects a prompt.

## MiniMax H3

Use H3 when native audio-video generation, multimodal references, first/last-frame control, or H3 profiles are central. Route prompt construction through the matching installed H3 specialist.

Local execution requires a reachable ComfyUI service, compatible workflow, sufficient GPU/RAM, all exact checkpoint files, FFmpeg, and a successful low-cost smoke test. Merely finding workflow templates is not readiness evidence.

Cloud execution requires an official MiniMax API key and currently available H3 endpoint. Resolve the live API schema and price immediately before submission. Keep the H3 prompt/profile stages even when replacing the local ComfyUI executor with a cloud executor.

## Seedance 2.5

Use as the preferred fallback for long single generations, large multimodal reference packs, reference-led editing, or timestamp-specific changes. Resolve current availability through the official Volcengine Ark/BytePlus endpoint. Apply `arkcli-gen` only when its CLI and credentials are configured; follow its resource-resolution and supported-parameter checks before generation.

## Seedance 2.0

Use for shorter prompt-led work or when the user already has a functioning Seedance 2.0 endpoint. Apply the installed Seedance prompt skill for prompt construction. A consumer-platform login or credit balance is not interchangeable with an Ark API credential.

## Failure handling

- Preserve the original task ID and provider response.
- Do not resubmit automatically.
- Diagnose prompt, reference, policy, quota, endpoint, or runtime failure separately.
- Any retry, extra take, changed duration, upgraded resolution, or different provider requires a new execution approval.
