#!/bin/bash
# download the 7 open-weight models from Hugging Face (about 300 GB in total).
#
# Run on the CARC transfer node, never on a login or compute node:
#   ssh <you>@hpc-transfer1.usc.edu
#   tmux new -s models
#   bash download_models.sh
#
# Before the first run:
#   pip install --user -U huggingface_hub     (gives the `hf` command)
#   hf auth login                             (paste a Hugging Face token)
#   Accept the license on the model page for Llama 3.1 8B and Gemma 3 27B (they are gated).
#
# Output: one folder per model in $SCRATCH_DIR (the folder names label.py expects).

set -euo pipefail
SCRATCH_DIR="${SCRATCH_DIR:-/scratch2/$USER}"
export HF_HOME=$SCRATCH_DIR/hf_cache

download() {   # download <Hugging Face repo> <folder name> [extra hf options]
    local repo=$1 folder=$2; shift 2
    echo "$(date '+%H:%M') $repo -> $SCRATCH_DIR/$folder"
    hf download "$repo" --local-dir "$SCRATCH_DIR/$folder" "$@"
}

download Qwen/Qwen2.5-7B-Instruct                        qwen25_7b_instruct             # 15 GB
download meta-llama/Llama-3.1-8B-Instruct                llama_3point1_8b_instruct      # 15 GB, gated
download mistralai/Mistral-Small-3.2-24B-Instruct-2506   mistral_small32_24b_instruct   --exclude "consolidated.safetensors"  # 48 GB
download google/gemma-3-27b-it                           gemma3_27b_it                  # 52 GB, gated
download Qwen/Qwen2.5-72B-Instruct-AWQ                   qwen25_72b_instruct_awq        # 41 GB
download casperhansen/llama-3.3-70b-instruct-awq         llama33_70b_instruct_awq       # 40 GB
download RedHatAI/Llama-3.3-70B-Instruct-FP8-dynamic     llama33_70b_instruct_fp8       # 72 GB

echo "$(date '+%H:%M') all models downloaded"
