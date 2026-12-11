from common import *


def human_rows(sets):
    answers = load_a(PEOPLE, sets)
    rows = []
    for L in LABELS:
        stance = L == "stance"
        base = "parent" if stance else "none"
        for C in CONDITIONS:
            now, before = answers[(L, C)], answers[(L, base)]
            mark = "" if not stance else "+" if C == "none" else "++"
            row = [L.capitalize() if C == "none" else "", NAMES[C] + mark]
            if stance and C == "none":
                row += ["--"] * 4
            elif C == base:
                row += ["--", "--", dec(alpha(now)), "--"]
            else:
                row += [pct(label_change(now, before)), pct(majority_change(now, before)), dec(alpha(now)),
                        change(now, before, interval(now, before))]
            rows.append(row)
    return rows


HUMAN_HEADER = ["Label", "Context", "Label change (%)", "Majority change (%)", "alpha", "Change from baseline [95% CI]"]


def human_ai_rows(sets):
    people, ai = load_a(PEOPLE, sets), load_a(PANEL, sets)
    # the two "raters" for the last columns: human majority and AI majority ("" when tied, so the comment is skipped)
    both = {k: {c: [majority(people[k][c]) or "", majority(ai[k][c]) or ""] for c in people[k]} for k in people}
    rows = []
    for L in LABELS:
        stance = L == "stance"
        base = "parent" if stance else "none"
        for C in CONDITIONS:
            k = (L, C)
            mark = "" if not stance else "+" if C == "none" else "++"
            row = [L.capitalize() if C == "none" else "", NAMES[C] + mark]
            if stance and C == "none":
                row += ["--"] * 7
                rows.append(row)
                continue
            if C == base:
                row += ["--", "--"]
            else:
                row += [pct(label_change(people[k], people[(L, base)])), pct(label_change(ai[k], ai[(L, base)]))]
            row += [dec(alpha(people[k])), dec(alpha(ai[k])), pct(match(both[k].values())), dec(alpha(both[k])),
                    "--" if C == base else change(both[k], both[(L, base)], interval(both[k], both[(L, base)]))]
            rows.append(row)
    return rows


HUMAN_AI_HEADER = ["Label", "Context", "People label change (%)", "AI label change (%)", "People alpha", "AI alpha",
                   "Majorities match (%)", "Majorities' alpha", "Change from baseline [95% CI]"]
