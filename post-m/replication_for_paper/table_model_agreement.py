import random

from common import *

answers = load_a(PANEL)

rng, cis = random.Random(SEED), {}
for L in LABELS:
    for now, before in [("parent", "none"), ("4_real", "none"), ("4_unrelated", "none"),
                        ("4_real", "4_unrelated"), ("4_real", "parent")]:
        cis[(L, now, before)] = interval(answers[(L, now)], answers[(L, before)], rng)
rows = []
for L in LABELS:
    for C in CONDITIONS:
        now, before = answers[(L, C)], answers[(L, "none")]
        mark = "+" if L == "stance" and C in ("none", "4_unrelated") else ""
        row = [L.capitalize() if C == "none" else "", NAMES[C] + mark]
        if C == "none":
            row += ["--", "--", dec(alpha(now)), "--"]
        else:
            row += [pct(label_change(now, before)), pct(majority_change(now, before)), dec(alpha(now)),
                    change(now, before, cis[(L, C, "none")])]
        rows.append(row)
table("Model agreement across contexts (Study A, 9 models, 1,000 comments)",
      ["Label", "Context", "Label change (%)", "Majority change (%)", "alpha", "Change from none [95% CI]"], rows)
print("+ Without the parent, models must infer the stance referent; unrelated context replaces that referent.")
