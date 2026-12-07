#!/usr/bin/env bash
# Replay a recorded episode on the lbot follower side (no leader/joystick needed).
# Usage:
#   ./replay_lbot_dry_run.sh            # replays episode 0
#   EPISODE=2 ./replay_lbot_dry_run.sh  # replays episode 2

set -euo pipefail

REPO_ID="${REPO_ID:-kbgkbg1/lbot_dry_run}"
DATA_ROOT="${DATA_ROOT:-$HOME/lbot_datasets}"
EPISODE="${EPISODE:-0}"
FPS="${FPS:-30}"

ROBOT_PORT1="${ROBOT_PORT1:-/dev/lbot_follower_left}"
ROBOT_PORT2="${ROBOT_PORT2:-/dev/lbot_follower_right}"
ROBOT_ID="${ROBOT_ID:-my_lbot}"

echo "[replay] repo_id  = $REPO_ID"
echo "[replay] root     = $DATA_ROOT/$REPO_ID"
echo "[replay] episode  = $EPISODE @ ${FPS}fps"
echo "[replay] robot    = $ROBOT_PORT1 / $ROBOT_PORT2 (id=$ROBOT_ID)"

lerobot-replay \
  --robot.type=lbot \
  --robot.port1="$ROBOT_PORT1" \
  --robot.port2="$ROBOT_PORT2" \
  --robot.id="$ROBOT_ID" \
  --dataset.repo_id="$REPO_ID" \
  --dataset.root="$DATA_ROOT/$REPO_ID" \
  --dataset.episode="$EPISODE" \
  --dataset.fps="$FPS"
