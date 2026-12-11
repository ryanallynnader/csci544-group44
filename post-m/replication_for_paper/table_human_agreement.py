from shared_tables import *

for name, sets in SETS.items():
    table(f"Human agreement across contexts: {name}", HUMAN_HEADER, human_rows(sets))
print("+ Human stance without context is N/A.  ++ Stance changes use the parent as baseline; other label types use none.")
