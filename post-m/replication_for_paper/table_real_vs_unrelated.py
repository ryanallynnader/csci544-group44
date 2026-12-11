from common import *

rows = []
for who, raters, sets in (("AI (9 models, 1,000 comments)", PANEL, None), ("People, Set 1 (50 random)", PEOPLE, ["set1"]),
                          ("People, Set 2 (40 targeted)", PEOPLE, ["set2"]), ("People, Sets 1 + 2 (all 90)", PEOPLE, ["set1", "set2"])):
    answers = load_a(raters, sets)
    for L in ("toxicity", "sarcasm", "emotion"):
        none, real, unrelated = (answers[(L, C)] for C in ("none", "4_real", "4_unrelated"))
        rows.append([who if L == "toxicity" else "", L.capitalize(), pct(label_change(real, none)),
                     pct(label_change(unrelated, none)), dec(alpha(real)), dec(alpha(unrelated)),
                     change(real, unrelated, interval(real, unrelated))])
table("Real versus unrelated context", ["Raters", "Label", "Label change 4 real (%)", "Label change 4 unrelated (%)",
                                       "alpha 4 real", "alpha 4 unrelated", "4 real minus 4 unrelated [95% CI]"], rows)
