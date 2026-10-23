#!/bin/bash
#SBATCH --job-name=label
#SBATCH --account=xiangren_1987
#SBATCH --partition=gpu
#SBATCH --gres=gpu:2
#SBATCH --constraint=a40|a100|l40s
#SBATCH --time=12:00:00
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --output=label_%x_%j.out

# label one study with one open model on the GPU. Submit from carc_pipeline/:
#   sbatch --job-name=gemma --export=ALL,MODEL=gemma27,STUDY=a label.sbatch
#   sbatch --job-name=qwen  --export=ALL,MODEL=qwen,STUDY=b --gres=gpu:1 label.sbatch
#
#   input  : $DATA_ROOT/data_test_1/renderings.jsonl (STUDY=a, 16,000 prompts)
#            $DATA_ROOT/data_depth10/renderings.jsonl (STUDY=b, 44,000 longer prompts)
#   weights: $SCRATCH_DIR/<model folder>   (from download_models.sh)
#   output : $DATA_ROOT/labels/study_<a|b>/<MODEL>.jsonl  (or OUT=...)
#
# qwen and llama (7B/8B) need only 1 GPU. The API models need no GPU: run label.py on any computer.
# If a job hits the time limit, submit it again; it continues where it stopped.
#
# Quick test that writes to its own file (5 comments = 80 prompts):
#   sbatch --export=ALL,MODEL=qwen,STUDY=a,ITEMS=5,OUT=test_qwen.jsonl --gres=gpu:1 --time=0:30:00 label.sbatch

set -euo pipefail
MODEL="${MODEL:?set MODEL, e.g. --export=ALL,MODEL=qwen,STUDY=a}"
STUDY="${STUDY:?set STUDY to a or b}"
export SCRATCH_DIR="${SCRATCH_DIR:-/scratch2/$USER}"
DATA_ROOT="${DATA_ROOT:-$(realpath ../../data)}"   # <group folder>/data

OUT="${OUT:-$DATA_ROOT/labels/study_$STUDY/$MODEL.jsonl}"
EXTRA=""
[ -n "${ITEMS:-}" ] && EXTRA="--items $ITEMS"

if [ "$STUDY" = a ]; then
    RENDERINGS=$DATA_ROOT/data_test_1/renderings.jsonl; MAXLEN=4096
else
    RENDERINGS=$DATA_ROOT/data_depth10/renderings.jsonl; MAXLEN=8192
fi

module purge
if [ -n "${CONDA_ENV:-}" ]; then   # conda environment (see notes.txt), else the cluster's Python
    module load conda
    eval "$(conda shell.bash hook)"
    conda activate "$CONDA_ENV"
    export PYTHONNOUSERSITE=1   # ignore packages in ~/.local, which would clash with the environment
else
    module load gcc/13.3.0 python/3.11.9
fi
export VLLM_USE_FLASHINFER_SAMPLER=0
export TMPDIR=$SCRATCH_DIR/tmp
export HF_HOME=$SCRATCH_DIR/hf_cache
export VLLM_CACHE_ROOT=$SCRATCH_DIR/vllm_cache
mkdir -p "$TMPDIR"

echo "model $MODEL, study $STUDY, $(hostname), $(nvidia-smi --query-gpu=name --format=csv,noheader | paste -sd,)"
python3 label.py --model "$MODEL" --renderings "$RENDERINGS" \
    --out "$OUT" --max-model-len "$MAXLEN" $EXTRA
