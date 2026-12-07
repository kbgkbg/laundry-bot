#!/usr/bin/env bash
# Download v4 checkpoints (weights only) + run open-loop eval on all 4 (5000~8000).
# Single-shot pipeline — no user intervention.

set -uo pipefail
exec >> /tmp/v4_pipeline.log 2>&1
echo "================================================================"
echo "  v4 pipeline START: $(date)"
echo "================================================================"

cd /home/ese/Isaac-GR00T
source .venv/bin/activate
export HF_HUB_ENABLE_HF_TRANSFER=1

CKPT_DIR=/home/ese/Isaac-GR00T/checkpoints/lbot_towel_v4
DATASET=/home/ese/lbot_datasets/kbgkbg1/lbot_towel_fold_100_v2

# ---- step 1: ensure modality.json exists ----
if [[ ! -f "$DATASET/meta/modality.json" ]]; then
  echo "[step 1a/3] Downloading missing modality.json..."
  hf download kbgkbg1/lbot_towel_fold_100_v2 \
    --repo-type=dataset \
    --include "meta/modality.json" \
    --local-dir "$DATASET"
fi

# ---- step 2: download checkpoints ----
echo ""
echo "[step 1/3] Downloading v4 checkpoints (weights only)..."
hf download kbgkbg1/lbot_towel_v4 \
  --exclude "**/optimizer.pt" "**/scheduler.pt" "**/rng_state.pth" \
  --local-dir "$CKPT_DIR"
DL_EXIT=$?
echo "Download exit code: $DL_EXIT"

if [[ $DL_EXIT -ne 0 ]]; then
  echo "FATAL: download failed"
  exit 1
fi

echo ""
echo "[step 2/3] Verifying downloads..."
ALL_OK=1
for step in 5000 6000 7000 8000; do
  d="$CKPT_DIR/checkpoint-${step}"
  count=$(ls "$d"/*.safetensors 2>/dev/null | wc -l)
  size=$(du -sh "$d" 2>/dev/null | awk '{print $1}')
  echo "  ckpt-${step}: ${count} safetensors, ${size}"
  if [[ $count -eq 0 ]]; then
    ALL_OK=0
  fi
done
if [[ $ALL_OK -eq 0 ]]; then
  echo "FATAL: some checkpoints missing safetensors"
  exit 1
fi

# ---- step 3: open-loop eval ----
echo ""
echo "[step 3/3] Running open-loop eval on 4 checkpoints..."
echo ""

OUT=/home/ese/eval_results_v4
mkdir -p "$OUT"
SUM="$OUT/summary.txt"
echo "checkpoint avg_MSE avg_MAE" > "$SUM"

TRAJ_IDS="0 1 2 3 100 101 102 103"

for step in 5000 6000 7000 8000; do
  d="$CKPT_DIR/checkpoint-${step}"
  log="$OUT/ckpt${step}.log"

  echo "================================================================"
  echo "  ckpt-${step}  ($(date))"
  echo "================================================================"

  python -m gr00t.eval.open_loop_eval \
    --model-path "$d" \
    --dataset-path "$DATASET" \
    --embodiment-tag new_embodiment \
    --traj-ids $TRAJ_IDS \
    --steps 200 \
    --action-horizon 16 \
    > "$log" 2>&1
  EVAL_EXIT=$?

  mse=$(grep "Average MSE" "$log" | tail -1 | awk -F': ' '{print $NF}')
  mae=$(grep "Average MAE" "$log" | tail -1 | awk -F': ' '{print $NF}')

  if [[ -z "$mse" ]]; then
    echo "  WARN: failed to extract MSE (exit=$EVAL_EXIT), see $log"
    echo "ckpt-${step} - -" >> "$SUM"
  else
    echo "  MSE=${mse}  MAE=${mae}"
    echo "ckpt-${step} ${mse} ${mae}" >> "$SUM"
  fi
done

echo ""
echo "================================================================"
echo "  ALL 4 V4 CHECKPOINTS DONE  $(date)"
echo "================================================================"
cat "$SUM"
echo ""
echo "Best checkpoint (lowest MSE):"
tail -n +2 "$SUM" | grep -v '\- \-' | sort -k2 -n | head -1
