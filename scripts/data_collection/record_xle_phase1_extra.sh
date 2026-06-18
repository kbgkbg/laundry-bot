#!/usr/bin/env bash
# Phase-1-only "arrange" recording for XLeRobot bimanual towel-fold.
#
# Unlike record_xle_towel_fold.sh (4-phase cycles), this script records N
# stand-alone episodes that are all phase 1 ("arrange the towel on the table").
# Used to top up the weakest phase in the model without re-recording full cycles.
#
# All N episodes are recorded in a SINGLE lerobot-record call. Lerobot will
# look up the --single_task string in meta/tasks.parquet — since the cyclic
# relabel already placed "arrange..." at task_index 1, every new episode gets
# task_index 1 automatically. NO post-processing relabel needed.
#
#   *** DO NOT run relabel_phase_tasks.py after this script. ***
#   relabel rewrites task_index = episode_index % 4, which would corrupt the
#   non-cyclic phase-1 episodes added here.
#
# Resume: --resume=true is always set. NUM_EPISODES is the number of episodes
# to ADD in this call (not a global target). To finish a partial run, set
# NUM_EPISODES=<remaining> on resume.
#
# No cycle-boundary check here — phase-1 episodes are stand-alone, so the
# total episode count after this script does not need to be a multiple of 4.
#
# In-record keys (lerobot built-in):
#   →  finish current episode / skip reset window
#   ←  discard current episode and rerecord
#   Esc abort

set -euo pipefail

# ---- user knobs ----
REPO_ID="${REPO_ID:-kbgkbg1/xle_towel_fold_test}"
NUM_EPISODES="${NUM_EPISODES:-31}"
FPS="${FPS:-30}"
DATA_ROOT="${DATA_ROOT:-$HOME/xle_datasets}"
EPISODE_TIME_S="${EPISODE_TIME_S:-25}"
RESET_TIME_S="${RESET_TIME_S:-8}"

PHASE1_TASK="arrange the towel on the table"

# ---- hardware wiring ----
ROBOT_PORT1="${ROBOT_PORT1:-/dev/xle_follower_left}"
ROBOT_PORT2="${ROBOT_PORT2:-/dev/xle_follower_right}"
LEADER_LEFT_PORT="${LEADER_LEFT_PORT:-/dev/xle_leader_left}"
LEADER_RIGHT_PORT="${LEADER_RIGHT_PORT:-/dev/xle_leader_right}"
ROBOT_ID="${ROBOT_ID:-my_xle}"
TELEOP_ID="${TELEOP_ID:-leader}"

export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-dummy}"

DATASET_DIR="$DATA_ROOT/$REPO_ID"

if [[ ! -f "$DATASET_DIR/meta/info.json" ]]; then
  echo "[error] No existing dataset at $DATASET_DIR — this script only adds to an existing dataset."
  exit 1
fi

EXISTING=$(python -c "
import json
print(json.loads(open('$DATASET_DIR/meta/info.json').read())['total_episodes'])
")

echo "=================================================="
echo "  XLeRobot phase-1 ARRANGE recording"
echo "=================================================="
echo "  repo_id    : $REPO_ID"
echo "  dataset    : $DATASET_DIR"
echo "  existing   : $EXISTING episodes"
echo "  adding     : $NUM_EPISODES phase-1 episodes (this call)"
echo "  final      : $((EXISTING + NUM_EPISODES)) total after this run"
echo "  task       : \"$PHASE1_TASK\"  (task_index 1)"
echo "  per ep     : ${EPISODE_TIME_S}s episode + ${RESET_TIME_S}s reset"
echo "=================================================="
echo
echo "Between episodes: ${RESET_TIME_S}s reset window — set up next arrange scenario"
echo "(place towel in varied crumpled/folded states on the table) then press →"
echo "to start the next ep."
echo
read -rp "Press ENTER when ready (Ctrl+C to abort). "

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
  --dataset.single_task="$PHASE1_TASK" \
  --dataset.num_episodes="$NUM_EPISODES" \
  --dataset.episode_time_s="$EPISODE_TIME_S" \
  --dataset.reset_time_s="$RESET_TIME_S" \
  --dataset.fps="$FPS" \
  --dataset.push_to_hub=false \
  --display_data=true \
  --resume=true

echo
echo "=================================================="
echo "  Recording complete."
echo "=================================================="
echo
echo "[IMPORTANT] Do NOT run relabel_phase_tasks.py on this dataset."
echo "            relabel rewrites task_index = episode_index % 4, which would"
echo "            corrupt these phase-1 arrange episodes."
echo
echo "Upload to HF:"
echo "  hf upload $REPO_ID $DATASET_DIR --repo-type=dataset --private \\"
echo "    --commit-message \"add $NUM_EPISODES phase-1 arrange episodes\""
