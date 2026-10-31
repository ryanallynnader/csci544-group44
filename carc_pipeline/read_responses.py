"""Turn the labeling website's Google Sheet download into one answer file per rater.

  input : the "responses" tab downloaded as CSV (File > Download > CSV), plus data_human_1/key.csv
  output: <group folder>/data/data_human_1/responses/<rater>.csv   (what make_csv.py reads)

Fixes applied:
  - a screen submitted more than once (an edit, or a retry after a dropped connection) keeps the latest answer
  - stance with no context is set to not_applicable (there is no comment to agree or disagree with);
    what the rater clicked is kept in stance_original

Usage:
  python read_responses.py "Group 44 labels - responses.csv"
  python read_responses.py sheet.csv --raters member1 member3     (only these raters)
"""
import argparse
import csv
from collections import defaultdict
from pathlib import Path

HUMAN_DIR = Path(__file__).resolve().parents[2] / "data" / "data_human_1"
TASKS = ["toxicity", "sarcasm", "stance", "emotion"]
COLUMNS = ["rater", "screen_id", "session", "order", "toxicity", "sarcasm", "stance", "emotion",
           "stance_original", "seconds_on_screen", "answered_at", "received_at"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sheet", type=Path, help="the responses tab downloaded as CSV")
    parser.add_argument("--human-dir", type=Path, default=HUMAN_DIR)
    parser.add_argument("--raters", nargs="+", help="only these raters (default: everyone in the sheet)")
    args = parser.parse_args()

    key = {r["screen_id"]: r for r in csv.DictReader(open(args.human_dir / "key.csv", encoding="utf-8"))}
    screens_per_rater = defaultdict(int)
    for r in key.values():
        screens_per_rater[r["rater"]] += 1

    answers = defaultdict(dict)  # rater -> screen_id -> row
    for row in csv.DictReader(open(args.sheet, encoding="utf-8-sig")):
        rater, screen = row["rater"], row["screen_id"]
        if screen not in key or key[screen]["rater"] != rater:
            print(f"skipped a row with an unknown screen: {rater} {screen}")
            continue
        if args.raters and rater not in args.raters:
            continue
        kept = answers[rater].get(screen)
        # Raters can edit answers, so keep the latest one. A retry after a dropped
        # connection has the same answered_at, so it just replaces an identical copy.
        if kept is None or row["answered_at"] >= kept["answered_at"]:
            answers[rater][screen] = row

    out_dir = args.human_dir / "responses"
    out_dir.mkdir(parents=True, exist_ok=True)
    for rater in sorted(answers):
        rows = []
        for screen, row in answers[rater].items():
            fixed = dict(row, stance_original=row["stance"])
            if key[screen]["context_level"] == "none":
                fixed["stance"] = "not_applicable"
            rows.append(fixed)
        rows.sort(key=lambda r: int(r["order"]))
        with open(out_dir / f"{rater}.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        print(f"{rater}: {len(rows)} of {screens_per_rater[rater]} screens answered -> {out_dir / (rater + '.csv')}")


if __name__ == "__main__":
    main()
