"""Fill the labeling website with each rater's screens.

  input : <group folder>/data/data_human_1/sheets/<rater>.csv   (made by sample.py)
  output: the repo's label_site/data/<rater>.js and label_site/data/raters.js

Only what a rater should see goes on the site: screen id, session, order and the conversation.
Which condition a screen is in stays in key.csv, which never goes on the site.

Usage:
  python build_label_site.py
"""
import argparse
import csv
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SHEETS = REPO.parent / "data" / "data_human_1" / "sheets"
SITE = REPO / "label_site"

TASKS = [
    {"key": "toxicity", "question": "Is the final comment toxic?", "options": ["toxic", "not_toxic"]},
    {"key": "sarcasm", "question": "Is the final comment sarcastic?", "options": ["sarcastic", "not_sarcastic"]},
    {"key": "stance", "question": "What stance does the final comment take toward the comment it replies to?",
     "options": ["agree", "disagree", "neutral", "not_applicable"]},
    {"key": "emotion", "question": "What emotion does the final comment express?",
     "options": ["joy", "anger", "sadness", "fear", "surprise", "disgust", "neutral"]},
]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sheets", type=Path, default=SHEETS)
    parser.add_argument("--site", type=Path, default=SITE)
    args = parser.parse_args()

    out = args.site / "data"
    out.mkdir(parents=True, exist_ok=True)
    raters = []
    for path in sorted(args.sheets.glob("*.csv")):
        rows = sorted(csv.DictReader(open(path, encoding="utf-8")), key=lambda r: int(r["order"]))
        rater = rows[0]["rater"]
        screens = [{"screen_id": r["screen_id"], "session": int(r["session"]), "order": int(r["order"]),
                    "conversation": r["conversation"]} for r in rows]
        payload = {"rater": rater, "tasks": TASKS, "screens": screens}
        (out / f"{rater}.js").write_text("window.SCREENS = " + json.dumps(payload, ensure_ascii=False) + ";\n",
                                         encoding="utf-8")
        raters.append(rater)
        print(f"{rater}: {len(screens)} screens")
    (out / "raters.js").write_text("window.RATERS = " + json.dumps(raters) + ";\n", encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
