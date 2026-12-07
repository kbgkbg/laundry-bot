#!/usr/bin/env bash
# Open-loop eval on all 8 v3 checkpoints (already downloaded).

set -uo pipefail
exec >> /tmp/v3_eval.log 2>&1
echo "================================================================"
echo "  v3 eval pipeline START: $(date)"
echo "================================================================"

cd /home/ese/Isaac-GR00T
source .venv/bin/activate

CKPT_DIR=/home/ese/Isaac-GR00T/checkpoints/lbot_towel_v3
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

  if [[ ! -d "$d" ]]; then
    echo "[skip] $d 없음"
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
