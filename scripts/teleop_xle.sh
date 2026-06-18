#!/usr/bin/env bash
# Bimanual teleop session for XLeRobot — no dataset recording.
# Use this to test calibration, camera framing, and motor smoothness
# before kicking off a full recording run.
#
# Override via env vars, e.g.:
#   FPS=20 ./teleop_xle.sh
#   ROBOT_PORT1=/dev/ttyACM0 ./teleop_xle.sh

set -euo pipefail

# ---- knobs ----
FPS="${FPS:-30}"

# ---- hardware wiring (matches record_xle_dry_run.sh) ----
ROBOT_PORT1="${ROBOT_PORT1:-/dev/xle_follower_left}"    # left follower arm + head motors
ROBOT_PORT2="${ROBOT_PORT2:-/dev/xle_follower_right}"   # right follower arm + base wheels
LEADER_LEFT_PORT="${LEADER_LEFT_PORT:-/dev/xle_leader_left}"
LEADER_RIGHT_PORT="${LEADER_RIGHT_PORT:-/dev/xle_leader_right}"
ROBOT_ID="${ROBOT_ID:-my_xle}"
TELEOP_ID="${TELEOP_ID:-leader}"

# pygame needs this in headless terminals; harmless otherwise.
export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-dummy}"

echo "[teleop] robot ports  = $ROBOT_PORT1 / $ROBOT_PORT2 (id=$ROBOT_ID)"
echo "[teleop] leader ports = L:$LEADER_LEFT_PORT  R:$LEADER_RIGHT_PORT (id=$TELEOP_ID)"
echo "[teleop] fps          = $FPS"
echo "[teleop] press Ctrl+C to stop."

lerobot-teleoperate \
  --robot.type=xlerobot \
  --robot.port1="$ROBOT_PORT1" \
  --robot.port2="$ROBOT_PORT2" \
  --robot.id="$ROBOT_ID" \
  --teleop.type=xle_leader \
  --teleop.left_arm_port="$LEADER_LEFT_PORT" \
  --teleop.right_arm_port="$LEADER_RIGHT_PORT" \
  --teleop.id="$TELEOP_ID" \
  --fps="$FPS" \
  --display_data=true
