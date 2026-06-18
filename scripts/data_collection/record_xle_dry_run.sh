#!/usr/bin/env bash
# Dry-run data collection for XLeRobot (5 episodes, local only, no Hub push).
# After recording, convert v3 -> v2 for GR00T N1.6:
#   python ~/Isaac-GR00T/scripts/lerobot_conversion/convert_v3_to_v2.py --root "$DATA_ROOT/$REPO_ID"

set -euo pipefail

# ---- user knobs ----
REPO_ID="${REPO_ID:-kbgkbg1/xle_dry_run}"
TASK="${TASK:-fold the towel}"
NUM_EPISODES="${NUM_EPISODES:-1}"
EPISODE_TIME_S="${EPISODE_TIME_S:-30}"
RESET_TIME_S="${RESET_TIME_S:-5}"
FPS="${FPS:-30}"
DATA_ROOT="${DATA_ROOT:-$HOME/xle_datasets}"

# ---- hardware wiring (edit if ports shuffle) ----
ROBOT_PORT1="${ROBOT_PORT1:-/dev/xle_follower_left}"   # left follower arm + head motors
ROBOT_PORT2="${ROBOT_PORT2:-/dev/xle_follower_right}"  # right follower arm + base wheels
LEADER_LEFT_PORT="${LEADER_LEFT_PORT:-/dev/xle_leader_left}"
LEADER_RIGHT_PORT="${LEADER_RIGHT_PORT:-/dev/xle_leader_right}"
ROBOT_ID="${ROBOT_ID:-my_xle}"
TELEOP_ID="${TELEOP_ID:-leader}"

# pygame needs this in a headless session; harmless otherwise.
export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-dummy}"

mkdir -p "$DATA_ROOT"

echo "[record] repo_id      = $REPO_ID"
echo "[record] root         = $DATA_ROOT"
echo "[record] episodes     = $NUM_EPISODES x ${EPISODE_TIME_S}s (reset ${RESET_TIME_S}s) @ ${FPS}fps"
echo "[record] task         = \"$TASK\""
echo "[record] robot ports  = $ROBOT_PORT1 / $ROBOT_PORT2 (id=$ROBOT_ID)"
echo "[record] leader ports = L:$LEADER_LEFT_PORT  R:$LEADER_RIGHT_PORT (id=$TELEOP_ID)"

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
  --dataset.root="$DATA_ROOT/$REPO_ID" \
  --dataset.single_task="$TASK" \
  --dataset.num_episodes="$NUM_EPISODES" \
  --dataset.episode_time_s="$EPISODE_TIME_S" \
  --dataset.reset_time_s="$RESET_TIME_S" \
  --dataset.fps="$FPS" \
  --dataset.push_to_hub=true \
  --dataset.private=true \
  --display_data=true
