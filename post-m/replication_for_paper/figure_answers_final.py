from common import *

answers = load_b(PANEL)
rows = []
for L in ["stance", "toxicity", "emotion", "sarcasm"]:
    settle = []
    for cid in answers[(L, 0)]:
        for i in range(len(PANEL)):
            history = [answers[(L, k)][cid][i] for k in range(11)]
            if not all(history):
                continue
            k = 10
            while k > 0 and history[k - 1] == history[10]:
                k -= 1
            settle.append(k)
    rows.append([L.capitalize()] + [f"{100 * sum(s <= k for s in settle) / len(settle):.0f}" for k in range(11)])
table("Answers already final (%) by earlier comments shown (k)", ["Label"] + [str(k) for k in range(11)], rows)
