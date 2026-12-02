"""Leave-one-model-out: does any single model drive the Study A agreement results?

Repeats the Study A agreement comparisons ten times: once with the full nine-model panel, then
nine more times, each with one model removed. For every comparison it reports the change in
Krippendorff's alpha with a 95% bootstrap interval, and whether the conclusion (a clear rise,
a clear drop, or no clear change) stays the same as with the full panel.

  input : data/study_A_4condition.csv (Git LFS: run `git lfs pull` first)
  output: two tables printed to the screen, and optionally a CSV (--out)

Needs numpy (included with conda/Anaconda). If `python3` says "No module named numpy",
run it with `python` from your conda environment instead.

Usage (from the repo root):
  python analysis/leave_one_model_out.py
  python analysis/leave_one_model_out.py --out results/leave_one_model_out.csv
  python analysis/leave_one_model_out.py --data /some/study_A_4condition.csv --resamples 2000

Method: the same alpha (nominal Krippendorff) and the same bootstrap (comments resampled with
replacement, 1,000 times) as midterm_report_table4.py. All ten panels and all comparisons share
the same resamples, so differences between panels come from the models, not from the sampling.
The full-panel intervals can differ from the midterm table in the third decimal because the
random draws are not the same ones.
"""
import argparse
import csv
from collections import Counter
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
DEFAULT_DATA = REPO / "data" / "study_A_4condition.csv"

PANEL = ["qwen2.5-7b", "llama-3.1-8b", "mistral-small-3.2-24b", "gemma-3-27b",
         "llama-3.3-70b-fp8", "qwen2.5-72b-awq", "gpt-oss-120b",
         "claude-haiku-5.5", "gpt-6-luna"]
LABEL_TYPES = ["toxicity", "sarcasm", "stance", "emotion"]
CONDITIONS = ["none", "parent", "4_real", "4_unrelated"]
SHORT = {"none": "none", "parent": "parent", "4_real": "4real", "4_unrelated": "4unrel"}

# The comparisons behind the paper's claims: (label type, this condition, minus that condition).
# Stance against no context and stance with unrelated context are left out, as in the paper.
COMPARISONS = [
    ("stance",   "parent", "none"),        # RQ1: stance rises with the parent
    ("stance",   "4_real", "none"),
    ("toxicity", "4_real", "none"),        # RQ1: no clear change for the other three
    ("sarcasm",  "4_real", "none"),
    ("emotion",  "4_real", "none"),
    ("toxicity", "4_unrelated", "none"),   # RQ2: unrelated text vs no context
    ("sarcasm",  "4_unrelated", "none"),
    ("emotion",  "4_unrelated", "none"),
    ("toxicity", "4_real", "4_unrelated"), # RQ2: real vs unrelated context
    ("sarcasm",  "4_real", "4_unrelated"),
    ("emotion",  "4_real", "4_unrelated"),
]

SEED = 544
N_RESAMPLES = 1000


def load(path):
    """answers[(label_type, condition)][comment_id] = {model: answer}"""
    csv.field_size_limit(10 ** 9)
    reader = csv.DictReader(open(path, encoding="utf-8"))
    if reader.fieldnames[0].startswith("version https://git-lfs"):
        raise SystemExit(f"{path} is a Git LFS pointer, not the real file. "
                         "Run: git lfs install && git lfs pull")
    missing = [m for m in PANEL if m not in reader.fieldnames]
    if missing:
        raise SystemExit(f"{path} has no column(s): {', '.join(missing)}")
    answers = {}
    for row in reader:
        answers.setdefault((row["label_type"], row["condition"]), {})[row["comment_id"]] = \
            {m: row[m] for m in PANEL}
    return answers


def coincidence_matrix(per_comment, comments, models, labels):
    """(comments, K*K) array: each comment's contribution to Krippendorff's coincidences."""
    index = {lab: i for i, lab in enumerate(labels)}
    K = len(labels)
    out = np.zeros((len(comments), K * K))
    for row, cid in enumerate(comments):
        votes = [per_comment[cid][m] for m in models if per_comment.get(cid, {}).get(m)]
        m = len(votes)
        if m < 2:
            continue
        counts = Counter(votes)
        for a, na in counts.items():
            for b, nb in counts.items():
                out[row, index[a] * K + index[b]] += na * (nb - (a == b)) / (m - 1)
    return out


def alphas(totals, K):
    """Krippendorff's alpha (nominal) for each row of summed coincidences, shape (R, K*K)."""
    t = totals.reshape(-1, K, K)
    n = t.sum(axis=(1, 2))
    per_label = t.sum(axis=2)
    observed = (n - np.trace(t, axis1=1, axis2=2)) / n
    expected = (n ** 2 - (per_label ** 2).sum(axis=1)) / (n * (n - 1))
    return 1 - observed / expected


def verdict(lo, hi):
    return "up" if lo > 0 else "down" if hi < 0 else "no clear change"


def signed(x):
    return ("+" if x >= 0 else "-") + f"{abs(x):.3f}".lstrip("0")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="study_A_4condition.csv")
    parser.add_argument("--resamples", type=int, default=N_RESAMPLES)
    parser.add_argument("--out", type=Path, help="also save every result as CSV")
    args = parser.parse_args()

    answers = load(args.data)
    comments = sorted(answers[("toxicity", "none")])
    n = len(comments)
    print(f"Study A: {n} comments, {len(PANEL)} models, {args.resamples} bootstrap resamples\n")

    # one shared set of resamples: weights[r, c] = how often comment c is drawn in resample r
    rng = np.random.default_rng(SEED)
    weights = rng.multinomial(n, np.full(n, 1 / n), size=args.resamples).astype(float)

    panels = [("full panel", PANEL)] + [(f"without {m}", [x for x in PANEL if x != m]) for m in PANEL]
    results = []   # one dict per (panel, comparison)
    for name, models in panels:
        for L, c1, c2 in COMPARISONS:
            labels = sorted({a for C in (c1, c2) for per in answers[(L, C)].values()
                             for a in per.values() if a})
            K = len(labels)
            point, boot = [], []
            for C in (c1, c2):
                matrix = coincidence_matrix(answers[(L, C)], comments, models, labels)
                point.append(alphas(matrix.sum(axis=0, keepdims=True), K)[0])
                boot.append(alphas(weights @ matrix, K))
            diff = np.sort(boot[0] - boot[1])
            lo = diff[int(0.025 * len(diff))]
            hi = diff[int(0.975 * len(diff)) - 1]
            results.append({"panel": name, "label_type": L, "comparison": f"{c1} minus {c2}",
                            "alpha_" + "this": round(point[0], 4), "alpha_that": round(point[1], 4),
                            "change": round(point[0] - point[1], 4),
                            "ci_low": round(lo, 4), "ci_high": round(hi, 4),
                            "verdict": verdict(lo, hi)})

    full = {(r["label_type"], r["comparison"]): r for r in results if r["panel"] == "full panel"}
    for r in results:
        r["same_as_full_panel"] = r["verdict"] == full[(r["label_type"], r["comparison"])]["verdict"]

    # table 1: change in alpha per panel; * = interval excludes zero; ! = conclusion differs
    cols = [(L, f"{c1} minus {c2}") for L, c1, c2 in COMPARISONS]
    heads = [f"{L[:4]} {SHORT[c1]}-{SHORT[c2]}" for L, c1, c2 in COMPARISONS]
    width = max(len(h) for h in heads) + 2
    print("Change in alpha for each panel")
    print("* = the 95% interval excludes zero    ! = a different conclusion from the full panel")
    print(f"{'Panel':32}" + "".join(f"{h:>{width}}" for h in heads))
    by_key = {(r["panel"], r["label_type"], r["comparison"]): r for r in results}
    for name, _ in panels:
        cells = []
        for L, comp in cols:
            r = by_key[(name, L, comp)]
            mark = ("*" if r["verdict"] != "no clear change" else " ") + \
                   (" " if r["same_as_full_panel"] else "!")
            cells.append(f"{signed(r['change'])}{mark}")
        print(f"{name:32}" + "".join(f"{c:>{width}}" for c in cells))
        if name == "full panel":
            print("-" * (32 + width * len(cols)))

    # table 2: one line per comparison
    print("\nDoes the full-panel conclusion survive removing each model?")
    for L, c1, c2 in COMPARISONS:
        comp = f"{c1} minus {c2}"
        f = full[(L, comp)]
        flips = [r["panel"].replace("without ", "") for r in results
                 if r["panel"] != "full panel" and r["label_type"] == L
                 and r["comparison"] == comp and not r["same_as_full_panel"]]
        changes = [r["change"] for r in results if r["panel"] != "full panel"
                   and r["label_type"] == L and r["comparison"] == comp]
        line = (f"  {L:9}{c1 + ' vs ' + c2:24}full: {signed(f['change'])} ({f['verdict']}); "
                f"range without one model {signed(min(changes))} to {signed(max(changes))}; ")
        line += "same in all 9" if not flips else f"differs without: {', '.join(flips)}"
        print(line)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with open(args.out, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(results[0]))
            w.writeheader()
            w.writerows(results)
        print(f"\nSaved {args.out}")


if __name__ == "__main__":
    main()
