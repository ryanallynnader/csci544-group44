"""put each study into one CSV: one row per comment x condition x label, with the
comment, the full prompt, every model's answer and (study A) the human labels.

  input : <group folder>/data: the samples (sample.py), labels/study_a|b/<model>.jsonl (label.py),
          and the filled-in human sheets (data_human_1/responses/<rater>.csv)
  output: the repo's data/study_A_4condition.csv and data/study_B_depth_sweep.csv

Usage:
  python make_csv.py
  python make_csv.py --data-root /some/folder --out /some/output/folder
"""
import argparse
import csv
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA = REPO.parent / "data"   # <group folder>/data, next to the repo

# label.py model name -> CSV column, in column order
COLUMNS = [("qwen", "qwen2.5-7b"), ("llama", "llama-3.1-8b"), ("mistral24", "mistral-small-3.2-24b"),
           ("gemma27", "gemma-3-27b"), ("llama70-awq", "llama-3.3-70b-awq"), ("llama70-fp8", "llama-3.3-70b-fp8"),
           ("qwen72-awq", "qwen2.5-72b-awq"), ("claude-haiku", "claude-haiku-5.5"), ("gpt-6-luna", "gpt-6-luna"),
           ("gpt-oss", "gpt-oss-120b")]
CONDITION_NAME = {"none": "none", "parent": "parent", "ancestors": "4_real", "foreign": "4_unrelated"}
CONDITION_ORDER = ["none", "parent", "ancestors", "foreign"]
TASK_ORDER = ["toxicity", "sarcasm", "stance", "emotion"]


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_labels(folder):
    """{column: {render_id: label}} for every model file present in the folder."""
    labels = {}
    for model, column in COLUMNS:
        path = Path(folder) / f"{model}.jsonl"
        if path.exists():
            labels[column] = {r["render_id"]: r["label"] or "" for r in read_jsonl(path)}
    return labels


def load_human(human_dir):
    """{render_id: label} from the filled-in sheets, using key.csv to find each screen's comment and condition."""
    key = {r["screen_id"]: r for r in csv.DictReader(open(human_dir / "key.csv", encoding="utf-8"))}
    human = {}
    raters = sorted({r["rater"] for r in key.values()})
    for sheet in [human_dir / "responses" / f"{rater}.csv" for rater in raters]:
        if not sheet.exists():
            continue
        for row in csv.DictReader(open(sheet, encoding="utf-8")):
            screen = key[row["screen_id"]]
            for task in TASK_ORDER:
                if row.get(task):
                    human[f"{screen['item_id']}|{screen['context_level']}|{task}"] = row[task]
    return human


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)
    print(f"{path}: {len(rows):,} rows")


def study_a(sample_dir, human_dir, labels_dir, out):
    text = {it["item_id"]: it["body"] for it in read_jsonl(sample_dir / "items.jsonl")}
    renderings = read_jsonl(sample_dir / "renderings.jsonl")
    labels = load_labels(labels_dir)
    human = load_human(human_dir)
    human_items = {rid.split("|")[0] for rid in human}

    # human-labeled comments first, then by comment, condition and label
    renderings.sort(key=lambda r: (r["item_id"] not in human_items, r["comment_id"],
                                   CONDITION_ORDER.index(r["context_level"]), TASK_ORDER.index(r["label_task"])))
    header = ["comment_id", "subreddit", "reddit_url", "condition", "label_type", "answer_options",
              "comment_text", "prompt", "human_labeled", "human"] + list(labels)
    rows = [[r["comment_id"], r["subreddit"], r["reddit_url"], CONDITION_NAME[r["context_level"]], r["label_task"],
             " / ".join(r["options"]), text[r["item_id"]], r["prompt"],
             "yes" if r["item_id"] in human_items else "no", human.get(r["render_id"], "")]
            + [labels[c].get(r["render_id"], "") for c in labels] for r in renderings]
    write_csv(out / "study_A_4condition.csv", header, rows)


def study_b(sample_dir, labels_dir, out):
    text = {it["item_id"]: it["body"] for it in read_jsonl(sample_dir / "items.jsonl")}
    renderings = read_jsonl(sample_dir / "renderings.jsonl")
    labels = load_labels(labels_dir)
    header = ["comment_id", "subreddit", "reddit_url", "depth", "label_type", "answer_options",
              "comment_text", "prompt"] + list(labels)
    rows = [[r["comment_id"], r["subreddit"], r["reddit_url"], r["n_ancestors"], r["label_task"],
             " / ".join(r["options"]), text[r["item_id"]], r["prompt"]]
            + [labels[c].get(r["render_id"], "") for c in labels] for r in renderings]
    write_csv(out / "study_B_depth_sweep.csv", header, rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, default=DATA)
    parser.add_argument("--labels-a", type=Path, help="default: <data-root>/labels/study_a")
    parser.add_argument("--labels-b", type=Path, help="default: <data-root>/labels/study_b")
    parser.add_argument("--out", type=Path, default=REPO / "data")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    labels_a = args.labels_a or args.data_root / "labels" / "study_a"
    labels_b = args.labels_b or args.data_root / "labels" / "study_b"
    study_a(args.data_root / "data_test_1", args.data_root / "data_human_1", labels_a, args.out)
    study_b(args.data_root / "data_depth10", labels_b, args.out)


if __name__ == "__main__":
    main()
