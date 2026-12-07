#!/usr/bin/env bash
# Wait for each checkpoint download to finish, then run open-loop eval.
# Extracts avg MSE/MAE per checkpoint into /home/ese/eval_results/summary.txt.

set -uo pipefail
cd /home/ese/Isaac-GR00T
source .venv/bin/activate

OUT=/home/ese/eval_results
mkdir -p "$OUT"
SUM="$OUT/summary.txt"
: > "$SUM"
echo "checkpoint avg_MSE avg_MAE" > "$SUM"

DATASET=/home/ese/lbot_datasets/kbgkbg1/lbot_towel_fold_100_v2
TRAJ_IDS="0 1 2 3 100 101 102 103"

wait_for_ckpt() {
  local step=$1
  local d=/home/ese/Isaac-GR00T/checkpoints/lbot_towel_v2_ckpt${step}
  while true; do
    if [[ -f "$d/model-00003-of-00003.safetensors" ]]; then
      # also wait until no .incomplete files exist
      local incomplete=$(find "$d" -name "*.incomplete" 2>/dev/null | wc -l)
      if (( incomplete == 0 )); then
        return 0
      fi
    fi
    sleep 30
  done
}

for step in 20000 24000 28000 32000 36000 40000; do
  echo "================================================================"
  echo "  ckpt-${step}"
  echo "================================================================"
  wait_for_ckpt "$step"
  d=/home/ese/Isaac-GR00T/checkpoints/lbot_towel_v2_ckpt${step}
  log="$OUT/ckpt${step}.log"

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
echo "===== ALL CHECKPOINTS SUMMARY ====="
cat "$SUM"
