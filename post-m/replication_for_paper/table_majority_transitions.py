from collections import Counter

from common import *

rows_a = read(STUDY_A)
people, ai = load_a(PEOPLE, ["set1", "set2"]), load_a(PANEL, ["set1", "set2"])
which = {r["comment_id"]: r["human_set"] for r in rows_a if r["human_set"]}
picked = {(r["comment_id"], r["set2_picked_for"]) for r in rows_a if r["set2_picked_for"]}


def words(x):
    return x.replace("_", " ")


def describe(before, after):
    if before is None or after is None:
        return "tie"
    return f"{words(before)} both times" if before == after else f"{words(before)} -> {words(after)}"


changes = []
for cid, s in sorted(which.items()):
    for L in LABELS:
        if s == "set2" and (cid, L) not in picked:
            continue
        before, after = (L, "parent" if L == "stance" else "none"), (L, "4_real")
        ai_b, ai_a = majority(ai[before][cid]), majority(ai[after][cid])
        if ai_b is None or ai_a is None or ai_b == ai_a:
            continue
        h_b, h_a = majority(people[before][cid]), majority(people[after][cid])
        changes.append({"set": s, "label": L, "ai": (ai_b, ai_a), "did": describe(h_b, h_a), "same": (h_b, h_a) == (ai_b, ai_a)})

for name, sets in (("Sets 1 + 2 (all 90)", ["set1", "set2"]), ("Set 1 (50 random)", ["set1"]), ("Set 2 (40 targeted)", ["set2"])):
    mine_all = [c for c in changes if c["set"] in sets]
    rows = []
    for L in LABELS:
        mine = [c for c in mine_all if c["label"] == L]
        if not mine:
            rows.append([L.capitalize(), "(no AI change)", 0, "", "--"])
            continue
        groups = sorted(Counter(c["ai"] for c in mine).items(), key=lambda x: (-x[1], x[0]))
        for i, ((b, a), n) in enumerate(groups):
            g = [c for c in mine if c["ai"] == (b, a)]
            did, target = Counter(c["did"] for c in g), describe(b, a)
            order = sorted(did, key=lambda x: (x != target, x == "tie", -did[x], x))
            cell = "; ".join(f"[{x} ({did[x]})]" if x == target else f"{x} ({did[x]})" for x in order)
            rows.append([L.capitalize() if i == 0 else "", f"{words(b)} -> {words(a)}", n, cell, f"{sum(c['same'] for c in g)} of {n}"])
        rows.append(["", "Total", len(mine), "", f"{sum(c['same'] for c in mine)} of {len(mine)}"])
    table(f"Do human majorities make the same change as AI? {name}",
          ["Label", "AI majority before -> after", "Comments", "People's majority before -> after", "Same change"], rows)
    n, same = len(mine_all), sum(c["same"] for c in mine_all)
    print(f"All labels: {same} of {n} = {100 * same / n:.0f}%   ([brackets] = the same change as the AI)")
