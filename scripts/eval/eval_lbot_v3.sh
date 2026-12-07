#!/usr/bin/env bash
# Open-loop eval for all 8 v3 checkpoints (34000~48000, step 2000)
# Outputs avg MSE/MAE per checkpoint to /home/ese/eval_results_v3/summary.txt

set -uo pipefail
cd /home/ese/Isaac-GR00T
source .venv/bin/activate

OUT=/home/ese/eval_results_v3
mkdir -p "$OUT"
SUM="$OUT/summary.txt"
echo "checkpoint avg_MSE avg_MAE" > "$SUM"

DATASET=/home/ese/lbot_datasets/kbgkbg1/lbot_towel_fold_100_v2
TRAJ_IDS="0 1 2 3 100 101 102 103"
CKPT_DIR=/home/ese/Isaac-GR00T/checkpoints/lbot_towel_v3

for step in 34000 36000 38000 40000 42000 44000 46000 48000; do
  d="$CKPT_DIR/checkpoint-${step}"
  log="$OUT/ckpt${step}.log"

  echo "================================================================"
  echo "  ckpt-${step}"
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

  mse=$(grep "Average MSE" "$log" | tail -1 | awk -F': ' '{print $NF}')
  mae=$(grep "Average MAE" "$log" | tail -1 | awk -F': ' '{print $NF}')
  echo "checkpoint-${step}  MSE=${mse}  MAE=${mae}"
  echo "ckpt-${step} ${mse} ${mae}" >> "$SUM"
done

echo
echo "===== ALL V3 CHECKPOINTS SUMMARY ====="
cat "$SUM"
