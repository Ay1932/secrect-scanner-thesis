# Secret Scanning Thesis — Project Code

Companion codebase for the master's thesis *Detecting Leaked Secrets in
Public Code Repositories: A Comparative Study of Pattern-Based and
LLM-Assisted Scanning*.

## Table of contents

- [What this project does, and why](#what-this-project-does-and-why)
- [Current status at a glance](#current-status-at-a-glance)
- [Repository layout](#repository-layout)
- [Setup](#setup)
- [Walkthrough](#walkthrough-mirrors-the-proposals-phase-plan)
  - [Phase 2 — baseline scanner](#phase-2--baseline-scanner)
  - [Phase 3 — LLM classification layer](#phase-3--llm-classification-layer)
  - [Phase 4 — real-world sample + tool comparison](#phase-4--real-world-sample--tool-comparison)
- [How the evaluation works](#how-the-evaluation-works)
- [Troubleshooting / known gotchas](#troubleshooting--known-gotchas)
- [What's tested vs. what isn't](#whats-tested-vs-what-isnt)
- [Ethics note](#ethics-note)

## What this project does, and why

Secrets — API keys, database passwords, private key files — end up committed
to source control constantly, by accident. Tools exist to catch this before
or after the fact (Gitleaks, TruffleHog, GitHub's own secret scanning), and
they mostly work the same way: a list of regexes for known credential
formats, plus a fallback heuristic (Shannon entropy) for anything
high-randomness that doesn't match a known format. That fallback is also
their biggest weakness — entropy can't tell a real AWS key apart from a
test fixture that merely *looks* like one, which is a well-documented source
of false positives in the published literature this thesis builds on
(Meli et al., Basak et al. — see the thesis's Chapter 2 literature review).

This codebase implements and evaluates **four** detectors side by side,
against the same inputs, with the same scoring:

1. **Baseline** (`scanner/baseline.py` + `scanner/patterns.py`) — a
   regex-plus-entropy scanner in the classic style, built specifically so
   its failure modes are reproducible and explainable rather than a black
   box.
2. **LLM-augmented** (`scanner/llm_classifier.py`) — takes the baseline's
   candidate hits and re-classifies each one with an LLM given the
   surrounding code as context, on the theory that context (is this inside
   a `tests/` directory? Does the variable name suggest a fixture? Does the
   value itself look like a template string?) is exactly what a
   pattern/entropy detector structurally cannot use.
3. **Gitleaks** and
4. **TruffleHog** — established, widely-deployed open-source scanners, run
   unmodified as external benchmarks via `tools/run_baselines.py`, so the
   first two detectors aren't just compared to each other but to what
   practitioners actually use today.

All four are scored against the same hand-verified ground truth, using the
same precision/recall/F1 + statistical-significance methodology (see
[How the evaluation works](#how-the-evaluation-works)), first against a
small hand-built seed corpus with disputeless labels, and then against a
real-world sample of public GitHub repositories. This directly answers the
thesis's three research questions:

- **RQ1** — does an LLM re-classification layer reduce false positives over
  the regex/entropy baseline, and at what cost (if any) to recall?
- **RQ2** — how does this project's baseline and LLM-augmented detector
  compare, on identical inputs, to Gitleaks and TruffleHog?
- **RQ3** — which categories of secrets remain hardest to detect, and why?

## Current status at a glance

| Stage | Status |
|---|---|
| Baseline vs. seed corpus | ✅ Done. Precision 0.818 / recall 0.818 / F1 0.818 |
| LLM-augmented vs. seed corpus | ✅ Done. Precision 1.000 / recall 0.727 / F1 0.842 |
| Gitleaks vs. seed corpus | ✅ Done. Precision 0.778 / recall 0.636 / F1 0.700 |
| TruffleHog vs. seed corpus | ✅ Done. Precision 1.000 / recall 0.545 / F1 0.706 |
| Real-world sample downloaded | ✅ Done. 44 repos (Python + JavaScript), `data/repos/manifest.json` |
| All four detectors vs. real-world sample | 🔄 In progress (`run_realworld_batch.ps1`) |
| Manual verification (two-pass, inter-annotator agreement) | 🔄 In progress |
| Real-world `eval.metrics` comparison | ⏳ Blocked on the above |

Full numbers, confusion matrices, and the bugs found and fixed along the
way are in `results/RESULTS.md`. The seed-corpus numbers above are also
reported in the thesis itself (Table 5.1a/5.1b/5.1c, Sections 5.3–5.6).

## Repository layout

```
scanner/
  patterns.py           Regex definitions for known secret formats (AWS,
                        Google, GitHub, Slack, Stripe, OpenAI, Anthropic,
                        private-key headers, JWTs, a generic key=value
                        catch-all) plus the placeholder-word filter.
  baseline.py           Phase 2: walks a directory, applies patterns.py,
                        falls back to Shannon-entropy scoring on anything
                        unmatched, filters obvious placeholders, writes
                        one JSON hit per candidate.
  llm_classifier.py      Phase 3: takes baseline.py's output, sends each
                        candidate (plus surrounding code context) to an
                        LLM, gets back one of real_secret / placeholder /
                        test_fixture / non_secret_high_entropy.
tools/
  run_baselines.py       Wraps the Gitleaks and TruffleHog CLIs as
                        subprocesses, parses their native JSON, and
                        normalizes it into this project's shared hit
                        schema (same file/line/rule_id shape the other
                        two detectors use) so all four can be compared
                        through one evaluation call.
data/
  seed_corpus/           Two small hand-built repos (repo_alpha,
                        repo_beta) with deliberately planted real secrets,
                        placeholders, and test fixtures, plus a
                        disputeless hand-written labels.json. This is the
                        controlled validation set — see Phase 2 below for
                        why its "expected" false positives/negatives are
                        a feature, not a bug.
  fetch_repos.py         Stratified sampling of real public GitHub repos
                        via the GitHub API (by language, filtered by
                        size), downloads a tarball snapshot of each
                        (not a live clone, so the evaluation is against a
                        fixed point in time) and extracts it.
eval/
  metrics.py            Precision/recall/F1, 95% Wilson confidence
                        intervals, and McNemar's test (both the
                        chi-square approximation and the exact binomial
                        version) for any number of detectors scored
                        against one ground-truth file.
  verify_hits.py         Interactive CLI for manually labeling a
                        detector's hits to build ground truth for the
                        real-world sample (the seed corpus's labels.json
                        was instead written by hand, since it's small and
                        the "true" answer for each planted item is known
                        by construction).
  agreement.py           Compares two independent label files from
                        verify_hits.py (two passes over the same sampled
                        items) and reports percent agreement, Cohen's
                        kappa, and a confusion matrix between the two
                        passes — the inter-annotator-agreement figure.
results/                 All run output lands here (gitignored except
                        .gitkeep). results/RESULTS.md is the running log
                        of every real run, every bug found and fixed, and
                        the exact numbers — read it before trusting any
                        number quoted elsewhere.
config.py                 All tunables in one place: entropy threshold,
                        minimum candidate length, LLM backend/model/
                        timeout, skip-list of directories and binary
                        extensions. See its comments for current values.
.env.example              Copy to .env and fill in GITHUB_TOKEN /
                        ANTHROPIC_API_KEY as needed — never edit secrets
                        into config.py directly.
run_realworld_batch.ps1    Batch-runs all four detectors across every
                        repo in data/repos/, skipping whatever a repo has
                        already finished. See Phase 4 below for why this
                        exists instead of a hand-written loop.
```

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # then fill in GITHUB_TOKEN / ANTHROPIC_API_KEY as needed
```

**LLM backend.** The local backend is the recommended primary one (see the
proposal's Resources section for the reproducibility argument — a pinned
local model behaves identically regardless of when or where the experiment
is re-run, unlike a hosted API that can be silently updated or deprecated
between runs): install [Ollama](https://ollama.com), then
`ollama pull qwen3:8b`. For the hosted backend instead, set
`LLM_BACKEND=hosted` and `ANTHROPIC_API_KEY` in `.env`.

**Tool-comparison baseline.** Install
[Gitleaks](https://github.com/gitleaks/gitleaks#installing) and
[TruffleHog](https://github.com/trufflesecurity/trufflehog#installation),
then confirm both are on `PATH` in a **freshly opened** terminal:

```bash
gitleaks version
trufflehog --version
```

The "freshly opened" part matters — see
[Troubleshooting](#troubleshooting--known-gotchas) if either command isn't
found even though you just installed it.

**GitHub access (for Phase 4 only).** Create a personal access token
(github.com → Settings → Developer settings → Personal access tokens) —
read-only scope is enough — and put it in `.env` as `GITHUB_TOKEN`.
Unauthenticated requests are capped at ~60/hour and will fail fast on
anything beyond a handful of repos; with a token that's 5,000/hour.

## Walkthrough (mirrors the proposal's phase plan)

### Phase 2 — baseline scanner

Try it against the included seed corpus first — this is what validates
your whole setup end to end before touching anything external:

```bash
python -m scanner.baseline data/seed_corpus --out results/baseline_hits_seed.json
python -m eval.metrics \
  --ground-truth data/seed_corpus/labels.json \
  --detector baseline=results/baseline_hits_seed.json \
  --out results/metrics_summary.json
```

On the seed corpus as shipped, this scores **precision 0.818 / recall
0.818 / F1 0.818** (9 TP, 2 FP, 2 FN, 7 TN) — and that result is
*deliberate*, not a bug, because the corpus was hand-built to contain
exactly these failure modes:

- **Both false positives** are test-fixture API keys in `tests/test_auth.py`
  — strings that are shaped exactly like a real credential but are inert
  values used only in tests. A regex/entropy detector has no way to tell
  these apart from the real thing, because nothing about the *string
  itself* differs — only its context does. This is precisely the gap
  Phase 3's LLM layer exists to close.
- **Both false negatives** are edge cases the regex set can't catch by
  design: a 10-character short-lived token (`config.py` line 27, shorter
  than `MIN_CANDIDATE_LENGTH` in `config.py`) and a credential embedded
  inside a connection-string URL rather than a `key=value` assignment
  (`repo_beta/.env.production` line 11, which none of the
  `generic_secret_assignment`-style patterns in `scanner/patterns.py` are
  shaped to match).

Both are flagged inline in the seed files and in `labels.json`, and both
map directly to RQ3. If you tune `ENTROPY_THRESHOLD` or extend
`scanner/patterns.py`, re-run against this corpus first — it's small
enough to reason about by hand, and it's a controlled regression test
before anything touches real repositories.

### Phase 3 — LLM classification layer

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

This has been run for real against the seed corpus (local Ollama,
`qwen3:8b`, zero-shot, temperature 0). It correctly reclassifies both
`test_auth.py` false positives as `test_fixture`, pushing precision from
0.818 to 1.000 — but it also misclassifies one genuine Stripe key
(`repo_beta/src/index.js`) as a `placeholder`, introducing a *new* false
negative and pulling recall down from 0.818 to 0.727 (net F1: 0.818 →
0.842). In other words: the LLM layer does not purely filter at no cost
here, it traded one kind of error for a net reduction in false positives.
An exact McNemar's test on the three discordant predictions returns
p = 1.000 — not statistically significant at this sample size, which is
expected with only 20 ground-truth items; read the result as directional,
not conclusive, pending the real-world sample. Full breakdown in
`results/RESULTS.md` and the thesis's Table 5.1b.

(A simulated "ideal" classifier — one that always reclassifies correctly —
was used earlier in development purely to validate that the evaluation
harness's category-aware filtering logic behaves correctly before being
trusted against real classifier output. That simulated run is a smoke
test, not a result, and is reported separately from the real run above
wherever it's mentioned.)

### Phase 4 — real-world sample + tool comparison

**Step 1: download a real sample.**

```bash
python -m data.fetch_repos --count 50 --languages python,javascript --out data/repos
```

This has been run for real: 44 repos, split across Python and JavaScript,
stratified by language and filtered by size (`--min-size`/`--max-size` in
KB, defaults in `config.py`-adjacent CLI flags) to avoid both toy repos and
unmanageably large monorepos skewing the sample. The manifest of what was
downloaded (full name, language, size, stars, local path) is written to
`data/repos/manifest.json`. Two real bugs surfaced running this for the
first time and were fixed (full detail in `results/RESULTS.md`):

- `tarfile.extractall(..., filter="data")`'s `filter` keyword only exists
  on Python 3.12+ (or a security-patched 3.8.17+/3.9.17+/3.10.12+/3.11.4+);
  on an older interpreter it raised `TypeError` on every single extraction.
  Now detected at runtime via `hasattr(tarfile, "data_filter")` rather than
  assumed.
- The tarball-download request wasn't wrapped in a try/except, so a single
  transient connection timeout against `codeload.github.com` crashed the
  entire batch instead of just skipping that one repo. Fixed.

Start with `--count 3` to confirm your `GITHUB_TOKEN` and setup are correct
before committing to a full run — a real sampling run against 50 repos can
take a while and you don't want to discover an auth problem at repo 40.

**Step 2: run all four detectors against every downloaded repo.**

Don't hand-loop the individual commands across dozens of repos — use the
included `run_realworld_batch.ps1` instead:

```powershell
.\run_realworld_batch.ps1 -Limit 3   # sanity-check on the first 3 repos
.\run_realworld_batch.ps1            # then the full sample
```

This isn't just a convenience wrapper. There's a real gotcha it exists to
route around: **`tools.run_baselines --tool both` silently ignores `--out`
and always writes to the same fixed `results/gitleaks_hits.json` /
`results/trufflehog_hits.json`**, regardless of what repo you pass it. A
naive loop using `--tool both` would clobber every previous repo's results,
leaving only the last repo's output. `run_realworld_batch.ps1` avoids this
by calling Gitleaks and TruffleHog as two separate single-tool invocations,
each with its own explicit `--out`, giving every repo its own
`gitleaks_<repo_id>.json` / `trufflehog_<repo_id>.json`.

Output lands in `results/realworld/` as
`{baseline,llm,gitleaks,trufflehog}_<repo_id>.json` per repo (`<repo_id>` =
`org__repo`, matching the `data/repos/` folder names), with a running
summary in `results/realworld/batch_log.txt`. The script skips whatever a
repo has already finished, so it's safe to re-run after an interruption —
useful given the LLM-classification step through local Ollama is the slow
part across 40+ repos.

If you'd rather confirm the individual commands work on one repo first:

```bash
python -m scanner.baseline data/repos/<org>__<repo> --out results/realworld/baseline_<org>__<repo>.json
python -m scanner.llm_classifier results/realworld/baseline_<org>__<repo>.json --repo-root data/repos/<org>__<repo> --out results/realworld/llm_<org>__<repo>.json
python -m tools.run_baselines data/repos/<org>__<repo> --tool gitleaks --out results/realworld/gitleaks_<org>__<repo>.json
python -m tools.run_baselines data/repos/<org>__<repo> --tool trufflehog --out results/realworld/trufflehog_<org>__<repo>.json
```

(`<org>__<repo>` here is a placeholder to replace with a real folder name
from `data/repos/` — e.g. `fluentpython__example-code-2e` — not something
to type literally.)

**Step 3: manually verify a sample of hits, twice, to build ground truth.**

Real repos have no pre-existing labels.json — you have to build one, the
same way the seed corpus's was built by hand, just with a tool instead of
by inspection, and over a sample rather than every hit. `eval/verify_hits.py`
walks a detector's hits one at a time, shows the surrounding code, and lets
you assign a category:

| Category | What it means | Example |
|---|---|---|
| `real_secret` | A plausible live credential | An AWS key, a database password, an actual API token |
| `placeholder` | Obviously fake | `sk_test_xxxxxxxxxx`, `CHANGEME`, `your_api_key_here` |
| `test_fixture` | Real-looking, but in test code | A realistic-looking key hardcoded in `tests/` for a unit test |
| `non_secret_high_entropy` | High-entropy but not a credential at all | A SHA256 hash in `poetry.lock` or `package-lock.json`, a UUID, a base64 blob |
| `not_a_candidate` | The match itself is garbage | A false match that isn't credential-shaped at all |

**Only `real_secret` counts as a positive** in `eval/metrics.py` — everything
else scores as the detector correctly (or the ground truth correctly)
treating it as "not a secret." Mislabeling something directly skews
precision/recall, so when in doubt, slow down. One thing worth knowing
*before* a labeling session at real-repo scale: lockfiles and build
artifacts (`poetry.lock`, `package-lock.json`, `Cargo.lock`, etc.) are not
excluded by `config.py`'s `SKIP_EXTENSIONS`/`SKIP_DIR_NAMES`, so the
entropy fallback flags their embedded package hashes constantly — these
are `non_secret_high_entropy`, not `real_secret`, every time, even though
they're high-entropy strings that superficially look credential-shaped.

Run the tool **twice**, same `--sample` size both times (the `--seed`
defaults to 42, so both passes automatically sample the identical subset
of hits — this is what makes the two passes comparable):

```bash
python -m eval.verify_hits results/realworld/baseline_<org>__<repo>.json \
  --repo-root data/repos/<org>__<repo> \
  --labels-out data/real_world_labels_pass1.json --sample 30
```

Then — **without looking back at pass 1's labels**, ideally after a real
break (a different day is best) — do it again into a separate file:

```bash
python -m eval.verify_hits results/realworld/baseline_<org>__<repo>.json \
  --repo-root data/repos/<org>__<repo> \
  --labels-out data/real_world_labels_pass2.json --sample 30
```

The tool is resumable: already-labeled `(file, line)` pairs are skipped, so
you can label 15 today and 15 tomorrow within the same pass without redoing
work. `q` quits cleanly at any point; `s` skips an item you can't judge yet
without consuming your labeling budget for it.

**Step 4: measure inter-annotator agreement, then compare all four detectors.**

```bash
python -m eval.agreement data/real_world_labels_pass1.json data/real_world_labels_pass2.json --out results/iaa_summary.json
```

This reports percent agreement, Cohen's kappa (with the standard
Landis & Koch interpretation bands), and a confusion matrix between the two
passes — this is the inter-annotator-agreement figure that belongs in the
thesis's methodology section, since it quantifies how reliable "ground
truth" actually is when one person (you) is the only annotator.

For the ground truth to actually score detectors against, use whichever
pass you trust more, or merge the two (resolving any disagreements by
hand) into `data/real_world_labels.json`, then:

```bash
python -m eval.metrics --ground-truth data/real_world_labels.json \
  --detector baseline=results/realworld/baseline_<org>__<repo>.json \
  --detector llm=results/realworld/llm_<org>__<repo>.json \
  --detector gitleaks=results/realworld/gitleaks_<org>__<repo>.json \
  --detector trufflehog=results/realworld/trufflehog_<org>__<repo>.json \
  --out results/metrics_summary_realworld.json
```

## How the evaluation works

Every detector's output is normalized into the same shape — a list of
`{file, line, rule_id, ...}` hits — so `eval/metrics.py` can score any
combination of them against one `labels.json`-style ground-truth file in a
single call. For each detector, every ground-truth item is either a true
positive (detector flagged it, and it's a `real_secret`), a false negative
(it's a `real_secret` the detector missed), a false positive (detector
flagged something that isn't a `real_secret`), or a true negative. From
those four counts:

- **Precision / recall / F1** in the usual sense.
- **95% Wilson confidence intervals** on precision and recall — chosen over
  the simpler normal-approximation interval because Wilson intervals stay
  well-behaved at small sample sizes and don't produce nonsensical bounds
  outside [0, 1], which matters a great deal on a 20-item seed corpus.
- **McNemar's test** for every pairwise detector comparison, on the
  discordant pairs (items the two detectors disagree on). Both the
  chi-square approximation and the exact two-sided binomial version are
  reported; the exact version is the one to trust whenever the number of
  discordant pairs is small (as a rule of thumb, well under ~25), which is
  the normal case on the seed corpus and will often still be true on a
  real-world sample of modest size.

The same harness runs against the seed corpus and the real-world sample —
the only thing that changes is where `labels.json` comes from (hand-written
for the seed corpus; built via `eval/verify_hits.py` for the real-world
sample).

## Troubleshooting / known gotchas

A running list of real problems hit while actually using this pipeline,
and what they turned out to be — kept here so the next person (or future
you) doesn't have to re-diagnose them:

- **`gitleaks`/`trufflehog` "not recognized" even right after installing.**
  Almost always a stale `PATH` in an already-open terminal — installers
  (winget, a manual PATH edit) update the permanent environment variable,
  but a terminal that was already running read `PATH` once at startup and
  won't see the change. Close and reopen the terminal. If it persists, the
  install may not have added itself to `PATH` at all (this has happened
  with `winget install Gitleaks.Gitleaks`); locate the real install path
  (`Get-Command gitleaks` once it does work, or search under
  `$env:LOCALAPPDATA\Microsoft\WinGet\Packages`) and add that folder to
  `PATH` **permanently** via
  `[Environment]::SetEnvironmentVariable("Path", $env:Path + ";<folder>", "User")`
  — a session-scoped `$env:Path` edit only lasts until that terminal closes.
- **`ModuleNotFoundError: No module named 'tools'` (or `scanner`, `eval`,
  `data`)** — every `python -m ...` command in this README must be run from
  the project root (`secret-scanner-thesis/`), not from your home directory
  or anywhere else. `cd` into the project first.
- **`tools.run_baselines ... --tool both` silently overwrites previous
  results** — see [Phase 4, step 2](#phase-4--real-world-sample--tool-comparison)
  above. Use `run_realworld_batch.ps1`, or call `--tool gitleaks` and
  `--tool trufflehog` separately with explicit `--out` each.
- **`TypeError: extractall() got an unexpected keyword argument 'filter'`**
  during `data.fetch_repos` — your Python is older than 3.12 (and not on a
  security-patched 3.8.17+/3.9.17+/3.10.12+/3.11.4+ point release). Already
  fixed in `data/fetch_repos.py` (detected via `hasattr`), but if you see
  this, you're on an un-patched copy of the script.
- **A `fetch_repos.py` run crashes partway through on a `ConnectTimeout` to
  `codeload.github.com`** — a transient network blip, not a sign anything
  is misconfigured. Already fixed to skip just that one repo and continue;
  `download_snapshot()` also skips any repo folder that already exists, so
  re-running the same command resumes rather than re-downloading everything.
- **GitHub API returns `403` during sampling** — almost always the
  unauthenticated rate limit (~60 requests/hour). Set `GITHUB_TOKEN` in
  `.env`. PyGithub's own backoff/retry logic absorbs an occasional one, but
  don't rely on that for a real run.
- **`0 hits loaded` from `eval.verify_hits` for some repo** — not
  necessarily an error. It means the baseline scanner found zero regex/
  entropy candidates in that specific repo, which is entirely plausible for
  a small or unusually clean one. Pick a different repo from
  `data/repos/manifest.json` — check hit counts with
  `python -c "import json; print(len(json.load(open('results/realworld/baseline_<repo_id>.json'))))"`
  before committing to one for manual verification.
- **Mislabeling lockfile hashes as `real_secret`** — see the category table
  in [Phase 4, step 3](#phase-4--real-world-sample--tool-comparison). This
  silently and significantly skews precision/recall if it slips through,
  since `eval/metrics.py` treats every `real_secret` label as ground truth
  positive with no further sanity check.
- **`KeyError: 'chi2_statistic'` from `eval.metrics`** — happened when two
  detectors agreed on every single labeled item (zero discordant pairs),
  because a code path still used the pre-rename key names. Fixed; if you
  see this, you're on an outdated copy of `eval/metrics.py`.
- **Gitleaks/TruffleHog scoring every hit as a false negative despite
  genuinely finding things** — a path-normalization mismatch between how
  these tools report file paths (relative to the current working
  directory, including the scanned-target prefix) versus how ground truth
  and the other detectors report them (relative to the scanned root only).
  Fixed via `normalize_relpath()` in `tools/run_baselines.py`; see
  `results/RESULTS.md` for the full diagnosis if you want the details.

## What's tested vs. what isn't

Run for real, with committed results and numbers quoted in the thesis
(`results/RESULTS.md` has the full detail including every bug found along
the way): the baseline scanner and LLM classifier against the seed corpus,
Gitleaks and TruffleHog against the seed corpus, and the evaluation harness
(precision/recall/F1, Wilson confidence intervals, both McNemar's variants)
validated against all four detectors together.

Also run for real: `data/fetch_repos.py` against the live GitHub API — 44
repos downloaded (`data/repos/manifest.json`). The per-repo detector batch
(`run_realworld_batch.ps1`) is in progress against that sample.

Not yet complete: the two-pass manual-verification workflow
(`eval/verify_hits.py` + `eval/agreement.py`) and the final real-world
`eval.metrics` comparison. Both are built and unit-tested; what's missing
is finishing the manual labeling itself.

## Ethics note

Per the proposal's Section 9, `data/fetch_repos.py` only reads public
repository content via the GitHub API within its rate limits, and nothing
in this repo attempts to validate or use a discovered credential against a
live service. If Phase 4 turns up a real, apparently-live secret in a real
repository, do not commit it anywhere (including `results/` or git
history) — record only the redacted form already produced by `redact()`
in `scanner/baseline.py` / `tools/run_baselines.py` (every hit's raw
matched value is redacted before being written to any `results/*.json`
file, in both the dedicated `matched_value_redacted` field and inside
`line_text`), and follow the responsible-disclosure note in the proposal
before doing anything else with it.
