import csv
import sys
import textwrap
from collections import Counter
from pathlib import Path

REPORT = Path(__file__).resolve().parent.parent
DEFAULT_ROOT = REPORT / "code_and_data" / "csci544-group44"
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_ROOT
DATA_FILE = ROOT / "data" / "study_A_4condition.csv"

PANEL = ["qwen2.5-7b", "llama-3.1-8b", "mistral-small-3.2-24b", "gemma-3-27b",
         "llama-3.3-70b-fp8", "qwen2.5-72b-awq", "gpt-oss-120b",
         "claude-haiku-5.5", "gpt-6-luna"]
LABEL_TYPES = ["toxicity", "sarcasm", "stance", "emotion"]
COMPARE = {"toxicity": ("none", "4_real"),
           "sarcasm":  ("none", "4_real"),
           "stance":   ("parent", "4_real"),
           "emotion":  ("none", "4_real")}
CONDITION_LABEL = {"none": "no context", "parent": "parent", "4_real": "4 real"}

rows = {}
set1 = set()
with open(DATA_FILE, encoding="utf-8") as f:
    for row in csv.DictReader(f):
        rows[(row["label_type"], row["condition"], row["comment_id"])] = row
        if row["human_labeled"] == "yes":
            set1.add(row["comment_id"])

def votes(label_type, condition, cid):
    row = rows[(label_type, condition, cid)]
    return Counter(row[m] for m in PANEL if row[m])


def majority(counts):
    """Most common answer, or None if there is a tie for first place."""
    top = counts.most_common()
    if len(top) > 1 and top[0][1] == top[1][1]:
        return None
    return top[0][0]


def show_majority(counts):
    m = majority(counts)
    return m if m else "TIE"


def show_votes(counts):
    return ", ".join(f"{label} {n}" for label, n in counts.most_common())


def conversation(cid, condition):
    """The conversation text, cut out of the model prompt."""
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

line = "=" * 78
print(line)
print(f"Set 1: {len(set1)} comments (the random draw people are labeling now), from Study A.")
print("For each label type: nine-model majority before -> after")
print("(stance: from PARENT to 4 REAL; the others: from NO CONTEXT to 4 REAL).")
print("* marks a label type whose majority changes; TIE means two answers tied.")
print(line)

changes = Counter()
for i, cid in enumerate(sorted(set1), 1):
    row = rows[("toxicity", "none", cid)]
    text = " ".join(row["comment_text"].split())
    if len(text) > 110:
        text = text[:107] + "..."
    changed = {}
    for L in LABEL_TYPES:
        mb = majority(votes(L, COMPARE[L][0], cid))
        ma = majority(votes(L, COMPARE[L][1], cid))
        changed[L] = mb is not None and ma is not None and mb != ma
        changes[L] += changed[L]
    marks = "  ".join(f"*{L}" for L in LABEL_TYPES if changed[L])

    print(f"\n  ---------- comment {i} of {len(set1)} ----------")
    print(f"  [{i}] {cid}  r/{row['subreddit']}" + (f"     changes: {marks}" if marks else ""))
    print(f"      comment_id:  {cid}")
    print(f"      comment:     \"{text}\"")
    for L in LABEL_TYPES:
        before_c, after_c = COMPARE[L]
        before, after = votes(L, before_c, cid), votes(L, after_c, cid)
        names = f"{CONDITION_LABEL[before_c]} -> {CONDITION_LABEL[after_c]}"
        star = "*" if changed[L] else " "
        print(f"    {star} {L + ':':10} {show_majority(before)}  ->  {show_majority(after)}")
        print(f"      {'':10} {names}:  {show_votes(before)}  |  {show_votes(after)}")
    print(f"      link:        {row['reddit_url']}")
    print(f"      full thread (4 parents, oldest first, then the comment):")
    print_thread(cid)

print("\n" + line)
print("Comments whose majority changes, per label type:")
for L in LABEL_TYPES:
    print(f"  {L:10} {changes[L]} of {len(set1)}")
print(line)