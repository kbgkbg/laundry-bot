#!/usr/bin/env bash
# Install the lbot robot class into the active lerobot environment.
#
#   conda activate lerobot
#   bash scripts/install_lbot.sh
#
# 1. Copies robots/lbot/ into <lerobot>/robots/lbot/
# 2. Copies an existing calibration file to the lbot name (optional, see OLD_CALIB)
# 3. Lists the places in lerobot that import other custom robots, so `lbot` can be
#    registered the same way for the lerobot-record / lerobot-teleoperate CLIs.

set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
LEROBOT_DIR="$(python -c 'import lerobot, os; print(os.path.dirname(lerobot.__file__))')"
CALIB_ROOT="${HF_LEROBOT_CALIBRATION:-$HOME/.cache/huggingface/lerobot/calibration}/robots"
ROBOT_ID="${ROBOT_ID:-my_lbot}"
OLD_CALIB="${OLD_CALIB:-}"   # e.g. OLD_CALIB=$CALIB_ROOT/<old_name>/<old_id>.json

echo "[1/3] lerobot found at: $LEROBOT_DIR"
mkdir -p "$LEROBOT_DIR/robots/lbot"
cp "$REPO_DIR"/robots/lbot/*.py "$LEROBOT_DIR/robots/lbot/"
python -c "from lerobot.robots.lbot import Lbot, LbotConfig; print('      import OK')"

echo "[2/3] calibration"
mkdir -p "$CALIB_ROOT/lbot"
if [[ -n "$OLD_CALIB" && -f "$OLD_CALIB" ]]; then
  cp "$OLD_CALIB" "$CALIB_ROOT/lbot/$ROBOT_ID.json"
  echo "      copied $OLD_CALIB -> $CALIB_ROOT/lbot/$ROBOT_ID.json"
else
  echo "      existing files:"; ls "$CALIB_ROOT"/*/*.json 2>/dev/null | sed 's/^/        /' || true
  echo "      re-run with OLD_CALIB=<one of the above> to reuse it (motor names are identical)"
fi

echo "[3/3] CLI registration — files that import robot packages by name:"
grep -rln --include=*.py "robots import\|make_robot_from_config" "$LEROBOT_DIR" | sed 's/^/        /'
echo "      Add 'lbot' next to the other robot imports there so --robot.type=lbot is recognised."
