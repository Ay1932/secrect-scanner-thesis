# Batch-runs baseline + LLM-augmented + Gitleaks + TruffleHog against every
# repo already downloaded by data.fetch_repos (data/repos/manifest.json).
#
# Why this exists: the individual commands in NEXT_STEPS.md use a single
# placeholder <repo> for illustration. Looping them by hand across 40+ repos
# is tedious and error-prone, and `tools.run_baselines --tool both` silently
# ignores --out and always overwrites the same results\gitleaks_hits.json /
# results\trufflehog_hits.json -- fine for one repo, but it would clobber
# every previous repo's results in a loop. This script calls gitleaks and
# trufflehog separately (one --tool each) so every repo gets its own file,
# and skips a repo's already-done steps on re-run so an interrupted batch
# can just be restarted.
#
# Usage (from the project root, venv activated):
#   .\run_realworld_batch.ps1
#   .\run_realworld_batch.ps1 -Limit 5        # just the first 5, to sanity-check
#
# Output lands in results\realworld\ as:
#   baseline_<repo_id>.json, llm_<repo_id>.json,
#   gitleaks_<repo_id>.json, trufflehog_<repo_id>.json
# where <repo_id> is "org__repo" (same scheme as data\repos).
# A summary line is appended to results\realworld\batch_log.txt as each
# repo finishes, so you can see progress / failures without scrolling back.

param(
    [int]$Limit = 0  # 0 = no limit, process every repo in the manifest
)

$ErrorActionPreference = "Stop"
$manifestPath = "data\repos\manifest.json"
$outDir = "results\realworld"
$logPath = Join-Path $outDir "batch_log.txt"

if (-not (Test-Path $manifestPath)) {
    Write-Error "Can't find $manifestPath -- run data.fetch_repos first."
    exit 1
}

New-Item -ItemType Directory -Force -Path $outDir | Out-Null

$manifest = Get-Content $manifestPath -Raw | ConvertFrom-Json
if ($Limit -gt 0) {
    $manifest = $manifest | Select-Object -First $Limit
}

Write-Host "Processing $($manifest.Count) repos. Progress logged to $logPath"
"=== batch run started $(Get-Date -Format o) ===" | Add-Content $logPath

$i = 0
foreach ($repo in $manifest) {
    $i++
    $repoId = $repo.full_name -replace "/", "__"
    $repoDir = $repo.local_path
    $baselineOut = Join-Path $outDir "baseline_$repoId.json"
    $llmOut = Join-Path $outDir "llm_$repoId.json"
    $gitleaksOut = Join-Path $outDir "gitleaks_$repoId.json"
    $trufflehogOut = Join-Path $outDir "trufflehog_$repoId.json"

    Write-Host "[$i/$($manifest.Count)] $($repo.full_name)"

    if (-not (Test-Path $repoDir)) {
        Write-Warning "  skipping -- $repoDir not found on disk"
        "$($repo.full_name): SKIPPED (local path missing)" | Add-Content $logPath
        continue
    }

    $stepFailed = $false

    # --- baseline ---
    if (-not (Test-Path $baselineOut)) {
        python -m scanner.baseline "$repoDir" --out "$baselineOut"
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "  baseline failed"
            "$($repo.full_name): baseline FAILED" | Add-Content $logPath
            $stepFailed = $true
        }
    } else {
        Write-Host "  baseline: already done, skipping"
    }

    # --- LLM classifier (only if baseline produced candidates, and didn't fail) ---
    if (-not $stepFailed -and -not (Test-Path $llmOut)) {
        $hitCount = 0
        if (Test-Path $baselineOut) {
            try { $hitCount = (Get-Content $baselineOut -Raw | ConvertFrom-Json).Count } catch { $hitCount = 0 }
        }
        if ($hitCount -gt 0) {
            python -m scanner.llm_classifier "$baselineOut" --repo-root "$repoDir" --out "$llmOut"
            if ($LASTEXITCODE -ne 0) {
                Write-Warning "  llm_classifier failed"
                "$($repo.full_name): llm_classifier FAILED" | Add-Content $logPath
                $stepFailed = $true
            }
        } else {
            Write-Host "  llm_classifier: 0 baseline candidates, nothing to classify"
            "[]" | Set-Content $llmOut
        }
    } elseif (Test-Path $llmOut) {
        Write-Host "  llm_classifier: already done, skipping"
    }

    # --- Gitleaks (run separately from TruffleHog so --out isn't ignored) ---
    if (-not (Test-Path $gitleaksOut)) {
        python -m tools.run_baselines "$repoDir" --tool gitleaks --out "$gitleaksOut"
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "  gitleaks failed"
            "$($repo.full_name): gitleaks FAILED" | Add-Content $logPath
            $stepFailed = $true
        }
    } else {
        Write-Host "  gitleaks: already done, skipping"
    }

    # --- TruffleHog ---
    if (-not (Test-Path $trufflehogOut)) {
        python -m tools.run_baselines "$repoDir" --tool trufflehog --out "$trufflehogOut"
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "  trufflehog failed"
            "$($repo.full_name): trufflehog FAILED" | Add-Content $logPath
            $stepFailed = $true
        }
    } else {
        Write-Host "  trufflehog: already done, skipping"
    }

    if (-not $stepFailed) {
        "$($repo.full_name): OK" | Add-Content $logPath
    }
}

Write-Host "`nDone. See $logPath for a per-repo summary; any FAILED lines are worth re-running individually."
