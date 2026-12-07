#!/usr/bin/env bash
# Download v3 checkpoints (weights only) + run open-loop eval on all 8.
# Designed to run as a single background task — no user intervention needed.

set -uo pipefail
exec >> /tmp/v3_pipeline.log 2>&1
echo "================================================================"
echo "  v3 pipeline START: $(date)"
echo "================================================================"

cd /home/ese/Isaac-GR00T
source .venv/bin/activate
export HF_HUB_ENABLE_HF_TRANSFER=1

CKPT_DIR=/home/ese/Isaac-GR00T/checkpoints/lbot_towel_v3

# ---- step 1: download (with resume support) ----
echo "[step 1/2] Downloading checkpoints (weights-only)..."
hf download kbgkbg1/lbot_towel_v3 \
  --exclude "**/optimizer.pt" "**/scheduler.pt" "**/rng_state.pth" \
  --local-dir "$CKPT_DIR"
DL_EXIT=$?
echo "Download exit code: $DL_EXIT"

if [[ $DL_EXIT -ne 0 ]]; then
  echo "FATAL: download failed, aborting"
  exit 1
fi

# Verify all 8 checkpoints present
echo ""
echo "Verifying downloads..."
ALL_OK=1
for step in 34000 36000 38000 40000 42000 44000 46000 48000; do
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

# ---- step 2: open-loop eval on each ----
echo ""
echo "[step 2/2] Running open-loop eval on 8 checkpoints..."
echo ""

OUT=/home/ese/eval_results_v3
mkdir -p "$OUT"
SUM="$OUT/summary.txt"
echo "checkpoint avg_MSE avg_MAE" > "$SUM"

DATASET=/home/ese/lbot_datasets/kbgkbg1/lbot_towel_fold_100_v2
TRAJ_IDS="0 1 2 3 100 101 102 103"

for step in 34000 36000 38000 40000 42000 44000 46000 48000; do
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
echo "  ALL 8 CHECKPOINTS DONE  $(date)"
echo "================================================================"
cat "$SUM"
echo ""
echo "Best checkpoint (lowest MSE):"
tail -n +2 "$SUM" | grep -v '\- \-' | sort -k2 -n | head -1
