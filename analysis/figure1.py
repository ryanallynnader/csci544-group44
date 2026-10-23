import csv
import random
import sys
from collections import Counter
from pathlib import Path

CSV_PATH = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else Path(__file__).resolve().parent.parent / "data" / "study_A_4condition.csv"
)

PANEL = ["qwen2.5-7b", "llama-3.1-8b", "mistral-small-3.2-24b", "gemma-3-27b", "llama-3.3-70b-fp8", "qwen2.5-72b-awq", "claude-haiku-5.5", "gpt-6-luna"]
LABELS = ["toxicity", "stance", "sarcasm", "emotion"]

CONDITION_CODE = {"none": "C0", "parent": "parent", "4_real": "C4", "4_unrelated": "foreign"}


def answer(row, column):
    if row["label_type"] == "stance" and row["condition"] == "none":
        return "not_applicable"
    return row[column]


def majority_vote(row, models):
    answers = [answer(row, m) for m in models if answer(row, m)]
    counts = Counter(answers)
    top = max(counts.values())
    tied = sorted(a for a, c in counts.items() if c == top)
    if len(tied) == 1:
        return tied[0]
    seed = f"{row['comment_id']}|{CONDITION_CODE[row['condition']]}|{row['label_type']}"
    return random.Random(seed).choice(tied)


def is_used(row, label):
    return row["label_type"] == label and not (label == "stance" and row["condition"] == "none")


def panel_vs_human(rows, label):
    screens = [r for r in rows if is_used(r, label) and r["human_labeled"] == "yes" and r["human"]]
    matches = sum(majority_vote(r, PANEL) == answer(r, "human") for r in screens)
    return matches, len(screens)


def each_llm_vs_panel(rows, label):
    screens = [r for r in rows if is_used(r, label)]
    scores = []
    for model in PANEL:
        others = [m for m in PANEL if m != model]
        answered = [r for r in screens if answer(r, model)]
        matches = sum(answer(r, model) == majority_vote(r, others) for r in answered)
        scores.append(matches / len(answered))
    return sum(scores) / len(scores)


def main():
    with open(CSV_PATH, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    print(f"{'label':<10} {'panel vs human':>20} {'each LLM vs panel':>19}")
    for label in LABELS:
        matches, total = panel_vs_human(rows, label)
        llm_score = each_llm_vs_panel(rows, label)
        human_text = f"{100 * matches / total:.0f}% ({matches}/{total})"
        print(f"{label:<10} {human_text:>20} {100 * llm_score:>18.0f}%")


if __name__ == "__main__":
    main()
