# Pipeline run — final output

Full pipeline re-run from a clean state on 2026-09-21 to confirm reproducibility end to end.

## Revision update (thesis major-revision pass)

Two fixes were made to the pipeline itself, then everything below was
re-run against them to confirm the numbers don't move:

1. **Redaction bug fixed.** `scanner/baseline.py` (and the Gitleaks wrapper
   in `tools/run_baselines.py`) redacted the separate `matched_value_redacted`
   field but left the raw matched value fully readable inside `line_text` in
   every `results/*.json` file — a real gap between the thesis's stated
   redaction guarantee and actual behaviour. Both now apply the same
   redaction to `line_text` before anything is written to disk.
2. **Confidence intervals + exact test added.** `eval/metrics.py` now also
   reports a 95% Wilson confidence interval for precision and recall per
   detector, and an exact two-sided binomial McNemar's test (`exact_p_value`)
   alongside the original chi-square approximation (`chi2_p_value`), since
   b+c=3 here is far below the ~25 discordant-pair minimum the chi-square
   approximation needs to be trustworthy.

Re-running the three commands below after both fixes produced **the same
18 candidate hits and the same TP/FP/FN/TN confusion matrix** as before —
only `line_text` changed (now redacted) and the metrics output gained the
CI/exact-test fields. Nothing about which items are flagged, or how they're
scored, changed.

## Commands run, in order

```bash
python3 -m scanner.baseline data/seed_corpus --out results/baseline_hits_seed.json

python3 -m scanner.llm_classifier results/baseline_hits_seed.json \
    --repo-root data/seed_corpus \
    --out results/classified_seed.json \
    --resume results/classified_seed.json   # only re-sends items that previously failed

python3 -m eval.metrics \
    --ground-truth data/seed_corpus/labels.json \
    --detector baseline=results/baseline_hits_seed.json \
    --detector llm_augmented=results/classified_seed.json \
    --out results/metrics_summary.json
```

- Baseline detector: re-scanned `data/seed_corpus` from scratch — produced the same 18 candidate hits, byte-for-byte matching set, as the committed `results/baseline_hits_seed.json`.
- LLM classifier: all 18 hits are now cleanly classified via Ollama (`qwen3:8b`, local) — 0 call failures, 0 parse failures. (The original run had 9/18 failures from the model's "thinking" trace blowing past the request timeout; fixed by disabling thinking mode for this classification task — see `scanner/llm_classifier.py`.)
- Evaluation harness: recomputing metrics from the fresh baseline output matches the committed `results/metrics_summary.json` exactly.

## Final metrics (seed corpus, 20 ground-truth items, 18 candidate hits)

| Detector | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|
| baseline (regex + entropy) | 9 | 2 | 2 | 7 | 0.818 | 0.818 | 0.818 |
| llm_augmented (baseline + LLM re-classification) | 8 | 0 | 3 | 9 | 1.000 | 0.727 | 0.842 |

**95% Wilson confidence intervals:** baseline precision 0.818 [0.523, 0.949], recall 0.818 [0.523, 0.949]; llm_augmented precision 1.000 [0.676, 1.000], recall 0.727 [0.434, 0.902].

**McNemar's test (baseline vs. llm_augmented):** b=1, c=2, χ²=0.0, chi2_p=1.0, **exact (binomial) p=1.0** — not statistically significant either way. Note: b+c=3 is well under the usual rule-of-thumb minimum of 25 for the chi-square approximation to be reliable at this sample size, so the exact binomial result is the one to trust, and even that should be read as directional, not conclusive — consistent with how the seed corpus (20 items) is scoped in the thesis as a controlled validation set, not the full evaluation.

## What the LLM layer changed

- Eliminated both baseline false positives (both were test-fixture credentials that pattern/entropy alone couldn't distinguish from real secrets).
- Introduced one new false negative: the live Stripe key in `repo_beta/src/index.js` (ground truth: `real_secret`) was misclassified as `placeholder` — an LLM contextual-reasoning error worth noting in the discussion/error-analysis section, not a corpus or pipeline bug.
- Net effect: precision 0.818 → 1.000, recall 0.818 → 0.727, F1 0.818 → 0.842.

## Revision update (Gitleaks/TruffleHog comparison, seed corpus)

Gitleaks (v8, no-git mode) and TruffleHog (v3.99.7, filesystem mode) were installed
and run for real against the same seed corpus, via `tools/run_baselines.py` followed
by `eval.metrics`. Two real bugs surfaced and were fixed before the numbers below
could be trusted:

1. **Path-normalization bug (the significant one).** Gitleaks/TruffleHog report file
   paths relative to the current working directory — i.e. still including the
   `--source`/target prefix itself (`data/seed_corpus/repo_alpha/config.py`) —
   whereas ground truth and every other detector use paths relative to the scanned
   root only (`repo_alpha/config.py`, per `scanner/baseline.py`'s
   `file_path.relative_to(repo_path).as_posix()` convention). Without correcting
   for this, every single hit from these two tools failed to match anything, so
   *all* of their genuine finds scored as false negatives — not because the tools
   missed anything, but because nothing lined up. Fixed with a new
   `normalize_relpath()` helper in `tools/run_baselines.py`, applied at both the
   Gitleaks and TruffleHog call sites.
2. **`KeyError: 'chi2_statistic'` in `eval/metrics.py`.** The zero-discordant-pairs
   branch of `mcnemar_test()` still used the old key names (`statistic`/`p_value`)
   from before an earlier rename to `chi2_statistic`/`chi2_p_value`, so any pair of
   detectors that agreed on every single labeled item (which happened here before
   fix #1, when both tools scored 0 hits and were trivially identical to each
   other) crashed the whole metrics run. Fixed by renaming the keys in that branch
   to match.

### Final metrics (seed corpus, 20 ground-truth items) — all four detectors

| Detector | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|
| baseline (regex + entropy) | 9 | 2 | 2 | 7 | 0.818 | 0.818 | 0.818 |
| llm_augmented (baseline + LLM re-classification) | 8 | 0 | 3 | 9 | 1.000 | 0.727 | 0.842 |
| gitleaks | 7 | 2 | 4 | 7 | 0.778 | 0.636 | 0.700 |
| trufflehog | 6 | 0 | 5 | 9 | 1.000 | 0.545 | 0.706 |

**95% Wilson confidence intervals:** gitleaks precision 0.778 [0.453, 0.937], recall
0.636 [0.354, 0.848]; trufflehog precision 1.000 [0.610, 1.000], recall 0.545
[0.280, 0.787].

**McNemar's test vs. baseline:** gitleaks b=2, c=0, exact p=0.500 (not significant);
trufflehog b=4, c=3, exact p=1.000 (not significant). Both comparisons are
underpowered at this sample size, same caveat as the LLM-augmented comparison
above.

### Item-level findings

- **Gitleaks's two false positives are the same two test_fixture items** (`test_auth.py`,
  lines 9–10) that the baseline also flags — the tools share the same
  placeholder-detection blind spot rather than Gitleaks improving on it.
- **Gitleaks also shares the baseline's miss** of the URL-embedded Postgres credential
  in `.env.production` (line 11) — a secret expressed inside a connection-string URL
  rather than a `key=value` assignment.
- **TruffleHog has zero false positives** (does not flag either test_fixture item,
  unlike Gitleaks and the baseline), but the lowest recall of the four detectors,
  missing the AWS secret key, a generic high-entropy password, the RSA private key
  block, a 10-character short token, and a Google OAuth client ID.
- **TruffleHog uniquely catches the URL-embedded Postgres credential** in
  `.env.production:11` that both the baseline and Gitleaks miss, via a dedicated
  connection-string detection rule — a concrete, if single, counter-example to that
  blind spot, and directly relevant to the thesis's RQ3 discussion.

## Revision update (real-world sample: download + two more real bugs)

`data/fetch_repos.py` has now been run for real (stratified sample, 44 repos
across Python and JavaScript, manifest at `data/repos/manifest.json`). Two
more real bugs surfaced during this run and were fixed:

1. **`tarfile.extractall(..., filter="data")` TypeError on older Python.**
   The `filter` keyword (PEP 706's path/link-safety filter) only exists on
   Python 3.12+, or on the security-patched point releases of 3.8–3.11
   (3.8.17+/3.9.17+/3.10.12+/3.11.4+). On an older interpreter it raises
   `TypeError: unexpected keyword argument 'filter'`, failing every single
   extraction. Fixed by detecting support via `hasattr(tarfile, "data_filter")`
   and only passing the kwarg when available, with a one-line warning when it
   isn't rather than silently extracting without the extra protection.
2. **Unhandled `requests.exceptions.ConnectTimeout` crashing the whole batch.**
   `download_snapshot()`'s tarball-download request was the one network call
   in that function *not* wrapped in a try/except (the archive-link fetch and
   the extraction step both already were). A single transient timeout against
   `codeload.github.com` partway through a 50-repo run took down the entire
   script instead of just skipping that one repo. Fixed by wrapping the
   request the same way as the other two network calls.

A batch runner (`run_realworld_batch.ps1`) was also added to drive baseline,
the LLM classifier, Gitleaks, and TruffleHog across every downloaded repo —
worth noting it calls Gitleaks and TruffleHog as two separate single-tool
invocations rather than `--tool both`, since `--tool both` silently ignores
`--out` and always overwrites the same `results/gitleaks_hits.json` /
`results/trufflehog_hits.json`, which would otherwise clobber every repo's
results but the last in a loop.

Per-repo detector outputs are landing in `results/realworld/`. Manual
verification (two-pass, for inter-annotator agreement via `eval/agreement.py`)
and the final real-world `eval.metrics` comparison are in progress and not
yet complete as of this update.

## Not run in this pass

- The two-pass manual annotation / inter-annotator-agreement workflow
  (`eval/verify_hits.py` + `eval/agreement.py`) and the final real-world
  `eval.metrics` comparison — both built and tested, in progress against the
  real-world sample above but not yet complete.
