"""convert one month of the Reddit dump (RS_/RC_ .zst files) into Parquet tables.

Reads both files one line at a time and writes in batches, so nothing has to fit in memory.

  input : $SCRATCH_DIR/reddit_download_test/reddit/{submissions/RS_2024-12.zst, comments/RC_2024-12.zst}
  output: $SCRATCH_DIR/reddit_processed/2024_12/{posts,comments}/*.parquet

Needs: pip install --user zstandard pyarrow orjson

Usage:
  python convert_to_parquet.py
  python convert_to_parquet.py --limit 100000 --out /some/test/folder   (quick test)
"""
import argparse
import getpass
import io
import json
import os
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import zstandard as zstd

try:
    import orjson
    load_json = orjson.loads
except ImportError:
    load_json = json.loads

SCRATCH = Path(os.environ.get("SCRATCH_DIR", "/scratch2/" + getpass.getuser()))
REDDIT = "https://www.reddit.com"

POSTS_SCHEMA = pa.schema([
    ("post_id", pa.string()), ("subreddit_id", pa.string()), ("subreddit", pa.string()),
    ("title", pa.string()), ("selftext", pa.string()), ("author", pa.string()),
    ("created_utc", pa.int64()), ("retrieved_on", pa.int64()), ("permalink", pa.string()),
    ("reddit_url", pa.string()), ("url", pa.string()), ("score", pa.int64()), ("num_comments", pa.int64()),
])
COMMENTS_SCHEMA = pa.schema([
    ("comment_id", pa.string()), ("post_id", pa.string()), ("parent_id", pa.string()),
    ("subreddit_id", pa.string()), ("subreddit", pa.string()), ("author", pa.string()),
    ("body", pa.string()), ("created_utc", pa.int64()), ("retrieved_on", pa.int64()),
    ("permalink", pa.string()), ("reddit_url", pa.string()), ("score", pa.int64()),
])


def read_records(path, limit=None):
    """One dict per line. The dumps need a large zstd window and span several zstd frames."""
    bad = 0
    count = 0
    decompressor = zstd.ZstdDecompressor(max_window_size=2 ** 31)
    with path.open("rb") as raw, decompressor.stream_reader(raw, read_across_frames=True) as stream:
        for line in io.TextIOWrapper(stream, encoding="utf-8", errors="replace"):
            if not line.strip():
                continue
            try:
                record = load_json(line)
            except ValueError:
                bad += 1
                continue
            if not isinstance(record, dict):
                bad += 1
                continue
            yield record
            count += 1
            if limit and count >= limit:
                break
    if bad:
        print("  %d unreadable lines skipped in %s" % (bad, path.name))


def text(value):
    """Keeps "[deleted]" and "[removed]" as they are; a missing field becomes None."""
    if value is None:
        return None
    return value if isinstance(value, str) else str(value)


def epoch(value):
    """Timestamps are int, str or float depending on the month; stored as whole seconds."""
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def number(value):
    """Scores and counts, tolerating str and float encodings."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def full_id(prefix, value):
    if not value:
        return None
    value = str(value)
    return value if value.startswith(prefix) else prefix + value


def bare_id(value):
    if not value:
        return None
    value = str(value)
    return value[3:] if value[:3] in ("t1_", "t3_", "t5_") else value


def retrieved(record):
    return epoch(record.get("retrieved_on") if "retrieved_on" in record else record.get("retrieved_utc"))


def link_from_permalink(permalink):
    if not permalink:
        return None
    if permalink.startswith(("http://", "https://")):
        return permalink
    return REDDIT + "/" + permalink.lstrip("/")


def post_url(permalink, subreddit, post_id):
    link = link_from_permalink(permalink)
    if link:
        return link
    post = bare_id(post_id)
    if not post:
        return None
    return "%s/r/%s/comments/%s/" % (REDDIT, subreddit, post) if subreddit else "%s/comments/%s/" % (REDDIT, post)


def comment_url(permalink, subreddit, post_id, comment_id):
    """Old comments have no permalink; "_" stands in for the post's title slug."""
    link = link_from_permalink(permalink)
    if link:
        return link
    post, comment = bare_id(post_id), bare_id(comment_id)
    if not (post and comment):
        return None
    if subreddit:
        return "%s/r/%s/comments/%s/_/%s/" % (REDDIT, subreddit, post, comment)
    return "%s/comments/%s/_/%s/" % (REDDIT, post, comment)


def post_row(r):
    post_id = full_id("t3_", r.get("id"))
    subreddit, permalink = text(r.get("subreddit")), text(r.get("permalink"))
    return (post_id, text(r.get("subreddit_id")), subreddit, text(r.get("title")), text(r.get("selftext")),
            text(r.get("author")), epoch(r.get("created_utc")), retrieved(r), permalink,
            post_url(permalink, subreddit, post_id), text(r.get("url")), number(r.get("score")),
            number(r.get("num_comments")))


def comment_row(r):
    comment_id, post_id = full_id("t1_", r.get("id")), full_id("t3_", r.get("link_id"))
    subreddit, permalink = text(r.get("subreddit")), text(r.get("permalink"))
    return (comment_id, post_id, text(r.get("parent_id")), text(r.get("subreddit_id")), subreddit,
            text(r.get("author")), text(r.get("body")), epoch(r.get("created_utc")), retrieved(r), permalink,
            comment_url(permalink, subreddit, post_id, comment_id), number(r.get("score")))


def convert(source, out_dir, name, schema, make_row, batch_rows, part_rows, limit):
    """Writes <out_dir>/<name>-part-00000.parquet, ... with part_rows rows per file."""
    out_dir.mkdir(parents=True, exist_ok=True)
    columns = [field.name for field in schema]
    buffer, writer, part, in_part, total = [], None, 0, 0, 0
    started = time.time()

    def flush():
        nonlocal buffer, writer, part, in_part, total
        if not buffer:
            return
        if writer is None:
            writer = pq.ParquetWriter(out_dir / ("%s-part-%05d.parquet" % (name, part)), schema, compression="zstd")
            part += 1
        writer.write_table(pa.table({c: [row[i] for row in buffer] for i, c in enumerate(columns)}, schema=schema))
        total += len(buffer)
        in_part += len(buffer)
        buffer = []
        if in_part >= part_rows:
            writer.close()
            writer, in_part = None, 0

    for record in read_records(source, limit):
        buffer.append(make_row(record))
        if len(buffer) >= batch_rows:
            flush()
            if total % 5_000_000 == 0:
                print("  %s: %s rows, %.0f rows/s" % (name, f"{total:,}", total / (time.time() - started)), flush=True)
    flush()
    if writer is not None:
        writer.close()
    if part == 0:  # empty month: still write one empty file so the folder is a readable dataset
        pq.write_table(pa.table({c: [] for c in columns}, schema=schema),
                       out_dir / ("%s-part-00000.parquet" % name), compression="zstd")
    print("%s: %s rows in %.1f min -> %s" % (name, f"{total:,}", (time.time() - started) / 60, out_dir), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--month", default="2024-12")
    parser.add_argument("--root", type=Path, default=SCRATCH / "reddit_download_test" / "reddit")
    parser.add_argument("--out", type=Path, default=SCRATCH / "reddit_processed")
    parser.add_argument("--batch-rows", type=int, default=200_000)
    parser.add_argument("--part-rows", type=int, default=10_000_000)
    parser.add_argument("--limit", type=int, help="only the first N lines of each file (for testing)")
    args = parser.parse_args()

    destination = args.out / args.month.replace("-", "_")
    convert(args.root / "submissions" / ("RS_%s.zst" % args.month), destination / "posts", "posts",
            POSTS_SCHEMA, post_row, args.batch_rows, args.part_rows, args.limit)
    convert(args.root / "comments" / ("RC_%s.zst" % args.month), destination / "comments", "comments",
            COMMENTS_SCHEMA, comment_row, args.batch_rows, args.part_rows, args.limit)


if __name__ == "__main__":
    main()
