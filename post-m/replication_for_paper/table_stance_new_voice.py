import re
from collections import Counter

from common import *

answers = load_a(PANEL)
author = re.compile(r"^\[(\d+|FINAL)\] u/([^:\n]+):", re.M)
group = {}
for r in read(STUDY_A):
    if r["label_type"] == "stance" and r["condition"] == "4_real":
        found = author.findall(r["prompt"])
        final = [u for k, u in found if k == "FINAL"][0]
        earlier = [u for k, u in found if k != "FINAL"][:-1]
        group[r["comment_id"]] = "returning author" if final in earlier else "new voice"

rows = []
for g in ("returning author", "new voice"):
    ids = [c for c in group if group[c] == g]
    part = {C: {c: answers[("stance", C)][c] for c in ids} for C in CONDITIONS}
    rows.append([g, len(ids), dec(alpha(part["none"])), dec(alpha(part["parent"])), dec(alpha(part["4_real"])),
                 pct(label_change(part["4_real"], part["parent"])),
                 change(part["4_real"], part["parent"], interval(part["4_real"], part["parent"]))])
table("Model stance agreement by who wrote the final comment (Study A)",
      ["Final comment author", "Comments", "alpha none", "alpha parent", "alpha 4 real",
       "Label change parent -> 4 real (%)", "4 real minus parent [95% CI]"], rows)

rows = []
for C in CONDITIONS:
    cnt = Counter(v for votes in answers[("stance", C)].values() for v in votes if v)
    n = sum(cnt.values())
    rows.append([NAMES[C]] + [pct(100 * cnt[x] / n) for x in ("agree", "disagree", "neutral")])
table("Share of model stance answers in each context (%)", ["Context", "agree", "disagree", "neutral"], rows)
