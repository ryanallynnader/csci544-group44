import random

from common import *

panels = {"(none removed)": PANEL, **{m: [x for x in PANEL if x != m] for m in PANEL}}
ORDER = [("parent", "none"), ("4_real", "none"), ("4_unrelated", "none"), ("4_real", "4_unrelated"), ("4_real", "parent")]
cells = {}
for name, models in panels.items():
    answers, rng = load_a(models), random.Random(SEED)
    for L in LABELS:
        for now, before in ORDER:
            ci = interval(answers[(L, now)], answers[(L, before)], rng)
            if before == "none":
                cells[(name, L, now)] = change(answers[(L, now)], answers[(L, before)], ci)
for title, C in (("parent minus none", "parent"), ("4 real minus none", "4_real"), ("4 unrelated minus none", "4_unrelated")):
    table(f"Leave one model out: change in alpha, {title}", ["Model removed"] + [L.capitalize() for L in LABELS],
          [[name] + [cells[(name, L, C)] for L in LABELS] for name in panels])
