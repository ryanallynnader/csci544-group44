from collections import Counter

from common import *

a, b = read(STUDY_A), read(STUDY_B)
a_comments = {r["comment_id"] for r in a}
b_comments = {r["comment_id"] for r in b}
print(f"Study A: {len(a_comments)} comments x {len(CONDITIONS)} contexts x {len(LABELS)} label types = {len(a)} rows")
print(f"Study B: {len(b_comments)} comments x 11 depths x {len(LABELS)} label types = {len(b)} rows")
print(f"Comments shared by the two studies: {len(a_comments & b_comments)}")
print(f"Subreddits: {len({r['subreddit'] for r in a} | {r['subreddit'] for r in b})}")

ai_a = sum(1 for r in a for m in PANEL if r[m])
ai_b = sum(1 for r in b for m in PANEL if r[m])
print(f"\nAI answers, Study A: {ai_a:,} (expected 1,000 x 4 x 4 x 9 = 144,000)")
print(f"AI answers, Study B: {ai_b:,} (expected 1,000 x 11 x 4 x 9 = 396,000)")

sets = Counter(r["human_set"] for r in a if r["human_set"])
for s, n in sorted(sets.items()):
    comments = len({r["comment_id"] for r in a if r["human_set"] == s})
    people = [p for p in PEOPLE if any(r[p] for r in a if r["human_set"] == s)]
    answers = sum(1 for r in a if r["human_set"] == s for p in PEOPLE if r[p])
    print(f"Human {s}: {comments} comments x 4 contexts x 4 label types x {len(people)} people = {answers:,} answers "
          f"({', '.join(people)})")
human = sum(1 for r in a for p in PEOPLE if r[p])
print(f"\nAll human answers: {human:,} (includes N/A on stance)")
print(f"All answers: {ai_a + ai_b + human:,}")
print(f"Human comments as a share of Study A: {len({r['comment_id'] for r in a if r['human_set']}) / len(a_comments):.0%}")
