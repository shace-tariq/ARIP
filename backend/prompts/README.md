# Prompt assets (§26)

Prompts are **version-controlled assets**, not inline strings. The Prompt
Registry loads them at boot and serves them by `(key, version)`.

## Layout

```
prompts/
  <key>/
    v1.yaml
    v2.yaml
```

One directory per prompt `key` (e.g. `recruiter_report`, `gap_analysis`,
`interview_questions`, `resume_optimization`, `copilot_answer`). Each
version file carries the template plus metadata (input variables, expected
output schema, model hints, changelog).

## Status

M0 defines the convention and directory. Concrete prompt assets are added
in M5 when the generative features land. Every generated report records the
exact `prompt_version` used, for reproducibility and A/B evaluation (§27).
