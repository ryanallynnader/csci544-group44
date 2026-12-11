from shared_tables import *

table("Human-AI comparison: Set 1 (50 random comments, five people)", HUMAN_AI_HEADER, human_ai_rows(["set1"]))
print("+ Human stance without context is N/A.  ++ Stance changes use the parent as baseline; other label types use none.")
