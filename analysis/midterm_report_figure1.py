import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

DATA_FILE = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else Path(__file__).resolve().parent.parent / "data" / "study_B_depth_sweep.csv"
)


PANEL = ["qwen2.5-7b", "llama-3.1-8b", "mistral-small-3.2-24b", "gemma-3-27b",
         "qwen2.5-72b-awq", "gpt-oss-120b", "claude-haiku-5.5", "gpt-6-luna"]
LABEL_TYPES = ["stance", "toxicity", "emotion", "sarcasm"]
DEPTHS = range(11)



answers = defaultdict(lambda: defaultdict(dict))
with open(DATA_FILE, encoding="utf-8") as f:
    for row in csv.DictReader(f):
        answers[row["label_type"]][int(row["depth"])][row["comment_id"]] = \
            [row[m] for m in PANEL]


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
    """Krippendorff's alpha (nominal) from per-comment coincidences."""
    total = Counter()
    for c in per_comment:
        total.update(c)
    n = sum(total.values())
    per_label = defaultdict(float)
    for (a, _), v in total.items():
        per_label[a] += v
    observed = sum(v for (a, b), v in total.items() if a != b) / n
    expected = sum(per_label[a] * per_label[b]
                   for a in per_label for b in per_label if a != b) / (n * (n - 1))
    return 1 - observed / expected


def agreement_by_k(label_type):
    """Panel alpha at each k."""
    return [alpha(coincidences(v) for v in answers[label_type][k].values())
            for k in DEPTHS]


def final_by_k(label_type):
    """Share of answers (model x comment) that no longer change from k onward."""
    history = defaultdict(dict)
    for k in DEPTHS:
        for cid, votes in answers[label_type][k].items():
            for model, answer in zip(PANEL, votes):
                if answer:
                    history[(model, cid)][k] = answer
    settle_at = []
    for h in history.values():
        if len(h) != len(DEPTHS):
            continue
        k = 10
        while k > 0 and h[k - 1] == h[10]:
            k -= 1
        settle_at.append(k)
    return [100 * sum(s <= k for s in settle_at) / len(settle_at) for k in DEPTHS]


agreement = {L: agreement_by_k(L) for L in LABEL_TYPES}
final = {L: final_by_k(L) for L in LABEL_TYPES}

print("Figure 1. Study B, eight models, 1,000 comments")
print(f"{'k':>22}" + "".join(f"{k:>6}" for k in DEPTHS))
print("(a) Agreement (alpha)")
for L in LABEL_TYPES:
    print(f"    {L:18}" + "".join(f"{x:>6.2f}" for x in agreement[L]))
print("(b) Answers already final (%)")
for L in LABEL_TYPES:
    print(f"    {L:18}" + "".join(f"{x:>6.0f}" for x in final[L]))