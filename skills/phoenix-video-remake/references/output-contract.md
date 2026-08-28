# Output contract

Use a versioned project directory:

```text
outputs/<project>/<run-id>/
├── source/
│   ├── provenance.json
│   └── media-info.json
├── analysis/
│   ├── deterministic-evidence.json
│   ├── transcript.json
│   ├── frames/
│   ├── contact-sheet.jpg
│   └── shot-timeline.md
├── profile/
│   ├── profile.yaml
│   ├── storytelling.md
│   ├── shot-patterns.md
│   ├── audio-and-captions.md
│   ├── qc-rules.md
│   └── evidence.json
├── creative/
│   ├── neutralization-map.md
│   ├── new-brief.md
│   └── asset-ledger.md
├── prompts/
│   ├── master-prompt.md
│   ├── shot-prompts.md
│   └── negative-constraints.md
├── generation/
│   ├── approval.json
│   ├── jobs.json
│   └── clips/
├── qc/
│   ├── technical-qc.json
│   └── visual-qc.md
├── final/
└── project.yaml
```

Create only files warranted by the selected mode. Analyze mode stops before `generation/`. Prompt mode may create an empty-free prompt package but must not imply submitted jobs.

## Required user-facing summary

Report:

- verified source identity and duration;
- shot count and timeline completeness;
- strongest reusable rules and low-confidence areas;
- excluded source-specific elements;
- provider route and whether it is only proposed, configured, submitted, or completed;
- generated files and QC result;
- unresolved decisions, costs, rights, or publication gates.
