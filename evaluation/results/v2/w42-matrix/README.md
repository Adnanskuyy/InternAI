# W4.2 Ablation Matrix — Arabic Normalization × Dense Model

Runs: 2026-09-07 · Corpus: v3 (quran 6,236 + bukhari 7,277 + kitab 890 = 14,403 points) · Eval: 41 questions (Q01–Q41; ar=10, en=7, id=21, kitab subset Q26–Q35)

| # | Collection | Build flags | Eval flags |
|---|---|---|---|
| 1 | `islamic-sources-w42-base-e5-noff` | `--dense-model e5-base` | `--norm-ar off --dense-model e5-base` |
| 2 | `islamic-sources-w42-base-e5-nlight` | `--normalize-ar --dense-model e5-base` | `--norm-ar light --dense-model e5-base` |
| 3 | `islamic-sources-w42-bge-noff` | `--dense-model bge-m3` | `--norm-ar off --dense-model bge-m3` |
| 4 | `islamic-sources-w42-bge-nlight` | `--normalize-ar --dense-model bge-m3` | `--norm-ar light --dense-model bge-m3` |

Each collection is evaluated with 4 flag sets (Week-4 standard, comparable to w4/w5 CSVs):
`--mode dense`, `--mode dense+sparse`, `--mode sparse`, and `--mode dense --ar-translate en`.

16 runs total → 16 CSV triplets / 48 CSVs (`{date}-w42-{slug}-{summary,per-question,exact-ref}.csv`).
`console.log` holds the captured stdout of every eval run. Reproduction runner: `docs/superpowers/plans/tasks/w42-matrix.ps1`.

bge-m3 builds require `HF_HUB_OFFLINE=1` (SentenceTransformer hub quirk) and `--batch-size 8` (6 GB GPU VRAM limit).
