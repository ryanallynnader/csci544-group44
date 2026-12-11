import csv
import math
import random
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
STUDY_A = HERE / "data" / "studyA_final.csv"
STUDY_B = HERE / "data" / "studyB_final.csv"

PANEL = ["qwen2.5-7b", "llama-3.1-8b", "mistral-small-3.2-24b", "gemma-3-27b", "llama-3.3-70b-fp8",
         "qwen2.5-72b-awq", "gpt-oss-120b", "claude-haiku-5.5", "gpt-6-luna"]
PEOPLE = ["human_1", "human_2", "human_3", "human_4", "human_5"]
LABELS = ["toxicity", "sarcasm", "stance", "emotion"]
CONDITIONS = ["none", "parent", "4_real", "4_unrelated"]
NAMES = {"none": "none", "parent": "parent", "4_real": "4 real", "4_unrelated": "4 unrelated"}
SETS = {"Set 1 (50 random)": ["set1"], "Set 2 (40 targeted)": ["set2"], "Sets 1 + 2 (all 90)": ["set1", "set2"]}
SEED, N_RESAMPLES = 544, 1000
CHOICES = sorted(["toxic", "not_toxic", "sarcastic", "not_sarcastic", "agree", "disagree", "neutral",
                  "not_applicable", "joy", "anger", "sadness", "fear", "surprise", "disgust"])
NUMBER = {c: i for i, c in enumerate(CHOICES)}


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load_a(raters, human_set=None, path=STUDY_A):
    answers = {(L, C): {} for L in LABELS for C in CONDITIONS}
    for r in read(path):
        if human_set is None or r["human_set"] in human_set:
            answers[(r["label_type"], r["condition"])][r["comment_id"]] = [r[x] for x in raters]
    return answers


def load_b(raters, path=STUDY_B):
    answers = {(L, k): {} for L in LABELS for k in range(11)}
    for r in read(path):
        answers[(r["label_type"], int(r["depth"]))][r["comment_id"]] = [r[x] for x in raters]
    return answers


def majority(votes):
    counts = Counter(v for v in votes if v).most_common()
    if not counts or (len(counts) > 1 and counts[0][1] == counts[1][1]):
        return None
    return counts[0][0]


def coincidences(votes):
    out = np.zeros((len(CHOICES), len(CHOICES)))
    counts = Counter(v for v in votes if v)
    m = sum(counts.values())
    if m >= 2:
        for a in counts:
            for b in counts:
                out[NUMBER[a], NUMBER[b]] = counts[a] * (counts[b] - (a == b)) / (m - 1)
    return out


def alpha_of(table):
    n = table.sum()
    if n < 2:
        return math.nan
    totals = table.sum(axis=0)
    observed = (n - np.trace(table)) / n
    expected = (n * n - (totals ** 2).sum()) / (n * (n - 1))
    return 1 - observed / expected if expected > 1e-12 else math.nan


def alpha(answers):
    return alpha_of(sum(coincidences(v) for v in answers.values()))


def interval(now, before, rng=None):
    rng = rng or random.Random(SEED)
    ids = sorted(now)
    a = np.array([coincidences(now[c]) for c in ids])
    b = np.array([coincidences(before[c]) for c in ids])
    diffs = []
    for _ in range(N_RESAMPLES):
        pick = [rng.randrange(len(ids)) for _ in ids]
        times = np.bincount(pick, minlength=len(ids))
        diffs.append(alpha_of(np.tensordot(times, a, 1)) - alpha_of(np.tensordot(times, b, 1)))
    diffs = sorted(d for d in diffs if not math.isnan(d))
    n = len(diffs)
    return (diffs[int(0.025 * n)], diffs[int(0.975 * n) - 1]) if n else (math.nan, math.nan)


def label_change(now, before):
    pairs = [(x, y) for c in now for x, y in zip(now[c], before[c]) if x and y]
    return 100 * sum(x != y for x, y in pairs) / len(pairs)


def majority_change(now, before):
    pairs = [(majority(now[c]), majority(before[c])) for c in now]
    pairs = [(x, y) for x, y in pairs if x and y]
    return 100 * sum(x != y for x, y in pairs) / len(pairs)


def match(pairs):
    pairs = [(x, y) for x, y in pairs if x and y]
    return 100 * sum(x == y for x, y in pairs) / len(pairs) if pairs else math.nan


# ---- printing ----
def dec(x):                       # .523
    return "--" if math.isnan(x) else (f"{x:.3f}".replace("0.", ".", 1) if abs(x) < 1 else f"{x:.3f}")


def pct(x):                       # 10.1
    return "--" if math.isnan(x) else f"{x:.1f}"


def signed(x):                    # +.021
    return ("+" if x >= 0 else "-") + dec(abs(x))


def change(now, before, ci):      # +.021 [-.007, +.050], marked * when the interval excludes zero
    d = alpha(now) - alpha(before)
    if math.isnan(d) or math.isnan(ci[0]):
        return "--"
    text = f"{signed(d)} [{signed(ci[0])}, {signed(ci[1])}]"
    return f"{text} *" if ci[0] > 0 or ci[1] < 0 else text


def table(title, header, rows):
    rows = [[str(x) for x in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(header)]
    line = "  ".join("-" * w for w in widths)
    print(f"\n{title}\n{line}")
    print("  ".join(h.ljust(w) for h, w in zip(header, widths)))
    print(line)
    for r in rows:
        print("  ".join(x.ljust(w) for x, w in zip(r, widths)))
    print(line)
