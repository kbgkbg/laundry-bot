#!/usr/bin/env bash
# Bimanual towel-folding data collection on XLeRobot.
#
# One cycle = 4 episodes recorded in a SINGLE lerobot-record call (no
# disconnect/reconnect between phases). All 4 episodes inside one call share
# the same `--single_task` placeholder; ``relabel_phase_tasks.py`` rewrites
# per-episode task_index after recording.
#
#   ep 0 : bring a towel from the pile and place it on the table  (25s)
#   ep 1 : arrange the towel on the table                          (25s)
#   ep 2 : fold the towel                                          (25s)
#   ep 3 : place the folded towel into the box                     (25s)
#
# Default: 12 cycles × 4 phases = 48 episodes.
#
# Resume: if dataset already has N episodes and N % 4 == 0, picks up at cycle
#         N/4 + 1.  Refuses to resume mid-cycle.
#
# In-record keys (lerobot built-in):
#   →  (right arrow) : finish current episode / skip reset window
#   ←  (left arrow)  : discard current episode and rerecord
#   Esc              : abort the whole recording session
#
# Between phases (inside one cycle): lerobot's reset window — move the robot
# back to the home pose; press → when ready or wait for reset_time_s.
# Between cycles: bash prompt — refill pile / empty box, then ENTER.
#
# Hub push is disabled here; run huggingface-cli upload manually after the
# relabel step.

set -euo pipefail

# ---- user knobs ----
REPO_ID="${REPO_ID:-kbgkbg1/xle_towel_fold_test}"
NUM_CYCLES="${NUM_CYCLES:-12}"
FPS="${FPS:-30}"
DATA_ROOT="${DATA_ROOT:-$HOME/xle_datasets}"
EPISODE_TIME_S="${EPISODE_TIME_S:-25}"
RESET_TIME_S="${RESET_TIME_S:-8}"

# Phase tasks — also the canonical list the relabel script writes back.
# The first one is used as the placeholder during recording so lerobot does
# not register a 5th unused task entry.
PHASE_TASKS=(
  "bring a towel from the pile and place it on the table"
  "arrange the towel on the table"
  "fold the towel"
  "place the folded towel into the box"
)
PHASES_PER_CYCLE=${#PHASE_TASKS[@]}
PLACEHOLDER_TASK="${PHASE_TASKS[0]}"

# ---- hardware wiring ----
ROBOT_PORT1="${ROBOT_PORT1:-/dev/xle_follower_left}"
ROBOT_PORT2="${ROBOT_PORT2:-/dev/xle_follower_right}"
LEADER_LEFT_PORT="${LEADER_LEFT_PORT:-/dev/xle_leader_left}"
LEADER_RIGHT_PORT="${LEADER_RIGHT_PORT:-/dev/xle_leader_right}"
ROBOT_ID="${ROBOT_ID:-my_xle}"
TELEOP_ID="${TELEOP_ID:-leader}"

export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-dummy}"

mkdir -p "$DATA_ROOT"
DATASET_DIR="$DATA_ROOT/$REPO_ID"

TOTAL_EPISODES=$((NUM_CYCLES * PHASES_PER_CYCLE))

echo "=================================================="
echo "  XLeRobot bimanual towel-folding recording"
echo "=================================================="
echo "  repo_id    : $REPO_ID"
echo "  dataset    : $DATASET_DIR"
echo "  cycles     : $NUM_CYCLES (×$PHASES_PER_CYCLE phases = $TOTAL_EPISODES eps target)"
echo "  fps        : $FPS"
echo "  per phase  : ${EPISODE_TIME_S}s episode  + ${RESET_TIME_S}s reset"
echo "  placeholder: \"$PLACEHOLDER_TASK\""
echo "=================================================="

# ---- detect resume state ----
existing_episodes() {
  if [[ ! -f "$DATASET_DIR/meta/info.json" ]]; then
    echo 0
    return
  fi
  python -c "
import json, sys
from pathlib import Path
info = json.loads(Path('$DATASET_DIR/meta/info.json').read_text())
print(info.get('total_episodes', 0))
"
}

EXISTING=$(existing_episodes)

if (( EXISTING > 0 )); then
  if (( EXISTING % PHASES_PER_CYCLE != 0 )); then
    echo "[error] Existing dataset has $EXISTING episodes — not a multiple of $PHASES_PER_CYCLE."
    echo "        Refusing to resume mid-cycle. Either delete the dataset or"
    echo "        manually trim it back to a cycle boundary."
    exit 1
  fi
  CYCLES_DONE=$((EXISTING / PHASES_PER_CYCLE))
  if (( CYCLES_DONE >= NUM_CYCLES )); then
    echo "[done] $CYCLES_DONE cycles already recorded; target ($NUM_CYCLES) reached. Nothing to do."
    exit 0
  fi
  START_CYCLE=$((CYCLES_DONE + 1))
  echo "[resume] $EXISTING episodes / $CYCLES_DONE cycles done. Continuing at cycle $START_CYCLE."
else
  START_CYCLE=1
  echo "[fresh] No existing dataset. Starting at cycle 1."
fi

run_cycle() {
  local cycle="$1"
  local first_ep=$(( (cycle - 1) * PHASES_PER_CYCLE ))
  local resume_flag=""
  if (( cycle > 1 )); then
    resume_flag="--resume=true"
  fi

  echo
  echo "=================================================="
  echo "  CYCLE $cycle / $NUM_CYCLES   (episodes $first_ep..$((first_ep + PHASES_PER_CYCLE - 1)))"
  echo "=================================================="
  echo "  Phase order within this call:"
  for ((p=0; p<PHASES_PER_CYCLE; p++)); do
    echo "    phase $((p+1)): ${PHASE_TASKS[$p]}"
  done
  echo
  echo "  Reminder: between phases, lerobot pauses ${RESET_TIME_S}s — use that"
  echo "  window to return the robot to the home pose. Press → to skip early."
  echo

  if (( cycle > 1 )); then
    echo "[refill] Reset the scene: refill pile, empty box if needed, robot at home."
    read -rp "Press ENTER to start cycle $cycle (or Ctrl+C to stop). "
  fi

  lerobot-record \
    --robot.type=xlerobot \
    --robot.port1="$ROBOT_PORT1" \
    --robot.port2="$ROBOT_PORT2" \
    --robot.id="$ROBOT_ID" \
    --teleop.type=xle_leader \
    --teleop.left_arm_port="$LEADER_LEFT_PORT" \
    --teleop.right_arm_port="$LEADER_RIGHT_PORT" \
    --teleop.id="$TELEOP_ID" \
    --dataset.repo_id="$REPO_ID" \
    --dataset.root="$DATASET_DIR" \
    --dataset.single_task="$PLACEHOLDER_TASK" \
    --dataset.num_episodes="$PHASES_PER_CYCLE" \
    --dataset.episode_time_s="$EPISODE_TIME_S" \
    --dataset.reset_time_s="$RESET_TIME_S" \
    --dataset.fps="$FPS" \
    --dataset.push_to_hub=false \
    --display_data=true \
    $resume_flag
}

for ((cycle=START_CYCLE; cycle<=NUM_CYCLES; cycle++)); do
  run_cycle "$cycle"
done

echo
echo "=================================================="
echo "  Recording complete: $TOTAL_EPISODES episodes target in $DATASET_DIR"
echo "=================================================="
echo
echo "Next step — relabel per-episode tasks (episode_index % 4 → phase):"
echo "  python ~/relabel_phase_tasks.py $DATASET_DIR"
echo
echo "Then upload manually:"
echo "  huggingface-cli upload $REPO_ID $DATASET_DIR --repo-type=dataset --private"
