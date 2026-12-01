"""Panel-vs-human match: how often the nine-model majority is the human majority.

human_agreement.py measures how much the raters agree with each other and
midterm_report_table4.py measures how much the models agree with each other. This measures the
two against each other, on the Set 1 comments people actually labeled.

  input : one or more answer CSVs (the Google Sheet "responses" tab, or each rater's backup),
          the screen key in handlabel_keys/, and data/study_A_4condition.csv (Git LFS)
  output: two tables printed to the screen, and optionally a CSV (--out)

The second table puts each model on its own against the same human majority, which is the
thing worth knowing: whether polling nine models beats picking one.

Cleaning is the same as human_agreement.py (latest answer per screen, rows whose screen is not
in the key or belongs to another rater are skipped, stance with no context is left out). A tie
for first place counts as no majority, on either side, so a comment counts only where both
sides have one; the ties are printed next to each cell.

Usage (from the repo root):
  python3 analysis/panel_vs_human.py answers/*.csv
  python3 analysis/panel_vs_human.py responses.csv --out results/panel_vs_human_set1.csv
  python3 analysis/panel_vs_human.py answers/*.csv --key handlabel_keys/key_setB.csv   (Set 2)
  python3 analysis/panel_vs_human.py answers/*.csv --data /some/study_A_4condition.csv
"""
import argparse
import csv
import random
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_KEY = REPO / "handlabel_keys" / "key_setA.csv"
DEFAULT_DATA = REPO / "data" / "study_A_4condition.csv"

# the nine-model panel (study_A also has llama-3.3-70b-awq, which the panel leaves out)
PANEL = ["qwen2.5-7b", "llama-3.1-8b", "mistral-small-3.2-24b", "gemma-3-27b",
         "llama-3.3-70b-fp8", "qwen2.5-72b-awq", "gpt-oss-120b",
         "claude-haiku-5.5", "gpt-6-luna"]

LABEL_TYPES = ["toxicity", "sarcasm", "stance", "emotion"]
CONDITIONS = ["none", "parent", "4_real", "4_unrelated"]
CONDITION_NAMES = {"none": "none", "parent": "parent",
                   "4_real": "4 real", "4_unrelated": "4 unrelated"}
SITE_TO_CONDITION = {"none": "none", "parent": "parent",
                     "ancestors": "4_real", "foreign": "4_unrelated"}

SEED = 544
N_RESAMPLES = 1000


def majority(votes):
    """Most common answer, or None if there is a tie for first place."""
    counts = Counter(v for v in votes if v).most_common()
    if not counts or (len(counts) > 1 and counts[0][1] == counts[1][1]):
        return None
    return counts[0][0]


def comment_key(item_id):
    """'d4-t1_lzx00dq' -> 't1_lzx00dq', the id study_A uses. Reddit ids have no hyphen."""
    return item_id.split("-", 1)[-1]


# loading

def load_human(responses_paths, key_path, only_raters, include_partial):
    """{(label_type, condition): {comment_id: [one answer per rater]}}, and the raters used."""
    key = {r["screen_id"]: r for r in csv.DictReader(open(key_path, encoding="utf-8"))}
    screens_per_rater = Counter(r["rater"] for r in key.values())

    rows = []
    for path in responses_paths:
        rows.extend(csv.DictReader(open(path, encoding="utf-8-sig")))

    latest = {}
    skipped = 0
    for row in rows:
        rater, screen = row["rater"], row["screen_id"]
        if screen not in key or key[screen]["rater"] != rater:
            skipped += 1
            continue
        kept = latest.get((rater, screen))
        if kept is None or row["answered_at"] >= kept["answered_at"]:
            latest[(rater, screen)] = row

    answered = Counter(rater for rater, _ in latest)
    print(f"Key: {key_path.name}   Answer files: {', '.join(p.name for p in responses_paths)}")
    if skipped:
        print(f"Skipped {skipped} rows whose screen is not in this key (other set or unknown).")
    used = []
    for rater in sorted(screens_per_rater):
        n, of = answered[rater], screens_per_rater[rater]
        if n == 0 or (only_raters and rater not in only_raters):
            continue
        if n < of and not include_partial:
            print(f"  {rater}: {n} of {of}, unfinished, left out (--include-partial keeps it)")
            continue
        used.append(rater)
    print(f"Raters used: {len(used)} ({', '.join(used)})")
    if len(used) < 2:
        raise SystemExit("Need at least two raters to take a human majority.")

    labels = defaultdict(lambda: defaultdict(list))
    for (rater, screen), row in latest.items():
        if rater not in used:
            continue
        k = key[screen]
        condition = SITE_TO_CONDITION[k["context_level"]]
        for L in LABEL_TYPES:
            if L == "stance" and condition == "none":
                continue
            if row[L]:
                labels[(L, condition)][comment_key(k["item_id"])].append(row[L])
    return labels, used


def load_panel(data_path, wanted):
    """{(label_type, condition): {comment_id: [one answer per model]}}, Set 1 comments only."""
    csv.field_size_limit(10 ** 9)                        # the prompt column is long
    reader = csv.DictReader(open(data_path, encoding="utf-8"))
    if reader.fieldnames[0].startswith("version https://git-lfs"):
        raise SystemExit(f"{data_path} is a Git LFS pointer, not the real file. "
                         "Run: git lfs install && git lfs pull")
    missing = [m for m in PANEL if m not in reader.fieldnames]
    if missing:
        raise SystemExit(f"{data_path} has no column(s): {', '.join(missing)}")
    panel = defaultdict(dict)
    for row in reader:
        if row["comment_id"] in wanted:
            panel[(row["label_type"], row["condition"])][row["comment_id"]] = \
                [row[m] for m in PANEL]
    return panel


# scoring

def rate(pairs):
    """(matched, total) over (answer, human majority) pairs."""
    return sum(1 for a, h in pairs if a == h), len(pairs)


def pct(matched, total):
    return "--" if not total else f"{100 * matched / total:.1f}"


def interval(per_comment, resamples, rng):
    """95% bootstrap interval for a match rate, comments resampled with replacement."""
    comments = sorted(per_comment)
    if not comments:
        return None
    rates = []
    for _ in range(resamples):
        sample = [comments[rng.randrange(len(comments))] for _ in comments]
        matched, total = rate([p for c in sample for p in per_comment[c]])
        if total:
            rates.append(matched / total)
    rates.sort()
    return rates[int(0.025 * len(rates))], rates[int(0.975 * len(rates)) - 1]


# main

def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("responses", type=Path, nargs="+",
                        help="answer CSV(s): the Sheet download, or each rater's backup")
    parser.add_argument("--key", type=Path, default=DEFAULT_KEY, help="screen key (default: Set 1)")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="study_A_4condition.csv")
    parser.add_argument("--raters", nargs="+", help="only these raters")
    parser.add_argument("--include-partial", action="store_true",
                        help="also use raters who have not finished")
    parser.add_argument("--resamples", type=int, default=N_RESAMPLES)
    parser.add_argument("--out", type=Path, help="also save the tables as CSV")
    args = parser.parse_args()

    human, used = load_human(args.responses, args.key, args.raters, args.include_partial)
    comments = sorted({c for per in human.values() for c in per})
    print(f"Comments labeled by humans: {len(comments)}\n")
    panel = load_panel(args.data, set(comments))

    # paired majorities per cell, and each model's own answers against the human majority
    paired = {}                                          # (L, C) -> {comment: [(panel, human)]}
    per_model = {m: defaultdict(list) for m in PANEL}    # model -> {(L, C): [(answer, human)]}
    same_set = {m: [] for m in PANEL}                   # ... minus the comments the panel ties on
    ties = Counter()
    absent = 0
    for L in LABEL_TYPES:
        for C in CONDITIONS:
            cell = {}
            for comment, votes in human[(L, C)].items():
                human_m = majority(votes)
                if human_m is None:
                    ties[("human", L, C)] += 1
                    continue
                if comment not in panel[(L, C)]:
                    absent += 1
                    continue
                answers = panel[(L, C)][comment]
                panel_m = majority(answers)
                if panel_m is None:
                    ties[("panel", L, C)] += 1
                else:
                    cell[comment] = [(panel_m, human_m)]
                for model, answer in zip(PANEL, answers):
                    if answer:
                        per_model[model][(L, C)].append((answer, human_m))
                        if panel_m is not None:
                            same_set[model].append((answer, human_m))
            paired[(L, C)] = cell

    rng = random.Random(SEED)

    # table 1: the panel's majority against the raters' majority
    header = (f"{'Label':10}{'Context':13}{'Comments':>9}{'Match (%)':>11}   "
              f"{'95% CI':18}Ties (panel / human)")
    print(f"Panel majority vs human majority, {len(used)} raters, {len(PANEL)}-model panel")
    print(header)
    print("-" * len(header))
    cells = []
    for L in LABEL_TYPES:
        first = True
        for C in CONDITIONS:
            if not human[(L, C)]:
                continue
            cell = paired[(L, C)]
            matched, total = rate([p for v in cell.values() for p in v])
            ci = interval(cell, args.resamples, rng)
            name = L.capitalize() if first else ""
            first = False
            print(f"{name:10}{CONDITION_NAMES[C]:13}{total:>9}{pct(matched, total):>11}   "
                  f"{'--' if ci is None else f'[{100 * ci[0]:.1f}, {100 * ci[1]:.1f}]':18}"
                  f"{ties[('panel', L, C)]} / {ties[('human', L, C)]}")
            cells.append({"label_type": L, "condition": C, "comments": total,
                          "match_pct": pct(matched, total),
                          "ci_low": "" if ci is None else round(100 * ci[0], 1),
                          "ci_high": "" if ci is None else round(100 * ci[1], 1),
                          "panel_ties": ties[("panel", L, C)],
                          "human_ties": ties[("human", L, C)]})
        pooled = rate([p for C in CONDITIONS for v in paired[(L, C)].values() for p in v])
        print(f"{'':10}{'ALL':13}{pooled[1]:>9}{pct(*pooled):>11}")
        print("-" * len(header))
        cells.append({"label_type": L, "condition": "ALL", "comments": pooled[1],
                      "match_pct": pct(*pooled)})

    overall = rate([p for L in LABEL_TYPES for C in CONDITIONS
                    for v in paired[(L, C)].values() for p in v])
    print(f"{'OVERALL':23}{overall[1]:>9}{pct(*overall):>11}")
    cells.append({"label_type": "ALL", "condition": "ALL", "comments": overall[1],
                  "match_pct": pct(*overall)})
    print("\nStance with no context is left out: there is no comment to take a stance toward.")
    print("Comments: those where both sides have a majority. Ties are counted, not dropped.")
    if absent:
        print(f"{absent} human-labeled cells had no matching panel row and were left out.")
    print()

    # table 2: one model at a time, against the same human majority
    header = (f"{'Model':24}{'Overall':>9}{'Same set':>10}"
              + "".join(f"{L[:8].capitalize():>10}" for L in LABEL_TYPES))
    print("Each model against the human majority")
    print("Same set: only the comments the panel could answer, so the two rows compare.")
    print(header)
    print("-" * len(header))
    scores = []
    for model in PANEL:
        by_label = {L: rate([p for C in CONDITIONS for p in per_model[model][(L, C)]])
                    for L in LABEL_TYPES}
        scores.append((rate([p for ps in per_model[model].values() for p in ps]),
                       rate(same_set[model]), by_label, model))
    rows = []
    for (matched, total), strict, by_label, model in sorted(
            scores, key=lambda s: -s[0][0] / s[0][1]):
        print(f"{model:24}{pct(matched, total):>9}{pct(*strict):>10}"
              + "".join(f"{pct(*by_label[L]):>10}" for L in LABEL_TYPES))
        rows.append({"model": model, "overall_pct": pct(matched, total), "n": total,
                     "same_set_pct": pct(*strict), "same_set_n": strict[1],
                     **{L + "_pct": pct(*by_label[L]) for L in LABEL_TYPES}})
    print("-" * len(header))
    panel_by_label = {L: rate([p for C in CONDITIONS
                               for v in paired[(L, C)].values() for p in v])
                      for L in LABEL_TYPES}
    print(f"{'PANEL MAJORITY':24}{pct(*overall):>9}{pct(*overall):>10}"
          + "".join(f"{pct(*panel_by_label[L]):>10}" for L in LABEL_TYPES))
    mean = sum(m / t for (m, t), *_ in scores) / len(scores)
    strict_mean = sum(m / t for _, (m, t), *_ in scores) / len(scores)
    print(f"{'(mean single model)':24}{100 * mean:>9.1f}{100 * strict_mean:>10.1f}")
    print("\nA model's own answer is compared to the human majority, so there is no tie of its")
    print("own to leave out -- only the comments where the raters tied.")

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        fields = ["label_type", "condition", "comments", "match_pct", "ci_low", "ci_high",
                  "panel_ties", "human_ties"]
        with open(args.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(cells)
        by_model = args.out.with_name(args.out.stem + "_per_model.csv")
        with open(by_model, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"\nSaved {args.out} and {by_model}")


if __name__ == "__main__":
    main()
