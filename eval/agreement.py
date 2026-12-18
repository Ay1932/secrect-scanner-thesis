"""
Inter-annotator agreement between two independent manual-labeling passes
produced by eval/verify_hits.py (two passes run with the same --seed and
--sample, so they cover the identical subset of hits -- see that module's
docstring).

Reports, over the (file, line) items both passes actually labeled:
    - raw percent agreement
    - Cohen's kappa (unweighted, over the five label categories)
    - a confusion matrix of pass-1 category vs. pass-2 category
    - the list of items the two passes disagreed on, for manual review

Cohen's kappa is computed from scratch (no sklearn/pandas dependency):
    kappa = (p_o - p_e) / (1 - p_e)
where p_o is observed agreement and p_e is the agreement expected by
chance given each pass's marginal category distribution.

Usage:
    python -m eval.agreement data/real_world_labels_pass1.json data/real_world_labels_pass2.json
    python -m eval.agreement data/real_world_labels_pass1.json data/real_world_labels_pass2.json \\
        --out results/iaa_summary.json
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def load_labels(path: Path) -> dict[tuple[str, int], str]:
    data = json.loads(path.read_text())
    return {(entry["file"], entry["line"]): entry["category"] for entry in data.get("labels", [])}


def cohens_kappa(pairs: list[tuple[str, str]]) -> float:
    """Unweighted Cohen's kappa for a list of (rater_a_label, rater_b_label) pairs."""
    n = len(pairs)
    if n == 0:
        return float("nan")

    categories = sorted({c for pair in pairs for c in pair})
    a_counts = Counter(p[0] for p in pairs)
    b_counts = Counter(p[1] for p in pairs)

    p_o = sum(1 for a, b in pairs if a == b) / n
    p_e = sum((a_counts.get(c, 0) / n) * (b_counts.get(c, 0) / n) for c in categories)

    if p_e == 1.0:
        # Both raters used exactly one, identical category for everything --
        # agreement is total and chance-agreement is undefined in the usual
        # sense; report kappa as 1.0 rather than dividing by zero.
        return 1.0
    return (p_o - p_e) / (1 - p_e)


def kappa_interpretation(k: float) -> str:
    # Landis & Koch (1977) rule-of-thumb bands, commonly cited for kappa.
    if k < 0:
        return "worse than chance"
    if k < 0.20:
        return "slight"
    if k < 0.40:
        return "fair"
    if k < 0.60:
        return "moderate"
    if k < 0.80:
        return "substantial"
    return "almost perfect"


def main():
    ap = argparse.ArgumentParser(description="Compute inter-annotator agreement between two label files")
    ap.add_argument("pass1", type=Path)
    ap.add_argument("pass2", type=Path)
    ap.add_argument("--out", type=Path, default=None, help="Optional path to write a JSON summary")
    args = ap.parse_args()

    labels1 = load_labels(args.pass1)
    labels2 = load_labels(args.pass2)

    common_keys = sorted(set(labels1) & set(labels2))
    only_in_1 = sorted(set(labels1) - set(labels2))
    only_in_2 = sorted(set(labels2) - set(labels1))

    if not common_keys:
        print("No (file, line) items are labeled in BOTH files -- nothing to compare.")
        print(f"{args.pass1}: {len(labels1)} items.  {args.pass2}: {len(labels2)} items.")
        if only_in_1 or only_in_2:
            print("This usually means the two passes were not run with the same --sample/--seed "
                  "against the same hits file.")
        return

    pairs = [(labels1[k], labels2[k]) for k in common_keys]
    n = len(pairs)
    n_agree = sum(1 for a, b in pairs if a == b)
    pct_agreement = n_agree / n
    kappa = cohens_kappa(pairs)

    categories = sorted({c for pair in pairs for c in pair})
    confusion: dict[str, Counter] = {c: Counter() for c in categories}
    for a, b in pairs:
        confusion[a][b] += 1

    disagreements = [
        {"file": k[0], "line": k[1], "pass1": labels1[k], "pass2": labels2[k]}
        for k in common_keys if labels1[k] != labels2[k]
    ]

    print(f"Compared {n} items labeled in both {args.pass1.name} and {args.pass2.name}")
    if only_in_1 or only_in_2:
        print(f"  ({len(only_in_1)} labeled only in pass 1, {len(only_in_2)} only in pass 2 -- "
              f"excluded from this comparison)")
    print(f"\nRaw percent agreement: {pct_agreement:.1%}  ({n_agree}/{n})")
    print(f"Cohen's kappa:         {kappa:.3f}  ({kappa_interpretation(kappa)} agreement)")

    print("\nConfusion matrix (rows = pass 1, columns = pass 2):")
    header = "  " + " ".join(f"{c[:12]:>14}" for c in categories)
    print(header)
    for row_cat in categories:
        row = " ".join(f"{confusion[row_cat].get(col_cat, 0):>14}" for col_cat in categories)
        print(f"  {row}   <- pass1={row_cat}")

    if disagreements:
        print(f"\n{len(disagreements)} disagreement(s):")
        for d in disagreements:
            print(f"  {d['file']}:{d['line']}  pass1={d['pass1']}  pass2={d['pass2']}")
    else:
        print("\nNo disagreements -- perfect agreement on every common item.")

    if args.out:
        summary = {
            "n_compared": n,
            "n_pass1_only": len(only_in_1),
            "n_pass2_only": len(only_in_2),
            "percent_agreement": round(pct_agreement, 4),
            "cohens_kappa": round(kappa, 4) if kappa == kappa else None,  # NaN check
            "kappa_interpretation": kappa_interpretation(kappa) if kappa == kappa else None,
            "confusion_matrix": {r: dict(confusion[r]) for r in categories},
            "disagreements": disagreements,
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, indent=2))
        print(f"\nWrote summary to {args.out}")


if __name__ == "__main__":
    main()
