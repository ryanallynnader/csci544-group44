#!/bin/bash
# download the whole Arctic Shift / Pushshift Reddit torrent: every month of comments
# (2005-12 .. 2024-12) and posts (2005-06 .. 2024-12), 464 files, 3.1 TB. Any month can then be
# converted with step 3 (--month YYYY-MM). Our studies use 2024-12.
#   https://academictorrents.com/details/ba051999301b109eab37d16f027b3f49ade2de13
#
# Run on the CARC transfer node, never on a login or compute node. Check first that your
# scratch folder has 3.2 TB free (myquota). Takes a day or more.
#   ssh <you>@hpc-transfer1.usc.edu
#   tmux new -s reddit
#   bash download_reddit.sh
#   (Ctrl+B then D to leave it running; tmux attach -t reddit to check on it)
# If it stops, run it again: finished pieces are kept and it continues.
#
# Output: $SCRATCH_DIR/reddit_download_test/reddit/comments/RC_YYYY-MM.zst
#         $SCRATCH_DIR/reddit_download_test/reddit/submissions/RS_YYYY-MM.zst

set -euo pipefail
SCRATCH_DIR="${SCRATCH_DIR:-/scratch2/$USER}"
DEST=$SCRATCH_DIR/reddit_download_test
TORRENT=ba051999301b109eab37d16f027b3f49ade2de13

mkdir -p "$DEST"
cd "$DEST"
[ -f $TORRENT.torrent ] || wget -O $TORRENT.torrent https://academictorrents.com/download/$TORRENT.torrent

# aria2c is the torrent client. Install it once into a small conda environment if it is missing.
if ! command -v aria2c >/dev/null; then
    source /etc/profile.d/modules.sh 2>/dev/null || true
    module load conda
    [ -x "$SCRATCH_DIR/envs/aria2/bin/aria2c" ] || mamba create -y -p "$SCRATCH_DIR/envs/aria2" -c conda-forge aria2
    export PATH="$SCRATCH_DIR/envs/aria2/bin:$PATH"
fi

aria2c --show-files $TORRENT.torrent > file_list.txt   # list of all 464 files and sizes
aria2c --seed-time=0 --file-allocation=none --continue=true --dir="$DEST" $TORRENT.torrent

echo "done: $(ls reddit/comments | wc -l) comment files, $(ls reddit/submissions | wc -l) post files"
