from common import *

answers = load_a(PANEL)
parent = answers[("stance", "parent")]
rows = [["Stance", "none+", "--", "--", "--", "--"], ["", "parent", "--", "--", dec(alpha(parent)), "--"]]
for C in ("4_real", "4_unrelated"):
    now = answers[("stance", C)]
    rows.append(["", NAMES[C] + ("+" if C == "4_unrelated" else ""), pct(label_change(now, parent)),
                 pct(majority_change(now, parent)), dec(alpha(now)), change(now, parent, interval(now, parent))])
table("Model stance: beyond the parent (baseline = parent)",
      ["Label", "Context", "Label change from parent (%)", "Majority change from parent (%)", "alpha",
       "Change from parent [95% CI]"], rows)
print(f"+ No-context stance alpha is {dec(alpha(answers[('stance', 'none')]))} (see the model agreement table). "
      "Unrelated context changes the stance referent.")
