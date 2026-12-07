#!/usr/bin/env bash
# Sequential v5 eval: download each checkpoint, eval, delete, keep only log.
# Designed to run unattended.

set -uo pipefail
exec >> /tmp/v5_eval.log 2>&1
echo "================================================================"
echo "  v5 sequential eval START: $(date)"
echo "================================================================"

cd /home/ese/Isaac-GR00T
source .venv/bin/activate
export HF_HUB_ENABLE_HF_TRANSFER=1

CKPT_DIR=/home/ese/Isaac-GR00T/checkpoints/lbot_towel_v5
DATASET=/home/ese/lbot_datasets/kbgkbg1/lbot_towel_fold_100_v2
TRAJ_IDS="0 1 2 3 100 101 102 103"

OUT=/home/ese/eval_results_v5
mkdir -p "$OUT"
SUM="$OUT/summary.txt"
echo "checkpoint avg_MSE avg_MAE" > "$SUM"

# Ensure modality.json exists
if [[ ! -f "$DATASET/meta/modality.json" ]]; then
  echo "[setup] Downloading missing modality.json..."
  hf download kbgkbg1/lbot_towel_fold_100_v2 \
    --repo-type=dataset \
    --include "meta/modality.json" \
    --local-dir "$DATASET"
fi

# Get list of all v5 checkpoints from HF
echo "[setup] Querying HF for v5 checkpoints..."
STEPS=$(python -c "
from huggingface_hub import HfApi
files = HfApi().list_repo_files('kbgkbg1/lbot_towel_v5', repo_type='model')
ckpts = sorted(set(int(f.split('/')[0].split('-')[1]) for f in files if f.startswith('checkpoint-')))
print(' '.join(str(s) for s in ckpts))
")
echo "[setup] Found checkpoints: $STEPS"

mkdir -p "$CKPT_DIR"

for step in $STEPS; do
  d="$CKPT_DIR/checkpoint-${step}"
  log="$OUT/ckpt${step}.log"

  echo ""
  echo "================================================================"
  echo "  ckpt-${step}  $(date)"
  echo "================================================================"

  # 1. Download (weights only)
  echo "[1/3] Downloading checkpoint-${step} (weights only)..."
  DL_START=$(date +%s)
  hf download kbgkbg1/lbot_towel_v5 \
    --include "checkpoint-${step}/*" \
    --exclude "**/optimizer.pt" "**/scheduler.pt" "**/rng_state.pth" \
    --local-dir "$CKPT_DIR" \
    > /tmp/v5_dl_${step}.log 2>&1
  DL_EXIT=$?
  DL_TIME=$(($(date +%s) - DL_START))
  echo "  download: ${DL_TIME}s, exit=$DL_EXIT"
  if [[ $DL_EXIT -ne 0 ]]; then
    echo "  FAIL: download error"
    echo "ckpt-${step} - -" >> "$SUM"
    rm -rf "$d"
    continue
  fi

  # Sanity check
  count=$(ls "$d"/*.safetensors 2>/dev/null | wc -l)
  size=$(du -sh "$d" 2>/dev/null | awk '{print $1}')
  echo "  size: $size, safetensors: $count"
  if [[ $count -eq 0 ]]; then
    echo "  FAIL: no safetensors"
    echo "ckpt-${step} - -" >> "$SUM"
    rm -rf "$d"
    continue
  fi

  # 2. Eval
  echo "[2/3] Running open-loop eval..."
  EV_START=$(date +%s)
  python -m gr00t.eval.open_loop_eval \
    --model-path "$d" \
    --dataset-path "$DATASET" \
    --embodiment-tag new_embodiment \
    --traj-ids $TRAJ_IDS \
    --steps 200 \
    --action-horizon 16 \
    > "$log" 2>&1
  EV_EXIT=$?
  EV_TIME=$(($(date +%s) - EV_START))
  echo "  eval: ${EV_TIME}s, exit=$EV_EXIT"

  mse=$(grep "Average MSE" "$log" | tail -1 | awk -F': ' '{print $NF}')
  mae=$(grep "Average MAE" "$log" | tail -1 | awk -F': ' '{print $NF}')

  if [[ -z "$mse" ]]; then
    echo "  WARN: failed to extract MSE"
    echo "ckpt-${step} - -" >> "$SUM"
  else
    echo "  MSE=${mse}  MAE=${mae}"
    echo "ckpt-${step} ${mse} ${mae}" >> "$SUM"
  fi

  # 3. Delete checkpoint (keep only log)
  echo "[3/3] Deleting checkpoint dir to free disk..."
  rm -rf "$d"
  rm -rf "$CKPT_DIR"/.cache 2>/dev/null
  df_avail=$(df -h /home/ese | awk 'NR==2 {print $4}')
  echo "  disk free: $df_avail"
done

echo ""
echo "================================================================"
echo "  ALL DONE  $(date)"
echo "================================================================"
cat "$SUM"
echo ""
echo "Best by MSE:"
tail -n +2 "$SUM" | grep -v '\- \-' | sort -k2 -n | head -1
echo "Best by MAE:"
tail -n +2 "$SUM" | grep -v '\- \-' | sort -k3 -n | head -1
