from shared_tables import *

for name in ("Sets 1 + 2 (all 90)", "Set 2 (40 targeted)"):
    table(f"Human-AI comparison: {name}", HUMAN_AI_HEADER, human_ai_rows(SETS[name]))
print("+ Human stance without context is N/A.  ++ Stance changes use the parent as baseline; other label types use none.")
print("Majorities' alpha treats the human majority and the AI majority as two raters; tied majorities are left out.")
