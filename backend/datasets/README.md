# Benchmark & evaluation datasets (§27)

Versioned fixtures used by the Evaluation Framework so results are
comparable over time.

## Planned layout

```
datasets/
  ranking/golden_labels.jsonl   # query -> relevant candidate labels (MRR/NDCG/P@K/R@K)
  prompts/eval_cases.jsonl      # prompt evaluation cases + rubrics
  prompts/hallucination.jsonl   # grounding / hallucination probes
```

## Status

M0 defines the location and convention. Datasets are populated as the
ranking (M4) and generative (M5) features come online. Keep large binary
fixtures out of git (see root `.gitignore`).
