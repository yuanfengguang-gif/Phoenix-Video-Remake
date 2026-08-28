# Analysis method

## Evidence pass

Inspect the whole source before drafting prompts. Use ffprobe for stream facts, scene detection for candidate cuts, representative frames for visual review, and transcription only when speech affects timing. Preserve tool output as evidence rather than replacing it with prose.

## Shot timeline schema

For every shot, record:

1. Shot ID, source start, source end, and duration.
2. Starting frame: subject position, pose, gaze, foreground/midground/background, and visible motion state.
3. Subject anchors: generic identity, silhouette, hair, wardrobe category, product geometry, props, and continuity locks. Do not retain protected source identity unless authorized.
4. Action trajectory: spatial path, joints involved, interaction/contact, speed curve, pauses, and causal order.
5. Expression trajectory: onset, peak, release, gaze, blink, mouth state, and synchronization points.
6. Space: location type, layout, depth layers, entrances/exits, screen direction, and occlusion.
7. Cinematography: shot size, height, angle, camera side, inferred focal range, composition, depth of field, focus behavior, camera motion, stabilization, and motion speed.
8. Light/look: key direction, fill, backlight, practicals, contrast, color temperature relationship, palette, exposure, texture, atmosphere, and material response.
9. Edit/effects: transition, match relationship, speed effect, compositing, particles, typography, or simulated lens artifact.
10. Sound: dialogue function, ambience, Foley, impact, music function, silence, and bridges across cuts.
11. Ending frame: pose, composition, camera state, motion vector, and audio state.
12. Handoff: exact continuity relationship to the next shot.
13. Confidence and evidence pointers.

## Confidence

- High: visible in multiple frames or directly measured.
- Medium: visually plausible and supported by motion or perspective evidence.
- Low: stylistic or technical inference that cannot be verified from the source.

Never report an inferred lens or rig as measured fact. Use ranges when EXIF or production metadata is absent.

## Completeness checks

- Timeline begins at 00:00 and ends at the verified duration.
- No unexplained gaps or overlaps.
- Every cut has frames inspected on both sides.
- Fast inserts, flash frames, graphics, and audio-only transitions are represented.
- Start and end states make the action chain physically continuous.
- Total shot durations reconcile with the source duration within one frame of rounding tolerance.
