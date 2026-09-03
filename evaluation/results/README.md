# Evaluation Results

Committed metric artifacts. Every number in the weekly reports traces to files here. Layout:

```
results/
├── v1/           # v1 iteration (2026-08, pre-rebuild)
│   ├── week4/    # hybrid retrieval A/B + e5-base dense baseline
│   ├── week5/    # context/follow-up eval
│   ├── week6/    # reranker eval + hybrid A/B re-run
│   └── week8/    # answer eval (2026-08-21 run) + portfolio-pack re-run (2026-08-22)
└── v2/           # v2 rebuild (2026-09, branch v2-rebuild)
    ├── week3/    # retrieval baseline (dense, routed, §20 pools)
    └── week4/    # query-understanding 7-run A/B + py-googletrans MT caches
```

Notes:

- Folders exist only for milestones with artifacts. v1 week3 produced no committed CSVs
  (the committed-CSV convention started at v1 week4); v1 weeks 1-2 and v2 weeks 1-2 had no
  eval artifacts.
- `v1/week8/2026-08-22-answer-eval-*.csv` is the recruiter-portfolio-pack re-run of the
  week-8 answer eval (the 2026-08-21 pair is the original W8 run).
- Going forward, the eval CLI writes into `v2/weekN/` — each week's work bumps
  `DEFAULT_OUT_DIR` in `scripts/evaluate_retrieval.py` (currently `v2/week4`); `--out-dir`
  overrides it.
- All files UTF-8; date-prefixed names. Historical docs (specs/plans/reports) may cite
  pre-reorganization paths like `evaluation/results/<file>` — those files resolve under
  `v1/` or `v2/` here.
