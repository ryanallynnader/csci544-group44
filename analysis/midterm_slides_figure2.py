import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

CSV_PATH = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else Path(__file__).resolve().parent.parent / "data" / "study_A_4condition.csv"
)

PANEL = ["qwen2.5-7b", "llama-3.1-8b", "mistral-small-3.2-24b", "gemma-3-27b", "llama-3.3-70b-fp8", "qwen2.5-72b-awq", "claude-haiku-5.5", "gpt-6-luna"]
LABELS = ["stance", "toxicity", "emotion", "sarcasm"]


def percent_changed(rows, label, condition):
    no_context = {r["comment_id"]: r for r in rows if r["label_type"] == label and r["condition"] == "none"}
    changed = total = 0
    for row in rows:
        if row["label_type"] != label or row["condition"] != condition:
            continue
        base = no_context[row["comment_id"]]
        for model in PANEL:
            if row[model] and base[model]:
                total += 1
                changed += row[model] != base[model]
    return changed / total


def krippendorff_alpha(units):
    pair_counts = Counter()
    for answers in units:
        m = len(answers)
        if m < 2:
            continue
        counts = Counter(answers)
        for a in counts:
            for b in counts:
                pair_counts[(a, b)] += counts[a] * (counts[b] - (a == b)) / (m - 1)
    n = sum(pair_counts.values())
    totals = defaultdict(float)
    for (a, _), v in pair_counts.items():
        totals[a] += v
    observed = sum(v for (a, b), v in pair_counts.items() if a != b) / n
    expected = sum(totals[a] * totals[b] for a in totals for b in totals if a != b) / (n * (n - 1))
    return 1 - observed / expected


def agreement(rows, label, condition):
    units = [[r[m] for m in PANEL if r[m]]
             for r in rows if r["label_type"] == label and r["condition"] == condition]
    return krippendorff_alpha(units)


def main():
    with open(CSV_PATH, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    print(f"{'':<10} {'labels changed':^21} {'agreement (alpha)':^27}")
    print(f"{'label':<10} {'4 real':>10} {'4 unrel.':>10} {'none':>8} {'4 real':>8} {'4 unrel.':>9}")
    for label in LABELS:
        real = percent_changed(rows, label, "4_real")
        unrelated = percent_changed(rows, label, "4_unrelated")
        alphas = [agreement(rows, label, c) for c in ["none", "4_real", "4_unrelated"]]
        print(f"{label:<10} {100 * real:>9.1f}% {100 * unrelated:>9.1f}% "
              f"{alphas[0]:>8.2f} {alphas[1]:>8.2f} {alphas[2]:>9.2f}")


if __name__ == "__main__":
    main()
