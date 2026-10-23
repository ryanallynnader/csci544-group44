"""build every sample in the study from the December 2024 Reddit dump (Parquet).

  study A  1,000 comments at reply depth exactly 4, each shown 4 ways
           (none / parent / 4 real ancestors / 4 unrelated, length-matched) x 4 labels = 16,000 prompts
  study B  1,000 comments at reply depth exactly 10, shown with k = 0..10 ancestors
           x 4 labels = 44,000 prompts; threads used in study A are excluded
  human    50 of the study A comments, split into labeling sheets for each group member

Each study writes items.jsonl (the comments and their threads), renderings.jsonl
(one prompt per row) and a manifest. Every random choice is hash(id || seed), so
reruns give the same sample.

Usage:
  python sample.py --study all
  python sample.py --study a
  python sample.py --study b
  python sample.py --study human
"""
import argparse
import bisect
import csv
import getpass
import hashlib
import json
import os
import random
import time
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"   # <group folder>/data, next to the repo
SCRATCH = Path(os.environ.get("SCRATCH_DIR", "/scratch2/" + getpass.getuser()))
SEED = "544"

SUBREDDITS = [
    "AITAH", "AmItheAsshole", "AmIOverreacting", "relationship_advice",
    "Advice", "AskMenAdvice", "NoStupidQuestions", "politics",
    "Askpolitics", "changemyview", "Christianity",
]
EMPTY_BODIES = ("[removed]", "[deleted]", "")

LABEL_TASKS = {
    "emotion": {"question": "What emotion does the final comment express?",
                "options": ["joy", "anger", "sadness", "fear", "surprise", "disgust", "neutral"]},
    "sarcasm": {"question": "Is the final comment sarcastic?",
                "options": ["sarcastic", "not_sarcastic"]},
    "stance": {"question": "What stance does the final comment take toward the comment it replies to?",
               "options": ["agree", "disagree", "neutral"]},
    "toxicity": {"question": "Is the final comment toxic?",
                 "options": ["toxic", "not_toxic"]},
}

STUDY_A_CONDITIONS = ["none", "parent", "ancestors", "foreign"]
HUMAN_TASK_ORDER = ["toxicity", "sarcasm", "stance", "emotion"]
MIN_CHARS = 15            # shortest allowed target comment
PER_SUBREDDIT_CAP = 150   # at most 15% of the sample from one subreddit
MAX_LENGTH_GAP = 1.00     # unrelated context may differ in length by at most 100%
LENGTH_BUCKETS = [0.05, 0.10, 0.25, 0.50, 1.00]
STUDY_B_MAX_CHARS = 24000  # whole thread at k = 10 must fit the models' context window


# ---------------------------------------------------------------- prompts

def render_prompt(task_name, item, turns):
    """turns = [(author, body), ...] shown before the FINAL comment, oldest first."""
    task = LABEL_TASKS[task_name]
    header = ("You are annotating a Reddit comment. "
              "Read what is shown and answer about the FINAL comment only.")
    if not turns:
        header += " No surrounding conversation is provided."
    lines = ["[%d] u/%s:\n%s" % (i, author, body) for i, (author, body) in enumerate(turns, 1)]
    lines.append("[FINAL] u/%s:\n%s" % (item["author"], item["body"]))
    return ("%s\n\n--- CONVERSATION ---\n%s\n--- END ---\n\n"
            "%s\nAnswer with exactly one of: %s\nAnswer:" % (
                header, "\n\n".join(lines), task["question"], ", ".join(task["options"])))


def study_a_turns(condition, item):
    if condition == "none":
        return []
    if condition == "parent":
        return [(item["ancestors"][-1]["author"], item["ancestors"][-1]["body"])]
    if condition == "ancestors":
        return [(a["author"], a["body"]) for a in item["ancestors"]]
    return [(a["author"], a["body"]) for a in item["foreign_ancestors"]]


def study_b_turns(k, item):
    shown = item["ancestors"][len(item["ancestors"]) - k:] if k else []
    return [(a["author"], a["body"]) for a in shown]


# ---------------------------------------------------------------- sampling (DuckDB)

def connect(args):
    import duckdb
    Path(args.temp).mkdir(parents=True, exist_ok=True)
    db = duckdb.connect()
    db.execute("SET threads=%d" % args.threads)
    db.execute("SET memory_limit='%s'" % args.memory)
    db.execute("SET temp_directory='%s'" % args.temp)
    return db


def fetch(db, query):
    cursor = db.execute(query)
    names = [d[0] for d in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def count(db, table):
    return db.execute("SELECT count(*) FROM %s" % table).fetchone()[0]


def select_threads(db, month_dir, depth, max_chain_chars=None, exclude_posts=()):
    """Comments at reply depth exactly `depth` with their full ancestor chain, after all filters.
    Leaves the tables one_per_thread and capped in the database. Returns the filter funnel."""
    subs = ", ".join("'%s'" % s for s in SUBREDDITS)
    empty = ", ".join("'%s'" % b for b in EMPTY_BODIES)
    posts_glob = month_dir / "posts" / "*.parquet"
    funnel = {}

    db.execute("""
        CREATE OR REPLACE TABLE c AS
        SELECT comment_id, post_id, parent_id, subreddit, author, body, created_utc, score, reddit_url
        FROM read_parquet('%s') WHERE subreddit IN (%s)
    """ % (month_dir / "comments" / "*.parquet", subs))
    funnel["allowlist_comments"] = count(db, "c")

    # Walk up `depth` parents (a1 = parent ... aD = top-level comment); the next hop must be the post.
    db.execute("CREATE OR REPLACE TABLE h1 AS "
               "SELECT comment_id AS cid, parent_id AS a1 FROM c WHERE parent_id LIKE 't1_%'")
    for n in range(2, depth + 1):
        db.execute("""
            CREATE OR REPLACE TABLE h{n} AS
            SELECT h.*, p.parent_id AS a{n} FROM h{prev} h JOIN c p ON h.a{prev} = p.comment_id
            WHERE p.parent_id LIKE 't1_%'
        """.format(n=n, prev=n - 1))
        db.execute("DROP TABLE h%d" % (n - 1))
    db.execute("""
        CREATE OR REPLACE TABLE chain AS
        SELECT h.*, p.parent_id AS root_post FROM h{D} h JOIN c p ON h.a{D} = p.comment_id
        WHERE p.parent_id LIKE 't3_%'
    """.format(D=depth))
    funnel["depth_exact_chains"] = count(db, "chain")

    cols = ", ".join("p{i}.body AS b{i}, p{i}.author AS u{i}, p{i}.reddit_url AS r{i}, p{i}.score AS s{i}"
                     .format(i=i) for i in range(1, depth + 1))
    joins = " ".join("JOIN c p{i} ON ch.a{i} = p{i}.comment_id".format(i=i) for i in range(1, depth + 1))
    has_text = " AND ".join("b%d NOT IN (%s)" % (i, empty) for i in range(1, depth + 1))
    db.execute("""
        CREATE OR REPLACE TABLE kept AS
        SELECT * FROM (
            SELECT ch.*, t.subreddit, t.author, t.body, t.created_utc, t.score, t.reddit_url, {cols}
            FROM chain ch JOIN c t ON ch.cid = t.comment_id {joins}
        ) WHERE body NOT IN ({empty}) AND {has_text}
    """.format(cols=cols, joins=joins, empty=empty, has_text=has_text))
    funnel["all_have_text"] = count(db, "kept")

    db.execute("DELETE FROM kept WHERE length(trim(body)) < %d" % MIN_CHARS)
    funnel["target_min_chars"] = count(db, "kept")

    if max_chain_chars:
        total = " + ".join(["length(body)"] + ["length(b%d)" % i for i in range(1, depth + 1)])
        db.execute("ALTER TABLE kept ADD COLUMN chain_chars BIGINT")
        db.execute("UPDATE kept SET chain_chars = %s" % total)
        db.execute("DELETE FROM kept WHERE chain_chars > %d" % max_chain_chars)
        funnel["chain_chars_cap"] = count(db, "kept")

    db.execute("""
        CREATE OR REPLACE TABLE withpost AS
        SELECT k.*, p.title AS post_title, p.selftext AS post_selftext, p.author AS post_author,
               p.reddit_url AS post_url, p.score AS post_score, p.num_comments AS post_num_comments
        FROM kept k JOIN read_parquet('%s') p ON k.root_post = p.post_id
    """ % posts_glob)
    funnel["submission_present"] = count(db, "withpost")

    if exclude_posts:
        db.execute("CREATE OR REPLACE TABLE excluded (post_id VARCHAR)")
        db.executemany("INSERT INTO excluded VALUES (?)", [(p,) for p in sorted(exclude_posts)])
        db.execute("DELETE FROM withpost WHERE root_post IN (SELECT post_id FROM excluded)")
        funnel["after_excluding_study_a"] = count(db, "withpost")

    db.execute("""
        CREATE OR REPLACE TABLE one_per_thread AS
        SELECT * FROM (SELECT *, row_number() OVER (PARTITION BY root_post ORDER BY hash(cid || '{s}')) AS rn
                       FROM withpost) WHERE rn = 1
    """.format(s=SEED))
    funnel["one_per_thread"] = count(db, "one_per_thread")

    db.execute("""
        CREATE OR REPLACE TABLE capped AS
        SELECT * FROM (SELECT *, row_number() OVER (PARTITION BY subreddit ORDER BY hash(cid || 'cap{s}')) AS sub_rank
                       FROM one_per_thread) WHERE sub_rank <= {cap}
    """.format(s=SEED, cap=PER_SUBREDDIT_CAP))
    funnel["after_subreddit_cap"] = count(db, "capped")
    return funnel


def as_int(value):
    return None if value is None else int(value)


def base_item(row, depth):
    """The comment, its post and its real ancestors (oldest first)."""
    return {
        "item_id": "d%d-%s" % (depth, row["cid"]),
        "comment_id": row["cid"],
        "post_id": row["root_post"],
        "subreddit": row["subreddit"],
        "author": row["author"],
        "body": row["body"],
        "created_utc": as_int(row["created_utc"]),
        "score": as_int(row["score"]),
        "reddit_url": row["reddit_url"],
        "depth": depth,
        "post": {
            "post_id": row["root_post"], "title": row["post_title"], "selftext": row["post_selftext"],
            "author": row["post_author"], "url": row["post_url"], "score": as_int(row["post_score"]),
            "num_comments": as_int(row["post_num_comments"]),
        },
        "ancestors": [
            {"depth": depth - i, "comment_id": row["a%d" % i], "author": row["u%d" % i],
             "body": row["b%d" % i], "score": as_int(row["s%d" % i]), "reddit_url": row["r%d" % i]}
            for i in range(depth, 0, -1)
        ],
    }


def find_unrelated_chain(real_chars, subreddit, donors, donor_lengths):
    """Donor chain closest in total length, from a different subreddit. Walks outward from the
    real length, taking the nearer side each step. Returns (donor, length gap) or (None, None)."""
    left = bisect.bisect_left(donor_lengths, real_chars) - 1
    right = left + 1
    while left >= 0 or right < len(donors):
        if left >= 0 and (right >= len(donors) or
                          real_chars - donors[left]["chars"] <= donors[right]["chars"] - real_chars):
            candidate, left = donors[left], left - 1
        else:
            candidate, right = donors[right], right + 1
        gap = abs(candidate["chars"] - real_chars) / real_chars if real_chars else 0.0
        if gap > MAX_LENGTH_GAP:
            return None, None
        if candidate["subreddit"] != subreddit:
            return candidate, gap
    return None, None


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def build_study_a(args):
    db = connect(args)
    funnel = select_threads(db, args.month_dir, 4)
    rows = fetch(db, "SELECT * FROM capped ORDER BY hash(cid || 'pick%s') LIMIT %d" % (SEED, args.n))

    donors = fetch(db, """
        SELECT subreddit, root_post, b1, u1, r1, a1, b2, u2, r2, a2, b3, u3, r3, a3, b4, u4, r4, a4,
               (length(b1) + length(b2) + length(b3) + length(b4)) AS chars
        FROM one_per_thread ORDER BY hash(cid || 'donor%s') LIMIT 200000
    """ % SEED)
    donors.sort(key=lambda d: d["chars"])
    donor_lengths = [d["chars"] for d in donors]

    items, unmatched, buckets = [], 0, Counter()
    for row in rows:
        item = base_item(row, 4)
        real_chars = sum(len(a["body"]) for a in item["ancestors"])
        pick, gap = find_unrelated_chain(real_chars, row["subreddit"], donors, donor_lengths)
        if pick is None:
            unmatched += 1
            continue
        buckets[next(b for b in LENGTH_BUCKETS if gap <= b)] += 1
        item["ancestor_chars"] = real_chars
        item["foreign_ancestors"] = [
            {"depth": 4 - i, "comment_id": pick["a%d" % i], "author": pick["u%d" % i],
             "body": pick["b%d" % i], "reddit_url": pick["r%d" % i]}
            for i in range(4, 0, -1)
        ]
        item["foreign_chars"] = int(pick["chars"])
        item["foreign_subreddit"] = pick["subreddit"]
        item["foreign_post_id"] = pick["root_post"]
        item["foreign_length_deviation"] = round(gap, 4)
        items.append(item)

    renderings = [{
        "render_id": "%s|%s|%s" % (item["item_id"], condition, task),
        "item_id": item["item_id"],
        "context_level": condition,
        "label_task": task,
        "options": LABEL_TASKS[task]["options"],
        "subreddit": item["subreddit"],
        "comment_id": item["comment_id"],
        "reddit_url": item["reddit_url"],
        "prompt": render_prompt(task, item, study_a_turns(condition, item)),
    } for item in items for condition in STUDY_A_CONDITIONS for task in LABEL_TASKS]

    manifest = {
        "study": "A (4 conditions)", "seed": SEED, "source_parquet": str(args.month_dir),
        "final_n": len(items), "renderings": len(renderings), "funnel": funnel,
        "unmatched_foreign_dropped": unmatched,
        "foreign_length_deviation_buckets": {"<=%.2f" % k: v for k, v in sorted(buckets.items())},
        "items_per_subreddit": dict(Counter(i["subreddit"] for i in items).most_common()),
    }
    save(args.a_out, items, renderings, manifest)


def build_study_b(args):
    exclude = {json.loads(line)["post_id"] for line in open(args.a_out / "items.jsonl", encoding="utf-8")}
    db = connect(args)
    funnel = select_threads(db, args.month_dir, 10, STUDY_B_MAX_CHARS, exclude)
    rows = fetch(db, "SELECT * FROM capped ORDER BY hash(cid || 'pick%s') LIMIT %d" % (SEED, args.n))

    items = []
    for row in rows:
        item = base_item(row, 10)
        item["chain_chars"] = int(row["chain_chars"])
        items.append(item)

    renderings = [{
        "render_id": "%s|k%02d|%s" % (item["item_id"], k, task),
        "item_id": item["item_id"],
        "context_level": "k%02d" % k,
        "n_ancestors": k,
        "label_task": task,
        "options": LABEL_TASKS[task]["options"],
        "subreddit": item["subreddit"],
        "comment_id": item["comment_id"],
        "reddit_url": item["reddit_url"],
        "prompt": render_prompt(task, item, study_b_turns(k, item)),
    } for item in items for k in range(11) for task in LABEL_TASKS]

    manifest = {
        "study": "B (depth sweep)", "seed": SEED, "source_parquet": str(args.month_dir),
        "final_n": len(items), "renderings": len(renderings), "funnel": funnel,
        "items_per_subreddit": dict(Counter(i["subreddit"] for i in items).most_common()),
    }
    save(args.b_out, items, renderings, manifest)


def save(out, items, renderings, manifest):
    out.mkdir(parents=True, exist_ok=True)
    manifest["generated_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    write_jsonl(out / "items.jsonl", items)
    write_jsonl(out / "renderings.jsonl", renderings)
    (out / "sample_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("%s: %d comments, %d prompts" % (out, len(items), len(renderings)))
    print(json.dumps(manifest["funnel"], indent=2))


# ---------------------------------------------------------------- human labeling sheets

def stable_hash(*parts):
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()


def conversation_only(prompt):
    start = prompt.index("--- CONVERSATION ---") + len("--- CONVERSATION ---")
    return prompt[start:prompt.index("--- END ---")].strip()


def build_human_sheets(args, n=50, raters=7, min_gap=25):
    """Each rater labels the same 50 comments in all 4 conditions, split over 4 sessions.
    Comment i is shown to rater r in session s in condition (i + r + s) mod 4, shuffled within
    the session, with at least `min_gap` screens between two versions of one comment."""
    raters = ["member%d" % i for i in range(1, raters + 1)]
    items = [json.loads(line) for line in open(args.a_out / "items.jsonl", encoding="utf-8")]
    items.sort(key=lambda it: stable_hash("human", SEED, it["item_id"]))
    picked = sorted(items[:n], key=lambda it: it["item_id"])
    picked_ids = [it["item_id"] for it in picked]
    picked_set = set(picked_ids)

    renderings, transcript = [], {}
    for line in open(args.a_out / "renderings.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["item_id"] in picked_set:
            renderings.append(r)
            transcript[(r["item_id"], r["context_level"])] = conversation_only(r["prompt"])

    conditions = STUDY_A_CONDITIONS
    sheets, key_rows = {}, []
    for r, rater in enumerate(raters):
        rows, previous = [], None
        for s in range(len(conditions)):
            session = [(i, conditions[(i + r + s) % len(conditions)]) for i in range(n)]
            rng = random.Random(stable_hash("order", SEED, r, s))
            for _ in range(100000):
                rng.shuffle(session)
                if previous is None or all((n - previous[i]) + pos >= min_gap
                                           for pos, (i, _) in enumerate(session, 1)):
                    break
            else:
                raise SystemExit("could not keep %d screens between repeats" % min_gap)
            previous = {i: pos for pos, (i, _) in enumerate(session, 1)}
            for position, (i, condition) in enumerate(session, 1):
                item_id = picked_ids[i]
                order = s * n + position
                screen_id = "h" + stable_hash("screen", SEED, r, item_id, condition)[:8]
                rows.append({"rater": rater, "session": s + 1, "order": order, "screen_id": screen_id,
                             "conversation": transcript[(item_id, condition)],
                             **{task: "" for task in HUMAN_TASK_ORDER}})
                key_rows.append({"screen_id": screen_id, "rater": rater, "rater_index": r + 1,
                                 "session": s + 1, "order": order, "item_id": item_id,
                                 "context_level": condition, "first_view": s == 0})
        sheets[rater] = rows

    out = args.human_out
    (out / "sheets").mkdir(parents=True, exist_ok=True)
    fields = ["rater", "session", "order", "screen_id", "conversation"] + HUMAN_TASK_ORDER
    for rater, rows in sheets.items():
        with open(out / "sheets" / ("%s.csv" % rater), "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    with open(out / "key.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(key_rows[0]))
        writer.writeheader()
        writer.writerows(key_rows)
    write_jsonl(out / "renderings.jsonl", renderings)
    write_jsonl(out / "items.jsonl", picked)
    manifest = {
        "seed": SEED, "n_comments": n, "raters": raters, "conditions": conditions,
        "design": "rater r, comment i, session s -> condition (i + r + s) mod 4; shuffled within session",
        "first_view_conditions": dict(Counter(k["context_level"] for k in key_rows if k["first_view"])),
        "items_per_subreddit": dict(Counter(it["subreddit"] for it in picked).most_common()),
        "item_ids": picked_ids,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("%s: %d comments, %d raters, %d screens each" % (out, n, len(raters), n * len(conditions)))


# ---------------------------------------------------------------- main

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--study", choices=["a", "b", "human", "all"], default="all")
    parser.add_argument("--month-dir", type=Path, default=SCRATCH / "reddit_processed" / "2024_12")
    parser.add_argument("--a-out", type=Path, default=DATA / "data_test_1")
    parser.add_argument("--b-out", type=Path, default=DATA / "data_depth10")
    parser.add_argument("--human-out", type=Path, default=DATA / "data_human_1")
    parser.add_argument("--n", type=int, default=1000)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--memory", default="55GB")
    parser.add_argument("--temp", default=str(SCRATCH / "tmp" / "duckdb"))
    parser.add_argument("--overwrite", action="store_true", help="allow replacing existing output files")
    args = parser.parse_args()

    steps = {"a": [("a", args.a_out)], "b": [("b", args.b_out)], "human": [("human", args.human_out)],
             "all": [("a", args.a_out), ("b", args.b_out), ("human", args.human_out)]}[args.study]
    for _, out in steps:
        if (out / "items.jsonl").exists() and not args.overwrite:
            parser.error("%s already has a sample; pass --overwrite or choose another output folder" % out)

    for step, _ in steps:
        {"a": build_study_a, "b": build_study_b, "human": build_human_sheets}[step](args)


if __name__ == "__main__":
    main()
