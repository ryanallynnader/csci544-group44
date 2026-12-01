"""Human-human agreement (Krippendorff's alpha) per label type x context condition.

The human version of the Study A agreement results: how much the human raters agree with each
other in each condition, and whether context raises or lowers that agreement, with 95%
bootstrap intervals (comments resampled with replacement, same method as the model panel).

  input : one or more answer CSVs, either of:
            - the Google Sheet "responses" tab (File > Download > CSV): everyone's answers in one file
            - each rater's "Download my answers (backup)" file from the labeling site: list them all
          plus the screen key in handlabel_keys/
  output: a table printed to the screen, and optionally a CSV (--out)

Needs only the Python standard library. Does NOT need the big Git LFS data files.

Usage (from the repo root):
  python3 analysis/human_agreement.py responses.csv
  python3 analysis/human_agreement.py answers/*.csv                 (one backup file per rater)
  python3 analysis/human_agreement.py responses.csv --out results/human_agreement_set1.csv
  python3 analysis/human_agreement.py responses.csv --key handlabel_keys/key_setB.csv     (Set 2)
  python3 analysis/human_agreement.py responses.csv --raters member1 member2 member4        (only these)
  python3 analysis/human_agreement.py responses.csv --include-partial                       (unfinished raters too)

Cleaning (same rules as carc_pipeline/read_responses.py):
  - a screen answered more than once keeps the latest answer
  - rows whose screen is not in the key, or belongs to another rater, are skipped
  - stance with no context is left out (there is no comment to take a stance toward)
"""
import argparse
import csv
import random
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_KEY = REPO / "handlabel_keys" / "key_setA.csv"

LABEL_TYPES = ["toxicity", "sarcasm", "stance", "emotion"]
CONDITIONS = ["none", "parent", "4_real", "4_unrelated"]
CONDITION_NAMES = {"none": "none", "parent": "parent",
                   "4_real": "4 real", "4_unrelated": "4 unrelated"}
# the labeling site's names for the conditions -> the names used in the paper and study_A CSV
SITE_TO_CONDITION = {"none": "none", "parent": "parent",
                     "ancestors": "4_real", "foreign": "4_unrelated"}

# (this, minus that): the same comparisons as the model-panel table
COMPARISONS = [("parent", "none"), ("4_real", "none"), ("4_unrelated", "none"),
               ("4_real", "4_unrelated"), ("4_real", "parent")]

SEED = 544
N_RESAMPLES = 1000


# Krippendorff's alpha (nominal), same code as midterm_report_table4.py

def coincidences(votes):
    """One comment's contribution to Krippendorff's coincidence matrix."""
    votes = [v for v in votes if v]
    m = len(votes)
    out = Counter()
    if m < 2:
        return out
    counts = Counter(votes)
    for a in counts:
        for b in counts:
            out[(a, b)] += counts[a] * (counts[b] - (a == b)) / (m - 1)
    return out


def alpha(per_comment):
    """Krippendorff's alpha (nominal) from per-comment coincidences. None if undefined."""
    total = Counter()
    for c in per_comment:
        total.update(c)
    n = sum(total.values())
    if n < 2:
        return None
    per_label = defaultdict(float)
    for (a, _), v in total.items():
        per_label[a] += v
    observed = sum(v for (a, b), v in total.items() if a != b) / n
    expected = sum(per_label[a] * per_label[b]
                   for a in per_label for b in per_label if a != b) / (n * (n - 1))
    if expected == 0:        # everyone gave the same answer to everything
        return None
    return 1 - observed / expected


# loading

def load(responses_paths, key_path, only_raters, include_partial):
    key = {r["screen_id"]: r for r in csv.DictReader(open(key_path, encoding="utf-8"))}
    screens_per_rater = Counter(r["rater"] for r in key.values())

    latest = {}          # (rater, screen_id) -> row
    skipped = 0
    rows = []
    for path in responses_paths:
        rows.extend(csv.DictReader(open(path, encoding="utf-8-sig")))
    for row in rows:
        rater, screen = row["rater"], row["screen_id"]
        if screen not in key or key[screen]["rater"] != rater:
            skipped += 1
            continue
        kept = latest.get((rater, screen))
        if kept is None or row["answered_at"] >= kept["answered_at"]:
            latest[(rater, screen)] = row

    answered = Counter(rater for rater, _ in latest)
    print(f"Key: {key_path.name}   Answer files: {', '.join(p.name for p in responses_paths)}")
    if skipped:
        print(f"Skipped {skipped} rows whose screen is not in this key (other set or unknown).")
    print("\nScreens answered per rater:")
    used = []
    empty_slots = [r for r in sorted(screens_per_rater) if answered[r] == 0]
    for rater in sorted(screens_per_rater):
        n, of = answered[rater], screens_per_rater[rater]
        if n == 0:
            continue                      # an unused slot in the key: not listed
        if only_raters and rater not in only_raters:
            status = "not selected"
        elif n < of and not include_partial:
            status = "UNFINISHED, left out (use --include-partial to keep)"
        else:
            status = "used"
            used.append(rater)
        print(f"  {rater:16}{n:4} of {of:<4} {status}")
    if empty_slots:
        print(f"  (key slots with no answers, not listed: {', '.join(empty_slots)})")
    print(f"Raters used: {len(used)}\n")
    if len(used) < 2:
        raise SystemExit("Need at least two raters to measure agreement.")

    # labels[(label_type, condition)][item_id] -> list of answers, one per rater
    labels = defaultdict(lambda: defaultdict(list))
    for (rater, screen), row in latest.items():
        if rater not in used:
            continue
        k = key[screen]
        condition = SITE_TO_CONDITION[k["context_level"]]
        for L in LABEL_TYPES:
            if L == "stance" and condition == "none":
                continue
            if row[L]:
                labels[(L, condition)][k["item_id"]].append(row[L])
    return labels, used


# main

def signed(x):
    return ("+" if x >= 0 else "-") + f"{abs(x):.3f}".lstrip("0")


def fmt(x):
    return "--" if x is None else (f"{x:.3f}".lstrip("0") if x >= 0 else f"-{abs(x):.3f}".lstrip("0"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("responses", type=Path, nargs="+",
                        help="answer CSV(s): the Google Sheet download, or each rater's backup file")
    parser.add_argument("--key", type=Path, default=DEFAULT_KEY, help="screen key (default: Set 1)")
    parser.add_argument("--raters", nargs="+", help="only these raters (default: everyone who finished)")
    parser.add_argument("--include-partial", action="store_true", help="also use raters who have not finished")
    parser.add_argument("--resamples", type=int, default=N_RESAMPLES)
    parser.add_argument("--out", type=Path, help="also save the table as CSV")
    args = parser.parse_args()

    labels, used = load(args.responses, args.key, args.raters, args.include_partial)

    coinc = {(L, C): {item: coincidences(v) for item, v in labels[(L, C)].items()}
             for L in LABEL_TYPES for C in CONDITIONS}
    agreement = {k: alpha(v.values()) for k, v in coinc.items()}
    items = sorted({item for per in labels.values() for item in per})

    rng = random.Random(SEED)
    interval = {}
    for L in LABEL_TYPES:
        for c1, c2 in COMPARISONS:
            if agreement[(L, c1)] is None or agreement[(L, c2)] is None:
                continue
            diffs = []
            for _ in range(args.resamples):
                sample = [items[rng.randrange(len(items))] for _ in items]
                a1 = alpha(coinc[(L, c1)][i] for i in sample if i in coinc[(L, c1)])
                a2 = alpha(coinc[(L, c2)][i] for i in sample if i in coinc[(L, c2)])
                if a1 is not None and a2 is not None:
                    diffs.append(a1 - a2)
            diffs.sort()
            n = len(diffs)
            interval[(L, c1, c2)] = (diffs[int(0.025 * n)], diffs[int(0.975 * n) - 1])

    # table 1: alpha per cell, change from none (stance: change from parent)
    print(f"Human-human agreement, {len(items)} comments, {len(used)} raters")
    header = f"{'Label':10}{'Context':13}{'Comments':>9}{'Alpha':>8}   Change [95% CI]"
    print(header)
    print("-" * len(header))
    rows_out = []
    for L in LABEL_TYPES:
        base = "parent" if L == "stance" else "none"
        for C in CONDITIONS:
            name = L.capitalize() if C == "none" else ""
            n_items = len(labels[(L, C)])
            a = agreement[(L, C)]
            if L == "stance" and C == "none":
                delta = "n/a (no comment to take a stance toward)"
            elif L == "stance" and C == "4_unrelated":
                delta = "n/a (asks about a comment the author never replied to)"
            elif C == base:
                delta = "-- (baseline)"
            else:
                comp = (L, C, base)
                if comp in interval and a is not None:
                    lo, hi = interval[comp]
                    star = " *" if lo > 0 or hi < 0 else ""
                    delta = f"{signed(a - agreement[(L, base)])} [{signed(lo)}, {signed(hi)}]{star}"
                else:
                    delta = "--"
            print(f"{name:10}{CONDITION_NAMES[C]:13}{n_items:>9}{fmt(a):>8}   {delta}")
            rows_out.append({"label_type": L, "condition": C, "comments": n_items, "raters": len(used),
                             "alpha": "" if a is None else round(a, 4)})
        print("-" * len(header))
    print("Change: this row's alpha minus the baseline (no context; for stance, the parent).")
    print("* = the 95% interval excludes zero, so the change is unlikely to be chance.\n")

    # table 2: the other comparisons (real vs unrelated, 4 real vs parent)
    print("Other comparisons (alpha difference [95% CI])")
    for L in LABEL_TYPES:
        for c1, c2 in [("4_real", "4_unrelated"), ("4_real", "parent")]:
            comp = (L, c1, c2)
            if comp not in interval or (L == "stance" and c2 == "4_unrelated"):
                continue
            lo, hi = interval[comp]
            star = " *" if lo > 0 or hi < 0 else ""
            d = agreement[(L, c1)] - agreement[(L, c2)]
            print(f"  {L:10}{CONDITION_NAMES[c1]} vs {CONDITION_NAMES[c2]:12}{signed(d)} [{signed(lo)}, {signed(hi)}]{star}")
            rows_out.append({"label_type": L, "condition": f"{c1}_minus_{c2}", "comments": "",
                             "raters": len(used), "alpha": round(d, 4), "ci_low": round(lo, 4),
                             "ci_high": round(hi, 4)})
    # add the baseline-change intervals to the CSV rows
    for r in rows_out:
        base = "parent" if r["label_type"] == "stance" else "none"
        comp = (r["label_type"], r["condition"], base)
        if comp in interval:
            r["change_vs_" + "baseline"] = round(agreement[(r["label_type"], r["condition"])]
                                                 - agreement[(r["label_type"], base)], 4)
            r["ci_low"], r["ci_high"] = (round(x, 4) for x in interval[comp])

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        fields = ["label_type", "condition", "comments", "raters", "alpha",
                  "change_vs_baseline", "ci_low", "ci_high"]
        with open(args.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows_out)
        print(f"\nSaved {args.out}")


if __name__ == "__main__":
    main()