import csv
from collections import Counter

from common import PEOPLE, STUDY_A, majority, read

rows = read(STUDY_A)
gold = {}
for r in rows:
    if r["human_set"] and r["condition"] == "4_real":
        gold[(r["comment_id"], r["label_type"])] = majority([r[p] for p in PEOPLE]) or ""

fields = [f for f in rows[0] if f != "gold_label"]
fields.insert(fields.index("human_5") + 1, "gold_label")
for r in rows:
    r["gold_label"] = gold.get((r["comment_id"], r["label_type"]), "")

with open(STUDY_A, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)

which = {r["comment_id"]: r["human_set"] for r in rows if r["human_set"]}
print("gold labels written (comment and label pairs with a unique majority):")
for s in ("set1", "set2"):
    have = Counter(L for (c, L), g in gold.items() if g and which[c] == s)
    print(f"  {s}: " + ", ".join(f"{L} {have[L]}" for L in ("toxicity", "sarcasm", "stance", "emotion")))
print(f"  ties left blank: {sum(1 for g in gold.values() if not g)} of {len(gold)}")
