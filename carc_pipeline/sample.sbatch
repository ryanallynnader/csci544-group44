#!/bin/bash
#SBATCH --job-name=sample
#SBATCH --account=xiangren_1987
#SBATCH --partition=main
#SBATCH --time=2:00:00
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --output=sample_%j.out

# study A, study B and the human sheets. No GPU. Submit from carc_pipeline/:
#   sbatch sample.sbatch
#   input : $SCRATCH_DIR/reddit_processed/2024_12/   (from step 3)
#   output: <group folder>/data/data_test_1, data_depth10, data_human_1
# It refuses to replace samples that already exist. To write somewhere else:
#   sbatch --export=ALL,OUT_ROOT=/some/folder sample.sbatch

set -euo pipefail
export SCRATCH_DIR="${SCRATCH_DIR:-/scratch2/$USER}"
OUT_ROOT="${OUT_ROOT:-$(realpath ../../data)}"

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
mkdir -p "$TMPDIR/duckdb"

python3 sample.py --study all \
    --a-out "$OUT_ROOT/data_test_1" \
    --b-out "$OUT_ROOT/data_depth10" \
    --human-out "$OUT_ROOT/data_human_1" \
    --threads 8 --memory 55GB
