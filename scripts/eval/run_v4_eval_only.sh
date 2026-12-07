#!/usr/bin/env bash
# Open-loop eval on all 4 v4 checkpoints (already downloaded).

set -uo pipefail
exec >> /tmp/v4_eval.log 2>&1
echo "================================================================"
echo "  v4 eval pipeline START: $(date)"
echo "================================================================"

cd /home/ese/Isaac-GR00T
source .venv/bin/activate

CKPT_DIR=/home/ese/Isaac-GR00T/checkpoints/lbot_towel_v4
DATASET=/home/ese/lbot_datasets/kbgkbg1/lbot_towel_fold_100_v2
TRAJ_IDS="0 1 2 3 100 101 102 103"

OUT=/home/ese/eval_results_v4
mkdir -p "$OUT"
SUM="$OUT/summary.txt"
echo "checkpoint avg_MSE avg_MAE" > "$SUM"

# ensure modality.json
if [[ ! -f "$DATASET/meta/modality.json" ]]; then
  echo "Downloading missing modality.json..."
  HF_HUB_ENABLE_HF_TRANSFER=1 hf download kbgkbg1/lbot_towel_fold_100_v2 \
    --repo-type=dataset \
    --include "meta/modality.json" \
    --local-dir "$DATASET"
fi

for step in 5000 6000 7000 8000; do
  d="$CKPT_DIR/checkpoint-${step}"
  log="$OUT/ckpt${step}.log"

  echo "================================================================"
  echo "  ckpt-${step}  ($(date))"
  echo "================================================================"

  if [[ ! -d "$d" ]]; then
    echo "[skip] $d missing"
    echo "ckpt-${step} - -" >> "$SUM"
    continue
  fi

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
    echo "  WARN: failed (exit=$EVAL_EXIT), see $log"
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
