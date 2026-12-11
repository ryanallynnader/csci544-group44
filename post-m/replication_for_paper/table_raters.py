from common import *

a, b = read(STUDY_A), read(STUDY_B)
rows = []
for i, m in enumerate(PANEL, 1):
    na, nb = sum(1 for r in a if r[m]), sum(1 for r in b if r[m])
    rows.append([i, m, f"{na:,}", f"{nb:,}"])
table("Models (answers per study)", ["#", "Model", "Study A answers", "Study B answers"], rows)
rows = []
for p in PEOPLE:
    did = sorted({r["human_set"] for r in a if r[p]})
    rows.append([p, " + ".join(did), f"{sum(1 for r in a if r[p]):,}"])
table("People (Study A only)", ["Person", "Sets", "Answers"], rows)
