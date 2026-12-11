import math
import random

from common import *

rows_a = read(STUDY_A)
gold = {(r["comment_id"], r["label_type"]): r["gold_label"] for r in rows_a if r["gold_label"]}


def scored(answers, L, C):
    out = {}
    for c, votes in answers[(L, C)].items():
        g = gold.get((c, L))
        if g:
            given = [v for v in votes if v]
            out[c] = (sum(v == g for v in given), len(given))
    return out


def ci(now, before):
    rng, ids = random.Random(SEED), sorted(now)
    diffs = []
    for _ in range(N_RESAMPLES):
        pick = [ids[rng.randrange(len(ids))] for _ in ids]
        a = sum(now[c][0] for c in pick) / sum(now[c][1] for c in pick)
        b = sum(before[c][0] for c in pick) / sum(before[c][1] for c in pick)
        diffs.append(100 * (a - b))
    diffs.sort()
    return diffs[int(0.025 * len(diffs))], diffs[int(0.975 * len(diffs)) - 1]


for name, sets in (("Set 1 (50 random)", ["set1"]), ("Sets 1 + 2 (all 90)", ["set1", "set2"])):
    ai = load_a(PANEL, sets)
    rows = []
    for L in LABELS:
        base = scored(ai, L, "none")
        for C in CONDITIONS:
            now = scored(ai, L, C)
            acc = 100 * sum(m for m, n in now.values()) / sum(n for m, n in now.values())
            maj = match((majority(ai[(L, C)][c]), gold.get((c, L))) for c in ai[(L, C)])
            mark = "+" if L == "stance" and C in ("none", "4_unrelated") else ""
            row = [L.capitalize() if C == "none" else "", NAMES[C] + mark, len(now), pct(acc), pct(maj)]
            if C == "none":
                row.append("--")
            else:
                d = acc - 100 * sum(m for m, n in base.values()) / sum(n for m, n in base.values())
                lo, hi = ci(now, base)
                row.append(f"{d:+.1f} [{lo:+.1f}, {hi:+.1f}]" + (" *" if lo > 0 or hi < 0 else ""))
            rows.append(row)
    table(f"AI answers that match the gold label: {name}",
          ["Label", "Context", "Comments with gold", "Model answers = gold (%)", "AI majority = gold (%)",
           "Change from none, points [95% CI]"], rows)
print("+ Without the parent, models must infer the stance referent; unrelated context replaces that referent.")
print("Gold comes from people who saw four real comments, so the 4 real row is the closest match to the gold setting.")
