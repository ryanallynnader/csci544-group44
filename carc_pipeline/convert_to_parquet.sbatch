#!/bin/bash
#SBATCH --job-name=convert
#SBATCH --account=xiangren_1987
#SBATCH --partition=main
#SBATCH --time=4:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --output=convert_%j.out

# Reddit dump (.zst) -> Parquet. Takes about 100 minutes. Submit from carc_pipeline/:
#   sbatch convert_to_parquet.sbatch                              (December 2024, what we used)
#   sbatch --export=ALL,MONTH=2023-06 convert_to_parquet.sbatch   (any other month)
#   input : $SCRATCH_DIR/reddit_download_test/reddit/   (from download_reddit.sh)
#   output: $SCRATCH_DIR/reddit_processed/<YYYY_MM>/

set -euo pipefail
export SCRATCH_DIR="${SCRATCH_DIR:-/scratch2/$USER}"
MONTH="${MONTH:-2024-12}"

module purge
if [ -n "${CONDA_ENV:-}" ]; then   # conda environment (see notes.txt), else the cluster's Python
    module load conda
    eval "$(conda shell.bash hook)"
    conda activate "$CONDA_ENV"
    export PYTHONNOUSERSITE=1   # ignore packages in ~/.local, which would clash with the environment
else
    module load gcc/13.3.0 python/3.11.9
fi
export TMPDIR=$SCRATCH_DIR/tmp
mkdir -p "$TMPDIR"

python3 convert_to_parquet.py --month "$MONTH"
