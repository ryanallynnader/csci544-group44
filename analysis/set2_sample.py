import csv
import hashlib
import random
import sys
import textwrap
from collections import Counter
from pathlib import Path

REPORT = Path(__file__).resolve().parent.parent

DATA_FILE = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else Path(__file__).resolve().parent.parent / "data" / "study_A_4condition.csv"
)


OUT_DIR = REPORT / "set2_output"

PANEL = ["qwen2.5-7b", "llama-3.1-8b", "mistral-small-3.2-24b", "gemma-3-27b",
         "llama-3.3-70b-fp8", "qwen2.5-72b-awq", "gpt-oss-120b",
         "claude-haiku-5.5", "gpt-6-luna"]
LABEL_TYPES = ["toxicity", "sarcasm", "stance", "emotion"]

COMPARE = {"toxicity": ("none", "4_real"),
           "sarcasm":  ("none", "4_real"),
           "stance":   ("parent", "4_real"),
           "emotion":  ("none", "4_real")}

CONDITION_LABEL = {"none": "no context", "parent": "parent", "4_real": "4 real"}

PER_LABEL_TYPE = 10
RATERS = [f"set2-member{i}" for i in range(1, 6)]
MIN_GAP = 25
SEED = "544"

SITE_CONDITIONS = ["none", "parent", "ancestors", "foreign"]
CSV_CONDITION = {"none": "none", "parent": "parent",
                 "ancestors": "4_real", "foreign": "4_unrelated"}
SHEET_TASKS = ["toxicity", "sarcasm", "stance", "emotion"]


rows = {}
set1 = set()
with open(DATA_FILE, encoding="utf-8") as f:
    for row in csv.DictReader(f):
        rows[(row["label_type"], row["condition"], row["comment_id"])] = row
        if row["human_labeled"] == "yes":
            set1.add(row["comment_id"])
all_ids = sorted({cid for (_, _, cid) in rows})


def stable_hash(*parts):
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()


def votes(label_type, condition, cid):
    row = rows[(label_type, condition, cid)]
    return Counter(row[m] for m in PANEL if row[m])


def majority(counts):
    """Most common answer, or None if there is a tie for first place."""
    top = counts.most_common()
    if len(top) > 1 and top[0][1] == top[1][1]:
        return None
    return top[0][0]


def show_votes(counts):
    return ", ".join(f"{label} {n}" for label, n in counts.most_common())


def before_after(label_type, cid):
    """Vote counts in the two compared conditions for this label type."""
    before, after = COMPARE[label_type]
    return votes(label_type, before, cid), votes(label_type, after, cid)


def majority_changes(label_type, cid):
    before, after = before_after(label_type, cid)
    mb, ma = majority(before), majority(after)
    return mb is not None and ma is not None and mb != ma


def conversation(cid, condition):
    """The conversation text shown to raters, cut out of the model prompt (as in sample.py)."""
    prompt = rows[("toxicity", condition, cid)]["prompt"]
    start = prompt.index("--- CONVERSATION ---") + len("--- CONVERSATION ---")
    return prompt[start:prompt.index("--- END ---")].strip()


def print_thread(cid):
    """Print the 4 real earlier comments [1]-[4], oldest first, then the [FINAL] comment."""
    for turn in conversation(cid, "4_real").split("\n\n["):
        turn = turn if turn.startswith("[") else "[" + turn
        header, _, body = turn.partition("\n")       # "[2] u/name:" and the comment
        print(f"          {header}")
        for paragraph in body.split("\n"):
            if paragraph.strip():
                print(textwrap.fill(paragraph.strip(), width=96,
                                    initial_indent=" " * 14, subsequent_indent=" " * 14))



order = sorted((cid for cid in all_ids if cid not in set1),
               key=lambda cid: stable_hash("set2", SEED, cid))
picked = []                     # (label_type, comment_id)
taken = set()
for L in LABEL_TYPES:
    eligible = [cid for cid in order if cid not in taken and majority_changes(L, cid)]
    if len(eligible) < PER_LABEL_TYPE:
        raise SystemExit(f"only {len(eligible)} eligible comments for {L}")
    for cid in eligible[:PER_LABEL_TYPE]:
        picked.append((L, cid))
        taken.add(cid)

line = "=" * 78
print(line)
print(f"Set 2: {len(picked)} comments, {PER_LABEL_TYPE} per label type, from Study A (not in Set 1).")
print("Each was picked because its panel majority changes when the 4 real comments are shown")
print("(stance: from PARENT to 4 REAL; the others: from NO CONTEXT to 4 REAL).")
print(line)
for L in LABEL_TYPES:
    b_name, a_name = (CONDITION_LABEL[c] for c in COMPARE[L])
    pool = sum(majority_changes(L, cid) for cid in all_ids if cid not in set1)
    print(f"\n{L.upper()}  {b_name} -> {a_name}  (picked {PER_LABEL_TYPE} of {pool} eligible comments)")
    print("-" * 78)
    for i, cid in enumerate([c for lt, c in picked if lt == L], 1):
        row = rows[(L, "none", cid)]
        before, after = before_after(L, cid)
        text = " ".join(row["comment_text"].split())
        if len(text) > 110:
            text = text[:107] + "..."
        also = [o for o in LABEL_TYPES if o != L and majority_changes(o, cid)]
        print(f"  [{i}] {cid}  r/{row['subreddit']}")
        print(f"      comment_id:  {cid}   (find it: study_a[study_a.comment_id == \"{cid}\"])")
        print(f"      comment:     \"{text}\"")
        print(f"      majority:    {majority(before)}  ->  {majority(after)}")
        print(f"      {b_name + ':':13}{show_votes(before)}")
        print(f"      {a_name + ':':13}{show_votes(after)}")
        if also:
            print(f"      also changes for: {', '.join(also)}")
        print(f"      link:        {row['reddit_url']}")
        print(f"      full thread (4 parents, oldest first, then the comment):")
        print_thread(cid)
        print()


def session_order(rng, n, previous):
    """A shuffled order of comments 0..n-1 that keeps each comment at least MIN_GAP
    screens after where it was in the previous session.
    previous[i] = position (1..n) of comment i in the previous session, or None."""
    if previous is None:
        items = list(range(n))
        rng.shuffle(items)
        return items
    left, result = set(range(n)), []
    for p in range(1, n + 1):
        allowed = sorted(i for i in left if (n - previous[i]) + p >= MIN_GAP)
        choice = rng.choice(allowed)
        result.append(choice)
        left.remove(choice)
    return result


comment_ids = sorted(cid for _, cid in picked)
n = len(comment_ids)
sheets, key_rows = {}, []
for r, rater in enumerate(RATERS):
    screens, previous = [], None
    for s in range(len(SITE_CONDITIONS)):
        rng = random.Random(stable_hash("set2-order", SEED, r, s))
        items = session_order(rng, n, previous)
        previous = {i: pos for pos, i in enumerate(items, 1)}
        for position, i in enumerate(items, 1):
            cid = comment_ids[i]
            condition = SITE_CONDITIONS[(i + r + s) % len(SITE_CONDITIONS)]
            screen_id = "s2" + stable_hash("set2-screen", SEED, r, cid, condition)[:8]
            screens.append({"rater": rater, "session": s + 1, "order": s * n + position,
                            "screen_id": screen_id,
                            "conversation": conversation(cid, CSV_CONDITION[condition]),
                            **{t: "" for t in SHEET_TASKS}})
            key_rows.append({"screen_id": screen_id, "rater": rater, "rater_index": r + 1,
                             "session": s + 1, "order": s * n + position,
                             "item_id": f"d4-{cid}", "context_level": condition,
                             "first_view": s == 0})
    sheets[rater] = screens

for rater, screens in sheets.items():
    seen = {}
    for k in (k for k in key_rows if k["rater"] == rater):
        seen.setdefault(k["item_id"], []).append((k["order"], k["context_level"]))
    for item, views in seen.items():
        assert sorted(c for _, c in views) == sorted(SITE_CONDITIONS), (rater, item)
        orders = sorted(o for o, _ in views)
        assert all(b - a >= MIN_GAP for a, b in zip(orders, orders[1:])), (rater, item)


(OUT_DIR / "sheets").mkdir(parents=True, exist_ok=True)
with open(OUT_DIR / "set2_comments.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["comment_id", "picked_for", "compared", "subreddit", "majority_before",
                "majority_after", "votes_before", "votes_after", "comment_text", "reddit_url"])
    for L, cid in picked:
        row = rows[(L, "none", cid)]
        before, after = before_after(L, cid)
        compared = " -> ".join(CONDITION_LABEL[c] for c in COMPARE[L])
        w.writerow([cid, L, compared, row["subreddit"], majority(before), majority(after),
                    show_votes(before), show_votes(after), row["comment_text"], row["reddit_url"]])
for rater, screens in sheets.items():
    with open(OUT_DIR / "sheets" / f"{rater}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["rater", "session", "order", "screen_id",
                                          "conversation"] + SHEET_TASKS)
        w.writeheader()
        w.writerows(screens)
with open(OUT_DIR / "key.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(key_rows[0]))
    w.writeheader()
    w.writerows(key_rows)

print("\n" + line)
print(f"Wrote {OUT_DIR}")
print(f"  set2_comments.csv    {len(picked)} comments")
print(f"  sheets/              {len(RATERS)} raters x {n * 4} screens "
      f"(4 sessions of {n}; set SCREENS_PER_SESSION to {n} on the Set 2 site)")
print(f"  key.csv              screen -> comment and condition (keep private)")
print(f"Checked: every rater sees every comment in all 4 conditions, "
      f">= {MIN_GAP} screens apart.")
