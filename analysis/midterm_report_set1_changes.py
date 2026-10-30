import csv
import sys
import textwrap
from collections import Counter
from pathlib import Path

DATA_FILE = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else Path(__file__).resolve().parent.parent / "data" / "study_A_4condition.csv"
)


PANEL = ["qwen2.5-7b", "llama-3.1-8b", "mistral-small-3.2-24b", "gemma-3-27b",
         "llama-3.3-70b-fp8", "qwen2.5-72b-awq", "gpt-oss-120b",
         "claude-haiku-5.5", "gpt-6-luna"]
LABEL_TYPES = ["toxicity", "sarcasm", "stance", "emotion"]
BEFORE, AFTER = "none", "4_real"



rows = {}
set1 = set()
with open(DATA_FILE, encoding="utf-8") as f:
    for row in csv.DictReader(f):
        rows[(row["label_type"], row["condition"], row["comment_id"])] = row
        if row["human_labeled"] == "yes":
            set1.add(row["comment_id"])
all_ids = sorted({cid for (_, _, cid) in rows})
set1 = sorted(set1)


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
    """'not_toxic 7, toxic 2 (of 9)'"""
    return ", ".join(f"{label} {n}" for label, n in counts.most_common()) + \
        f"  (of {sum(counts.values())})"


def show_majority(counts):
    m = majority(counts)
    return m if m else "TIE (" + " = ".join(l for l, n in counts.most_common()
                                         if n == counts.most_common(1)[0][1]) + ")"


def model_changes(label_type, cid):
    """['qwen2.5-7b: not_toxic -> toxic', ...] for models whose answer changed."""
    before, after = rows[(label_type, BEFORE, cid)], rows[(label_type, AFTER, cid)]
    return [f"{m}: {before[m]} -> {after[m]}" for m in PANEL
            if before[m] and after[m] and before[m] != after[m]]


def print_thread(cid):
    """Print the conversation the models saw with 4 real comments: [1]-[4], then [FINAL].
    It is cut out of the model prompt, between '--- CONVERSATION ---' and '--- END ---'."""
    prompt = rows[("toxicity", AFTER, cid)]["prompt"]
    start = prompt.index("--- CONVERSATION ---") + len("--- CONVERSATION ---")
    conversation = prompt[start:prompt.index("--- END ---")].strip()
    for turn in conversation.split("\n\n["):
        turn = turn if turn.startswith("[") else "[" + turn
        header, _, body = turn.partition("\n")       # "[2] u/name:" and the comment
        print(f"          {header}")
        for paragraph in body.split("\n"):
            if paragraph.strip():
                print(textwrap.fill(paragraph.strip(), width=96,
                                    initial_indent=" " * 14, subsequent_indent=" " * 14))


def classify(label_type, ids):
    """Split comments into changed, unchanged and tied (left out)."""
    changed, unchanged, tied = [], [], []
    for cid in ids:
        mb = majority(votes(label_type, BEFORE, cid))
        ma = majority(votes(label_type, AFTER, cid))
        if mb is None or ma is None:
            tied.append(cid)
        elif mb != ma:
            changed.append(cid)
        else:
            unchanged.append(cid)
    return changed, unchanged, tied


def print_comment(label_type, cid, number):
    row = rows[(label_type, BEFORE, cid)]
    before, after = votes(label_type, BEFORE, cid), votes(label_type, AFTER, cid)
    text = " ".join(row["comment_text"].split())
    if len(text) > 110:
        text = text[:107] + "..."
    print(f"  [{number}] {cid}  r/{row['subreddit']}")
    print(f"      comment:     \"{text}\"")
    print(f"      majority:    {show_majority(before)}  ->  {show_majority(after)}")
    print(f"      no context:  {show_votes(before)}")
    print(f"      4 real:      {show_votes(after)}")
    moved = model_changes(label_type, cid)
    print(f"      models that changed ({len(moved)} of {len(PANEL)}):")
    for line in moved:
        print(f"          {line}")
    print(f"      link:        {row['reddit_url']}")
    print(f"      thread the models saw with 4 real comments (oldest first):")
    print_thread(cid)
    print()


line = "=" * 78
print(line)
print(f"Set 1: {len(set1)} comments. Panel majority with NO CONTEXT vs. with 4 REAL comments.")
print(line)
summary = []
for L in LABEL_TYPES:
    changed, unchanged, tied = classify(L, set1)
    print(f"\n{L.upper()}: {len(changed)} change, {len(unchanged)} stay the same, "
          f"{len(tied)} left out (tie)")
    print("-" * 78)
    if not changed:
        print("  (none)")
    for i, cid in enumerate(changed, 1):
        print_comment(L, cid, i)
    if tied:
        print(f"\n  Left out because of a tie in one condition ({len(tied)}):")
        for i, cid in enumerate(tied, 1):
            print_comment(L, cid, i)
    all_changed, all_unchanged, _ = classify(L, all_ids)
    summary.append((L, len(changed), len(changed) + len(unchanged),
                    len(all_changed), len(all_changed) + len(all_unchanged)))


print("\n" + line)
print("SUMMARY: comments whose majority label changes (no context -> 4 real)")
print(line)
print(f"{'label type':12}{'Set 1':>12}{'all 1,000':>16}{'expected in Set 1':>20}")
for L, n1, c1, na, ca in summary:
    print(f"{L:12}{n1:>5} / {c1:<5}{na:>7} / {ca:<6}{na / ca * c1:>14.1f}")
print("\n'Expected in Set 1' = the rate over all 1,000 comments times the number of Set 1")
print("comments compared (ties left out). Only a handful of Set 1 comments change per label")
print("type, too few to test whether people change where the models do. Set 2 adds about")
print("10 changing comments per label type (see set2_sample.py).")
