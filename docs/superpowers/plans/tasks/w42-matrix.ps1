# W4.2 ablation matrix runner (PowerShell port of plan Task 7b; no WSL bash on this host)
# Reproduces the 4 builds + 16 eval runs. Run from repo root.
# bge-m3 needs HF_HUB_OFFLINE=1 and --batch-size 8 on this 6 GB GPU.

$ErrorActionPreference = 'Stop'
$OutDir = 'evaluation/results/v2/w42-matrix'
$Batches = 256  # use 8 for bge-m3

$Matrix = @(
    @{ C = 'islamic-sources-w42-base-e5-noff';  BuildNorm = @();                    EvalNorm = 'off';   Model = 'e5-base' },
    @{ C = 'islamic-sources-w42-base-e5-nlight'; BuildNorm = @('--normalize-ar');    EvalNorm = 'light'; Model = 'e5-base' },
    @{ C = 'islamic-sources-w42-bge-noff';     BuildNorm = @();                    EvalNorm = 'off';   Model = 'bge-m3' },
    @{ C = 'islamic-sources-w42-bge-nlight';   BuildNorm = @('--normalize-ar');    EvalNorm = 'light'; Model = 'bge-m3' }
)

foreach ($m in $Matrix) {
    if ($m.Model -eq 'bge-m3') { $env:HF_HUB_OFFLINE = '1'; $batch = 8 } else { $batch = $Batches }
    uv run python scripts/build_index.py --collection $m.C --dense-model $m.Model --batch-size $batch @($m.BuildNorm)
    foreach ($mode in @('dense', 'dense+sparse', 'sparse')) {
        uv run python scripts/evaluate_retrieval.py --collection $m.C --mode $mode --norm-ar $m.EvalNorm --dense-model $m.Model --tag w42 --out-dir $OutDir *>> "$OutDir/console.log"
    }
    uv run python scripts/evaluate_retrieval.py --collection $m.C --mode dense --norm-ar $m.EvalNorm --dense-model $m.Model --tag w42 --out-dir $OutDir --ar-translate en *>> "$OutDir/console.log"
}
