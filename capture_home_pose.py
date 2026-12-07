#!/usr/bin/env python
"""Capture the current lbot state as the inference home pose.

Run this once while the robot is in the desired home/middle pose. The script
reads all 17 state values (arms + head + base) and writes them to a JSON file
that ``eval_lbot.py`` later uses to return the robot to home between phases.

Base velocities are forced to 0 in the saved file even if read noise gives
near-zero readings; we never want the base to drift during a home reset.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from lerobot.robots.lbot import LbotConfig
from lerobot.robots.lbot import Lbot


ARM_AND_HEAD_KEYS = [
    "left_arm_shoulder_pan.pos",
    "left_arm_shoulder_lift.pos",
    "left_arm_elbow_flex.pos",
    "left_arm_wrist_flex.pos",
    "left_arm_wrist_roll.pos",
    "left_arm_gripper.pos",
    "right_arm_shoulder_pan.pos",
    "right_arm_shoulder_lift.pos",
    "right_arm_elbow_flex.pos",
    "right_arm_wrist_flex.pos",
    "right_arm_wrist_roll.pos",
    "right_arm_gripper.pos",
    "head_motor_1.pos",
    "head_motor_2.pos",
]
BASE_VEL_KEYS = ["x.vel", "y.vel", "theta.vel"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--robot-port1", default="/dev/lbot_follower_left")
    ap.add_argument("--robot-port2", default="/dev/lbot_follower_right")
    ap.add_argument("--robot-id", default="my_lbot")
    ap.add_argument("--output", default="/home/ese/lbot_home_pose.json")
    args = ap.parse_args()

    cfg = LbotConfig(
        port1=args.robot_port1,
        port2=args.robot_port2,
        id=args.robot_id,
    )
    robot = Lbot(cfg)
    robot.connect(calibrate=False)
    try:
        obs = robot.get_observation()
        pose = {k: float(obs[k]) for k in ARM_AND_HEAD_KEYS}
        for k in BASE_VEL_KEYS:
            pose[k] = 0.0

        Path(args.output).write_text(json.dumps(pose, indent=2))
        print(f"Saved {len(pose)} keys to {args.output}")
        for k in ARM_AND_HEAD_KEYS:
            print(f"  {k:35s} = {pose[k]:+.3f}")
    finally:
        robot.disconnect()


if __name__ == "__main__":
    main()
