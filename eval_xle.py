#!/usr/bin/env python
"""Real-robot inference for XLeRobot with phase-based instruction switching.

The dataset was recorded with each cycle split into 4 phases (bring / arrange /
fold / place). This driver:
  1. Connects to the robot.
  2. Loads the GR00T fine-tuned checkpoint via ``Gr00tPolicy`` (in-process, no
     ZMQ server).
  3. For each phase: returns the robot to the saved home pose, then runs a
     receding-horizon control loop that feeds the current observation + the
     phase-specific language instruction to the policy.
  4. Advances phase when its timer elapses or the user requests it.

Run ``capture_home_pose.py`` first while the robot is in the home pose so
this script can resync between phases.

Keyboard controls during run (type the letter then Enter):
    n   - advance to next phase immediately
    q   - quit cleanly (returns to home before disconnect)
    Ctrl+C also works (robot disconnect is in a finally block)

The 12-DOF model output drives the two arms + grippers. Head motors and base
velocities are held at home values (the head stays still, the base does not
move). If you want the base to move, you need a separately trained policy.
"""

from __future__ import annotations

import argparse
import json
import logging
import select
import sys
import threading
import time
from pathlib import Path

import numpy as np
import torch

from gr00t.data.embodiment_tags import EmbodimentTag
from gr00t.policy.gr00t_policy import Gr00tPolicy

from lerobot.robots.xlerobot.config_xlerobot import XLerobotConfig
from lerobot.robots.xlerobot.xlerobot import XLerobot


logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s")
log = logging.getLogger("eval_xle")


# Phase text must match tasks.jsonl exactly (no paraphrase training).
PHASES = [
    "bring a towel from the pile and place it on the table",
    "arrange the towel on the table",
    "fold the towel",
    "place the folded towel into the box",
]

# 12-DOF state/action keys consumed by the model — matches xle_data_config.py.
LEFT_ARM_KEYS = [
    "left_arm_shoulder_pan.pos",
    "left_arm_shoulder_lift.pos",
    "left_arm_elbow_flex.pos",
    "left_arm_wrist_flex.pos",
    "left_arm_wrist_roll.pos",
]
LEFT_GRIPPER_KEY = "left_arm_gripper.pos"
RIGHT_ARM_KEYS = [
    "right_arm_shoulder_pan.pos",
    "right_arm_shoulder_lift.pos",
    "right_arm_elbow_flex.pos",
    "right_arm_wrist_flex.pos",
    "right_arm_wrist_roll.pos",
]
RIGHT_GRIPPER_KEY = "right_arm_gripper.pos"

# Keys the model does NOT predict — pinned to home pose values during inference.
HEAD_KEYS = ["head_motor_1.pos", "head_motor_2.pos"]
BASE_KEYS = ["x.vel", "y.vel", "theta.vel"]

CAMERA_KEYS = ["head", "left_wrist", "right_wrist"]


def add_batch_time_dims(obs: dict) -> dict:
    """Recursively add a leading dim, matching GR00T's (B=1, T=1, ...) layout."""
    for k, v in obs.items():
        if isinstance(v, np.ndarray):
            obs[k] = v[np.newaxis, ...]
        elif isinstance(v, dict):
            obs[k] = add_batch_time_dims(v)
        else:
            obs[k] = [v]
    return obs


def obs_to_policy_inputs(robot_obs: dict, task_text: str) -> dict:
    state = {
        "left_arm": np.array([robot_obs[k] for k in LEFT_ARM_KEYS], dtype=np.float32),
        "left_gripper": np.array([robot_obs[LEFT_GRIPPER_KEY]], dtype=np.float32),
        "right_arm": np.array([robot_obs[k] for k in RIGHT_ARM_KEYS], dtype=np.float32),
        "right_gripper": np.array([robot_obs[RIGHT_GRIPPER_KEY]], dtype=np.float32),
    }
    video = {k: robot_obs[k] for k in CAMERA_KEYS}
    language = {"annotation.human.task_description": task_text}

    model_obs = {"video": video, "state": state, "language": language}
    # Twice = add B then T dims.
    model_obs = add_batch_time_dims(model_obs)
    model_obs = add_batch_time_dims(model_obs)
    return model_obs


def decode_action_chunk(chunk: dict, t: int, home_pose: dict) -> dict:
    """Pack model action[t] into the full 17-key action dict.

    The 5 non-model keys (head + base) are pinned to home values so the
    head stays still and the base does not move.
    """
    left_arm = chunk["left_arm"][0][t]
    left_grip = chunk["left_gripper"][0][t]
    right_arm = chunk["right_arm"][0][t]
    right_grip = chunk["right_gripper"][0][t]

    action: dict = {}
    for i, k in enumerate(LEFT_ARM_KEYS):
        action[k] = float(left_arm[i])
    action[LEFT_GRIPPER_KEY] = float(left_grip[0])
    for i, k in enumerate(RIGHT_ARM_KEYS):
        action[k] = float(right_arm[i])
    action[RIGHT_GRIPPER_KEY] = float(right_grip[0])
    for k in HEAD_KEYS:
        action[k] = float(home_pose.get(k, 0.0))
    for k in BASE_KEYS:
        action[k] = 0.0
    return action


class InputPoller:
    """Combined stdin + joystick input poller.

    - Joystick X button (Xbox: button 0, PS: cross) → emits 'n' (advance phase)
    - Joystick B button (Xbox: button 1, PS: circle) → emits 'r' (retry current phase)
    - stdin 'q'+Enter → emits 'q' (quit)
    - stdin 'n'/'r'+Enter also work as fallback if no joystick.
    """

    def __init__(self, x_button_index: int = 0, b_button_index: int = 1) -> None:
        self.pending: list[str] = []
        self._stop = threading.Event()
        self.x_button_index = x_button_index
        self.b_button_index = b_button_index

        # Joystick init (best-effort)
        self.joy = None
        try:
            import os as _os
            _os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
            import pygame
            pygame.init()
            pygame.joystick.init()
            self._pygame = pygame
            if pygame.joystick.get_count() > 0:
                self.joy = pygame.joystick.Joystick(0)
                self.joy.init()
                log.info(f"Joystick detected: {self.joy.get_name()} ({self.joy.get_numbuttons()} buttons)")
            else:
                log.warning("No joystick detected — falling back to 'n'/'r'+Enter.")
        except Exception as e:
            log.warning(f"Joystick init failed ({e}) — using keyboard only.")

        # Threads
        self._t_kb = threading.Thread(target=self._kb_loop, daemon=True)
        self._t_kb.start()
        if self.joy is not None:
            self._t_js = threading.Thread(target=self._js_loop, daemon=True)
            self._t_js.start()

    def _kb_loop(self) -> None:
        while not self._stop.is_set():
            r, _, _ = select.select([sys.stdin], [], [], 0.1)
            if r:
                line = sys.stdin.readline().strip()
                if line:
                    self.pending.append(line)

    def _js_loop(self) -> None:
        prev_x = False
        prev_b = False
        while not self._stop.is_set():
            try:
                self._pygame.event.pump()
                x = bool(self.joy.get_button(self.x_button_index))
                b = bool(self.joy.get_button(self.b_button_index))
                if x and not prev_x:
                    self.pending.append("n")  # rising edge — advance
                if b and not prev_b:
                    self.pending.append("r")  # rising edge — retry
                prev_x = x
                prev_b = b
            except Exception as e:
                log.warning(f"Joystick poll error: {e}")
                break
            time.sleep(0.03)

    def get(self) -> str | None:
        return self.pending.pop(0) if self.pending else None

    def peek(self) -> str | None:
        return self.pending[0] if self.pending else None

    def stop(self) -> None:
        self._stop.set()


class MotionMonitor:
    """Detects when the robot has been near-stationary for some duration.

    Used to auto-advance phase when the model 'thinks' the task is done
    (i.e. stops issuing meaningful motion commands).
    """

    # Joints used for stillness detection: 12-DOF arm/gripper state.
    _JOINT_KEYS = (
        LEFT_ARM_KEYS + [LEFT_GRIPPER_KEY] + RIGHT_ARM_KEYS + [RIGHT_GRIPPER_KEY]
    )

    def __init__(self, window_s: float = 3.0, threshold: float = 1.0) -> None:
        self.window_s = window_s
        self.threshold = threshold
        self.history: list[tuple[float, np.ndarray]] = []

    def reset(self) -> None:
        self.history.clear()

    def update(self, obs: dict) -> None:
        state = np.array([float(obs[k]) for k in self._JOINT_KEYS], dtype=np.float32)
        now = time.time()
        self.history.append((now, state))
        # Prune older than window.
        self.history = [(t, s) for t, s in self.history if now - t <= self.window_s]

    def is_stationary(self) -> bool:
        if len(self.history) < 2:
            return False
        # Need a full window of data.
        if self.history[-1][0] - self.history[0][0] < self.window_s * 0.95:
            return False
        states = np.stack([s for _, s in self.history], axis=0)
        per_joint_range = states.max(axis=0) - states.min(axis=0)
        return bool(per_joint_range.max() < self.threshold)


def go_to_home(robot, home_pose: dict, duration_s: float = 2.5, fps: int = 30) -> None:
    """Smoothly interpolate every motor from current position to home."""
    log.info("Returning to home pose ...")
    obs = robot.get_observation()
    start = {k: float(obs[k]) for k in home_pose if not k.endswith(".vel") and k in obs}

    steps = max(int(duration_s * fps), 1)
    for i in range(1, steps + 1):
        alpha = i / steps
        cmd = {}
        for k, target in home_pose.items():
            if k in start:
                cmd[k] = (1 - alpha) * start[k] + alpha * target
            else:
                cmd[k] = float(target)
        for bk in BASE_KEYS:
            cmd[bk] = 0.0
        robot.send_action(cmd)
        time.sleep(1.0 / fps)
    log.info("Home pose reached.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model-path",
        default="/home/ese/Isaac-GR00T/checkpoints/xle_towel_v5/checkpoint-30000",
    )
    parser.add_argument(
        "--home-pose-path",
        default="/home/ese/xle_home_pose.json",
    )
    parser.add_argument("--phase-time-s", type=float, default=999.0)
    parser.add_argument("--action-horizon", type=int, default=8,
                        help="Steps from each 16-step chunk to execute before re-inferencing.")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--robot-port1", default="/dev/xle_follower_left")
    parser.add_argument("--robot-port2", default="/dev/xle_follower_right")
    parser.add_argument("--robot-id", default="my_xle")
    parser.add_argument("--start-phase", type=int, default=0,
                        help="Phase index to start from (0..3). Useful for re-runs.")
    parser.add_argument("--trt-engine-path", default=None,
                        help="Directory containing TRT engines built via build_trt_pipeline.py. "
                             "If set, replaces PyTorch modules with TRT engines for fast inference.")
    # Joystick / input
    parser.add_argument("--x-button-index", type=int, default=0,
                        help="Joystick button index for 'next phase'. Xbox X=0, PS Cross=0 (varies).")
    parser.add_argument("--b-button-index", type=int, default=1,
                        help="Joystick button index for 'retry phase'. Xbox B=1, PS Circle=1 (varies).")
    # Auto-advance — detect when robot stops moving (model considers task done)
    parser.add_argument("--auto-advance", action="store_true", default=True,
                        help="Auto-advance to next phase when robot is stationary (default ON).")
    parser.add_argument("--no-auto-advance", dest="auto_advance", action="store_false",
                        help="Disable auto-advance.")
    parser.add_argument("--auto-advance-window-s", type=float, default=3.0,
                        help="Stationary detection window (seconds).")
    parser.add_argument("--auto-advance-threshold", type=float, default=1.0,
                        help="Max joint motion (in motor units) within the window to be 'stationary'.")
    parser.add_argument("--auto-advance-min-phase-s", type=float, default=60.0,
                        help="Minimum phase duration before auto-advance can trigger.")
    args = parser.parse_args()

    if not Path(args.home_pose_path).exists():
        raise SystemExit(
            f"Home pose file not found: {args.home_pose_path}\n"
            f"Run capture_home_pose.py first while the robot is in the home pose."
        )
    home_pose = json.loads(Path(args.home_pose_path).read_text())
    log.info(f"Loaded home pose: {args.home_pose_path}")

    log.info(f"Loading model from {args.model_path} ...")
    policy = Gr00tPolicy(
        embodiment_tag=EmbodimentTag.NEW_EMBODIMENT,
        model_path=args.model_path,
        device="cuda" if torch.cuda.is_available() else "cpu",
    )
    log.info("Policy loaded.")

    if args.trt_engine_path is not None:
        log.info(f"Enabling TRT full-pipeline mode with engines at {args.trt_engine_path} ...")
        sys.path.insert(0, "/home/ese/Isaac-GR00T/scripts/deployment")
        from trt_model_forward import setup_tensorrt_engines
        setup_tensorrt_engines(policy, args.trt_engine_path, mode="n17_full_pipeline")
        log.info("TRT engines loaded.")

    cfg = XLerobotConfig(
        port1=args.robot_port1,
        port2=args.robot_port2,
        id=args.robot_id,
    )
    robot = XLerobot(cfg)
    robot.connect(calibrate=False)
    log.info("Robot connected.")

    keys = InputPoller(
        x_button_index=args.x_button_index,
        b_button_index=args.b_button_index,
    )
    monitor = MotionMonitor(
        window_s=args.auto_advance_window_s,
        threshold=args.auto_advance_threshold,
    )
    log.info(
        "Controls — X button: advance phase | B button: retry current phase | "
        "'n'/'r'+Enter: keyboard fallback | 'q'+Enter: quit"
    )
    if args.auto_advance:
        log.info(
            f"Auto-advance: ON (window={args.auto_advance_window_s}s, "
            f"threshold={args.auto_advance_threshold}, "
            f"min_phase={args.auto_advance_min_phase_s}s)"
        )
    else:
        log.info("Auto-advance: DISABLED")

    quit_now = False
    phase_idx = args.start_phase % len(PHASES)
    cycle_count = 0
    try:
        while not quit_now:
            log.info("=" * 60)
            log.info(
                f"  Cycle {cycle_count} | Phase {phase_idx + 1}/{len(PHASES)} (idx {phase_idx})"
            )
            log.info(f"  Task: \"{PHASES[phase_idx]}\"")
            log.info("=" * 60)

            go_to_home(robot, home_pose, duration_s=2.5, fps=args.fps)
            time.sleep(0.5)
            monitor.reset()

            phase_start = time.time()
            last_status_t = phase_start
            retry_phase = False
            while True:
                k = keys.get()
                if k == "n":
                    log.info(f"→ NEXT PHASE (X button) — leaving phase {phase_idx}")
                    break
                if k == "r":
                    log.info(f"→ RETRY PHASE (B button) — restarting phase {phase_idx}")
                    retry_phase = True
                    break
                if k == "q":
                    log.info("→ quit (user)")
                    quit_now = True
                    break
                if time.time() - phase_start >= args.phase_time_s:
                    log.info("→ phase time elapsed")
                    break
                if (args.auto_advance
                        and time.time() - phase_start >= args.auto_advance_min_phase_s
                        and monitor.is_stationary()):
                    log.info(
                        f"→ AUTO-ADVANCE (robot stationary for "
                        f"{args.auto_advance_window_s:.1f}s)"
                    )
                    break

                # Persistent status line (every 0.1s, overwrites same line)
                if time.time() - last_status_t >= 0.1:
                    elapsed = time.time() - phase_start
                    phase_names = ["BRING", "ARRANGE", "FOLD", "PLACE"]
                    sys.stdout.write(
                        f"\r>>> Cycle {cycle_count} | Phase {phase_idx + 1}/{len(PHASES)} "
                        f"= {phase_names[phase_idx]:<8} | elapsed {elapsed:5.1f}s "
                    )
                    sys.stdout.flush()
                    last_status_t = time.time()

                obs = robot.get_observation()
                monitor.update(obs)
                model_input = obs_to_policy_inputs(obs, PHASES[phase_idx])
                action_chunk, _ = policy.get_action(model_input)

                for t in range(args.action_horizon):
                    tic = time.time()
                    cmd = decode_action_chunk(action_chunk, t, home_pose)
                    robot.send_action(cmd)
                    elapsed = time.time() - tic
                    if elapsed < 1.0 / args.fps:
                        time.sleep(1.0 / args.fps - elapsed)
                    if keys.peek() in ("n", "r", "q"):
                        break
            if quit_now:
                break

            if retry_phase:
                # Don't advance — same phase next iteration.
                continue

            # Advance — cyclic: phase 3 → phase 0 → phase 1 → ...
            phase_idx = (phase_idx + 1) % len(PHASES)
            if phase_idx == args.start_phase % len(PHASES):
                cycle_count += 1
                log.info(
                    f"=== Completed cycle {cycle_count - 1}, "
                    f"starting cycle {cycle_count} ==="
                )

        log.info("Returning to home before exit ...")
        go_to_home(robot, home_pose, duration_s=2.5, fps=args.fps)
    finally:
        keys.stop()
        try:
            robot.disconnect()
        except Exception as exc:
            log.warning(f"disconnect error: {exc}")
        log.info("Done.")


if __name__ == "__main__":
    main()
