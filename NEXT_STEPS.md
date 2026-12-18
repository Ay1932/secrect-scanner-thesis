# Next steps: real-world sample + manual verification

Gitleaks/TruffleHog vs. the seed corpus is done — Table 5.1c, Table 5.3,
Section 5.6, Chapter 6, and Chapter 7 are all updated with those numbers.
The real-world GitHub sample is downloaded (44 repos, `data/repos/manifest.json`).
What's left is running all four detectors against it and doing the two-pass
manual annotation. These need to run on your own machine (my cloud sandbox
has no network access to GitHub) — paste the output back here and I'll
interpret it and fold it into the thesis, same as before.

Run everything from the project root (`secret-scanner-thesis/`), with your
venv activated.

## 1. Run all four detectors against every downloaded repo

Don't run the individual commands by hand per repo — with 44 repos that's
tedious and easy to mistype (the `<org>__<repo>` in earlier examples is a
placeholder meant to be replaced with a real folder name, not typed
literally). Also, a real gotcha worth knowing about: `tools.run_baselines
--tool both` **ignores `--out` and always overwrites the same
`results/gitleaks_hits.json` / `results/trufflehog_hits.json`** — fine for
one repo, but it would silently clobber every previous repo's results in a
loop.

Use the attached `run_realworld_batch.ps1` instead — save it in the project
root. It calls gitleaks and trufflehog separately (one `--tool` each, with
an explicit `--out` each time) so every repo gets its own file, skips
whatever a repo has already finished (safe to re-run after an
interruption), and logs a one-line summary per repo:

```powershell
.\run_realworld_batch.ps1 -Limit 3   # sanity-check on the first 3 repos
.\run_realworld_batch.ps1            # then the full 44
```

Output lands in `results\realworld\` as `baseline_<repo_id>.json`,
`llm_<repo_id>.json`, `gitleaks_<repo_id>.json`, `trufflehog_<repo_id>.json`
per repo (`<repo_id>` is `org__repo`, matching the `data\repos\` folder
names), with progress in `results\realworld\batch_log.txt`. The LLM step
through local Ollama is the slow part — expect this to take a while for 44
repos; that's normal, just let it run.

If you'd rather test the individual commands on one repo first, here's a
real example using one of the downloaded repos:
```powershell
python -m scanner.baseline data/repos/fluentpython__example-code-2e --out results/realworld/baseline_fluentpython__example-code-2e.json
python -m scanner.llm_classifier results/realworld/baseline_fluentpython__example-code-2e.json --repo-root data/repos/fluentpython__example-code-2e --out results/realworld/llm_fluentpython__example-code-2e.json
python -m tools.run_baselines data/repos/fluentpython__example-code-2e --tool gitleaks --out results/realworld/gitleaks_fluentpython__example-code-2e.json
python -m tools.run_baselines data/repos/fluentpython__example-code-2e --tool trufflehog --out results/realworld/trufflehog_fluentpython__example-code-2e.json
```

## 2. Manual verification + inter-annotator agreement

Pick ONE repo's baseline hits file to manually verify (or pool hits across
several — your call; the example below uses `fluentpython__example-code-2e`
from step 1). Run the labeling tool **twice**, same `--sample` size both
times (the `--seed` defaults to 42 so both passes automatically cover the
identical items):

```powershell
python -m eval.verify_hits results/realworld/baseline_fluentpython__example-code-2e.json `
  --repo-root data/repos/fluentpython__example-code-2e `
  --labels-out data/real_world_labels_pass1.json --sample 30
```

Then — **without looking back at pass 1's labels**, ideally after a real
break (a different day is best) — do it again:

```powershell
python -m eval.verify_hits results/realworld/baseline_fluentpython__example-code-2e.json `
  --repo-root data/repos/fluentpython__example-code-2e `
  --labels-out data/real_world_labels_pass2.json --sample 30
```

Compare the two passes:
```powershell
python -m eval.agreement data/real_world_labels_pass1.json data/real_world_labels_pass2.json --out results/iaa_summary.json
```

That gives you percent agreement + Cohen's kappa, which belongs in the
thesis's methodology section as your inter-annotator agreement figure.

For the actual ground truth to score detectors against, use whichever pass
you trust more (or merge them, resolving disagreements by hand) as
`data/real_world_labels.json`, then:

```powershell
python -m eval.metrics --ground-truth data/real_world_labels.json `
  --detector baseline=results/realworld/baseline_fluentpython__example-code-2e.json `
  --detector llm=results/realworld/llm_fluentpython__example-code-2e.json `
  --detector gitleaks=results/realworld/gitleaks_fluentpython__example-code-2e.json `
  --detector trufflehog=results/realworld/trufflehog_fluentpython__example-code-2e.json `
  --out results/metrics_summary_realworld.json
```

(If you pooled hits across multiple repos for manual verification, point
these `--detector` flags at however you combined those repos' JSON files
instead of a single repo's.)

## What to send back

Whenever you've run a step, send me the output and/or the resulting
`results/realworld/*.json`, `results/realworld/batch_log.txt`, and
`data/real_world_labels*.json` files (I can read them straight from your
Downloads folder if they're saved there) and I'll interpret the numbers and
update the thesis — same process as the LLM and Gitleaks/TruffleHog runs.
