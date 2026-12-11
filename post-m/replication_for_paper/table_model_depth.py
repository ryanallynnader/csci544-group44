from common import *

answers = load_b(PANEL)
for L in ["stance", "toxicity", "sarcasm", "emotion"]:
    k0, k1 = answers[(L, 0)], answers[(L, 1)]
    rows = []
    for k in range(11):
        now = answers[(L, k)]
        rows.append([L.capitalize() if k == 0 else "", k,
                     "--" if k == 0 else pct(label_change(now, k0)),
                     "--" if k == 0 else pct(majority_change(now, k0)), dec(alpha(now)),
                     "--" if k == 0 else change(now, k0, interval(now, k0)),
                     "--" if k < 2 else change(now, k1, interval(now, k1))])
    table(f"Model agreement across context depths: {L}", ["Label", "k", "Label change (%)", "Majority change (%)",
                                                          "alpha", "Change from k=0 [95% CI]", "Change from k=1 [95% CI]"], rows)
