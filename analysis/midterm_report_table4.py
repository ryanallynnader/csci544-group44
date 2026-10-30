import csv
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

DATA_FILE = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else Path(__file__).resolve().parent.parent / "data" / "study_A_4condition.csv"
)


# the nine-model panel
PANEL = ["qwen2.5-7b", "llama-3.1-8b", "mistral-small-3.2-24b", "gemma-3-27b",
         "llama-3.3-70b-fp8", "qwen2.5-72b-awq", "gpt-oss-120b",
         "claude-haiku-5.5", "gpt-6-luna"]

LABEL_TYPES = ["toxicity", "sarcasm", "stance", "emotion"]
CONDITIONS = ["none", "parent", "4_real", "4_unrelated"]
CONDITION_NAMES = {"none": "none", "parent": "parent",
                   "4_real": "4 real", "4_unrelated": "4 unrelated"}

SEED = 544
N_RESAMPLES = 1000


answers = defaultdict(dict)
with open(DATA_FILE, encoding="utf-8") as f:
    for row in csv.DictReader(f):
        answers[(row["label_type"], row["condition"])][row["comment_id"]] = \
            [row[m] for m in PANEL]

comment_ids = sorted(answers[("toxicity", "none")])

def majority(votes):
    """Most common answer, or None if there is a tie for first place."""
    counts = Counter(v for v in votes if v).most_common()
    if len(counts) > 1 and counts[0][1] == counts[1][1]:
        return None
    return counts[0][0]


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


def label_change(label_type, condition):
    """Share of model answers that differ from the same model's no-context answer."""
    changed = total = 0
    for cid in comment_ids:
        now = answers[(label_type, condition)][cid]
        before = answers[(label_type, "none")][cid]
        for a, b in zip(now, before):
            if a and b:
                total += 1
                changed += a != b
    return changed / total


def majority_change(label_type, condition):
    """Share of comments whose panel majority differs from no context (ties left out)."""
    changed = total = 0
    for cid in comment_ids:
        now = majority(answers[(label_type, condition)][cid])
        before = majority(answers[(label_type, "none")][cid])
        if now and before:
            total += 1
            changed += now != before
    return changed / total


# compute



coinc = {(L, C): {cid: coincidences(answers[(L, C)][cid]) for cid in comment_ids}
         for L in LABEL_TYPES for C in CONDITIONS}
agreement = {key: alpha(per_comment.values()) for key, per_comment in coinc.items()}

COMPARISONS = [("parent", "none"), ("4_real", "none"), ("4_unrelated", "none"),
               ("4_real", "4_unrelated"), ("4_real", "parent")]
rng = random.Random(SEED)
interval = {}
for L in LABEL_TYPES:
    for c1, c2 in COMPARISONS:
        diffs = []
        for _ in range(N_RESAMPLES):
            sample = [comment_ids[rng.randrange(len(comment_ids))] for _ in comment_ids]
            diffs.append(alpha(coinc[(L, c1)][c] for c in sample)
                         - alpha(coinc[(L, c2)][c] for c in sample))
        diffs.sort()
        interval[(L, c1, c2)] = (diffs[int(0.025 * N_RESAMPLES)],
                                 diffs[int(0.975 * N_RESAMPLES) - 1])





# print


def signed(x):
    """+.021 / -.013, the way the paper writes them."""
    return ("+" if x >= 0 else "-") + f"{abs(x):.3f}".lstrip("0")


header = (f"{'Label':10}{'Context':13}{'Label change (%)':>18}{'Majority change (%)':>21}"
          f"{'Agreement (a)':>15}   Change from none [95% CI]")
print("Table 4. Study A, nine-model panel, 1,000 comments per cell")
print(header)
print("-" * len(header))
for L in LABEL_TYPES:
    for C in CONDITIONS:
        name = L.capitalize() if C == "none" else ""
        a = f"{agreement[(L, C)]:.3f}".lstrip("0")
        if C == "none":
            change = majority_ch = delta = "--"
        else:
            change = f"{100 * label_change(L, C):.1f}"
            majority_ch = f"{100 * majority_change(L, C):.1f}"
            lo, hi = interval[(L, C, "none")]
            star = " *" if lo > 0 or hi < 0 else ""
            delta = (f"{signed(agreement[(L, C)] - agreement[(L, 'none')])} "
                     f"[{signed(lo)}, {signed(hi)}]{star}")
        print(f"{name:10}{CONDITION_NAMES[C]:13}{change:>18}{majority_ch:>21}{a:>15}   {delta}")
    print("-" * len(header))
print("* = the 95% interval excludes zero (bold in the paper).")
print("Stance with no context is a guess, and stance with unrelated context asks a")
print("different question, so those two stance cells are shown for completeness only.")
