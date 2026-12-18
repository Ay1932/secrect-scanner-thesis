# Secret Scanning Thesis — Project Code

Companion codebase for *Detecting Leaked Secrets in Public Code Repositories:
A Comparative Study of Pattern-Based and LLM-Assisted Scanning*. Implements
and evaluates three detectors side by side: a regex+entropy baseline, an
LLM-augmented version of that baseline, and the established tools
Gitleaks/TruffleHog — against the same repository sample, per the proposal's
Section 5 methodology.

All four detectors (baseline, LLM-augmented, Gitleaks, TruffleHog) have now
been run for real against the included seed corpus, with results committed
under `results/`. The real-world GitHub sample is downloaded (44 repos); the
per-repo detector batch and the two-pass manual annotation it requires are
in progress — see "What's tested vs. what isn't" below.

## Layout

```
scanner/
  patterns.py        regex definitions for known secret formats
  baseline.py         Phase 2: regex + Shannon-entropy detector
  llm_classifier.py    Phase 3: LLM contextual re-classification layer
tools/
  run_baselines.py     wraps Gitleaks/TruffleHog, normalizes their output
data/
  seed_corpus/          hand-built repos with known ground truth (labels.json)
  fetch_repos.py         GitHub API stratified sampling + snapshot download
eval/
  metrics.py            precision/recall/F1 + McNemar's test
  verify_hits.py         interactive tool for labeling real-world hits
results/                 output lands here (gitignored except .gitkeep)
config.py                 all tunables in one place
.env.example              copy to .env and fill in secrets
run_realworld_batch.ps1    batch-runs all four detectors across every repo
                           in data/repos/ (see Phase 4 below)
```

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in GITHUB_TOKEN / ANTHROPIC_API_KEY as needed
```

For the local LLM backend (recommended primary — see the proposal's
Resources section for why): install [Ollama](https://ollama.com), then
`ollama pull qwen3:8b`. For the hosted backend, set `LLM_BACKEND=hosted` and
`ANTHROPIC_API_KEY` in `.env`.

For the tool-comparison baseline: install
[Gitleaks](https://github.com/gitleaks/gitleaks#installing) and
[TruffleHog](https://github.com/trufflesecurity/trufflehog#installation)
and confirm both are on `PATH` (`gitleaks version`, `trufflehog --version`).

## Walkthrough (mirrors the proposal's phase plan)

**Phase 2 — baseline scanner.** Try it against the included seed corpus
first, since that's what validates your setup end to end:

```bash
python -m scanner.baseline data/seed_corpus --out results/baseline_hits_seed.json
python -m eval.metrics \
  --ground-truth data/seed_corpus/labels.json \
  --detector baseline=results/baseline_hits_seed.json \
  --out results/metrics_summary.json
```

On the seed corpus as shipped, this scores **precision 0.818 / recall
0.818 / F1 0.818** (9 TP, 2 FP, 2 FN, 7 TN) — and that's deliberate, not a
bug. The 2 false positives are the two test-fixture API keys in
`tests/test_auth.py`: real-looking credentials that are actually inert
test values, which is *exactly* the class of error the LLM layer in Phase
3 exists to fix. The 2 false negatives are seeded edge cases the current
regex set can't catch by design — a 10-character short-lived token
(`config.py` line 27, below the entropy fallback's minimum length) and a
credential embedded in a connection URL rather than a `key=value`
assignment (`repo_beta/.env.production` line 11). Both are flagged inline
in the seed files and in `labels.json`, and both map directly to RQ3 in
the proposal ("what categories of secrets remain hardest to detect").
Tune `ENTROPY_THRESHOLD` and extend `scanner/patterns.py` against this
corpus before moving to real repositories.

**Phase 3 — LLM classification layer.**

```bash
python -m scanner.llm_classifier results/baseline_hits_seed.json \
  --repo-root data/seed_corpus \
  --out results/classified_seed.json

python -m eval.metrics \
  --ground-truth data/seed_corpus/labels.json \
  --detector baseline=results/baseline_hits_seed.json \
  --detector llm=results/classified_seed.json \
  --out results/metrics_summary.json
```

This has been run for real against the seed corpus (local Ollama, `qwen3:8b`,
zero-shot, temperature 0). It correctly reclassifies both `test_auth.py`
false positives as `test_fixture`, pushing precision from 0.818 to 1.000 —
but it also misclassifies one genuine Stripe key as a placeholder,
introducing a new false negative and pulling recall down from 0.818 to
0.727 (net F1: 0.818 → 0.842). See `results/RESULTS.md` and the thesis's
Table 5.1b for the full breakdown. (A simulated "ideal" classifier — one
that always reclassifies correctly — was used earlier in development purely
to validate the evaluation harness's category-aware filtering logic; that
simulated run is not a result.)

**Phase 4 — real-world sample + tool comparison.**

```bash
# 1. Sample and download real public repos (needs GITHUB_TOKEN in .env)
python -m data.fetch_repos --count 50 --languages python,javascript --out data/repos
```

This has been run for real (44 repos, Python + JavaScript, manifest at
`data/repos/manifest.json`). Two real bugs surfaced and were fixed — see
`results/RESULTS.md`'s real-world-sample revision-update section: a
`TypeError` from `tarfile.extractall`'s `filter` kwarg not existing on
Python versions older than 3.12 (or a security-patched 3.8.17+/3.9.17+/
3.10.12+/3.11.4+), and an unhandled `requests` connection timeout against
`codeload.github.com` that crashed the whole batch instead of skipping one
repo. `--count 3` first is still the right move to confirm your
`GITHUB_TOKEN` and setup before a full run.

Then, for every downloaded repo, run baseline, the LLM classifier, Gitleaks,
and TruffleHog, and manually verify + compare. Use the included
`run_realworld_batch.ps1` rather than looping the individual commands by
hand — besides saving the typing, it avoids a real gotcha:
`tools.run_baselines --tool both` **ignores `--out` and always overwrites
the same `results/gitleaks_hits.json` / `results/trufflehog_hits.json`**, so
a naive loop using `--tool both` would clobber every repo's results but the
last one. The batch script instead calls Gitleaks and TruffleHog as two
separate single-tool invocations, each with its own `--out`:

```powershell
.\run_realworld_batch.ps1 -Limit 3   # sanity-check first
.\run_realworld_batch.ps1            # then the full sample
```

It writes `results/realworld/{baseline,llm,gitleaks,trufflehog}_<repo_id>.json`
per repo (`<repo_id>` = `org__repo`) and a `results/realworld/batch_log.txt`
summary, and skips whatever a repo has already finished, so it's safe to
re-run after an interruption.

Manual verification and the final comparison still happen per repo (or
pooled across several):

```bash
python -m eval.verify_hits results/realworld/baseline_<repo_id>.json \
  --repo-root data/repos/<repo_id> \
  --labels-out data/real_world_labels_pass1.json \
  --sample 30
# ... second independent pass, then eval.agreement, then eval.metrics --
# see NEXT_STEPS.md for the full walkthrough with a real repo example.
```

One thing worth knowing before labeling at scale: real repos surface a
category of false positive the hand-built seed corpus doesn't — lockfile
and build-artifact hashes (`poetry.lock`, `package-lock.json`, etc.) that
the entropy heuristic flags as high-entropy candidates but that are public,
non-sensitive content hashes, not credentials. Those belong in
`non_secret_high_entropy`, not `real_secret` — see `eval/verify_hits.py`'s
category descriptions before a labeling session if it's been a while.

## What's tested vs. what isn't

Run for real against the seed corpus, with committed results and numbers
quoted in the thesis (`results/RESULTS.md` has the full detail): the
baseline scanner (18 candidate hits, all checked by hand against
`labels.json`), the LLM classifier (local Ollama, `qwen3:8b`), and both
Gitleaks (v8) and TruffleHog (v3.99.7) via `tools/run_baselines.py`. The
evaluation harness (precision/recall/F1, Wilson confidence intervals, and
both the chi-square and exact McNemar's test) has been validated against
all four detectors together, including the zero-discordant-pairs edge case
that surfaced and was fixed while running Gitleaks/TruffleHog for the first
time (see `results/RESULTS.md`'s revision-update section for both real bugs
found and fixed during this run — a tool-output path-normalization bug and
a stale-key-name crash in `eval/metrics.py`).

Also run for real now: `data/fetch_repos.py` against the real GitHub API —
44 repos downloaded (`data/repos/manifest.json`), surfacing and fixing two
more real bugs (see `results/RESULTS.md`). The per-repo detector batch
(`run_realworld_batch.ps1`) is in progress against that sample.

Not yet complete: the two-pass manual-verification workflow
(`eval/verify_hits.py`'s `--seed` argument plus `eval/agreement.py`) and the
final real-world `eval.metrics` comparison. Both are built and unit-tested;
what's missing is finishing the manual labeling itself.

## Ethics note

Per the proposal's Section 9, `data/fetch_repos.py` only reads public
repository content via the GitHub API within its rate limits, and nothing
in this repo attempts to validate or use a discovered credential against a
live service. If Phase 4 turns up a real, apparently-live secret in a real
repository, do not commit it anywhere (including `results/` or git
history) — record only the redacted form already produced by
`redact()` in `scanner/baseline.py` / `tools/run_baselines.py`, and follow
the responsible-disclosure note in the proposal before doing anything
else with it.
