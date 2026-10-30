import csv
import sys
from collections import defaultdict
from pathlib import Path

CSV_PATH = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else Path(__file__).resolve().parent.parent / "data" / "study_B_depth_sweep.csv"
)

MODELS = ["qwen2.5-7b", "llama-3.1-8b", "mistral-small-3.2-24b", "gemma-3-27b", "qwen2.5-72b-awq"]
LABELS = ["sarcasm", "toxicity", "stance", "emotion"]
DEPTHS = range(11)


def settle_depth(answers):
    k = 10
    while k > 0 and answers[k - 1] == answers[10]:
        k -= 1
    return k


def settled_curve(rows, label):
    answers = defaultdict(dict)  # (model, comment) -> {depth: answer}
    for row in rows:
        if row["label_type"] != label:
            continue
        for model in MODELS:
            if row[model]:
                answers[(model, row["comment_id"])][int(row["depth"])] = row[model]

    settle = [settle_depth(a) for a in answers.values() if len(a) == len(DEPTHS)]
    return [sum(s <= k for s in settle) / len(settle) for k in DEPTHS]


def main():
    with open(CSV_PATH, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    curves = {label: settled_curve(rows, label) for label in LABELS}

    print("% of answers settled by depth k")
    print(f"{'label':<10}" + "".join(f"{k:>5}" for k in DEPTHS))
    for label, curve in curves.items():
        print(f"{label:<10}" + "".join(f"{100 * v:>5.0f}" for v in curve))


if __name__ == "__main__":
    main()
