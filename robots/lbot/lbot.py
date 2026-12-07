"""lbot: bimanual mobile robot for laundry-bot.

Two SO-101 follower arms, a 2-DoF head and a LeKiwi omniwheel base. Every servo
is a Feetech STS3215, daisy-chained on two serial buses:

    port1: left arm (ID 1-6) -> head (ID 7-8)
    port2: right arm (ID 1-6) -> base wheels (ID 7-9)

Arms and head run in position mode, the wheels in velocity mode. Base
kinematics (body velocity <-> wheel speed) come from LeRobot's LeKiwi.

Observation / action keys:
    {left,right}_arm_{shoulder_pan,shoulder_lift,elbow_flex,wrist_flex,wrist_roll,gripper}.pos
    head_motor_{1,2}.pos
    x.vel, y.vel, theta.vel
    + one image per configured camera
"""

import logging
import time
from functools import cached_property
from typing import Any

from lerobot.cameras.utils import make_cameras_from_configs
from lerobot.motors import Motor, MotorCalibration, MotorNormMode
from lerobot.motors.feetech import FeetechMotorsBus, OperatingMode
from lerobot.robots.lekiwi.lekiwi import LeKiwi
from lerobot.robots.robot import Robot
from lerobot.robots.utils import ensure_safe_goal_position
from lerobot.utils.errors import DeviceAlreadyConnectedError, DeviceNotConnectedError

from .config_lbot import LbotConfig

logger = logging.getLogger(__name__)

ARM_JOINTS = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"]
WHEELS = ["base_left_wheel", "base_back_wheel", "base_right_wheel"]


def _bus_layout() -> dict[str, list[tuple[str, int, str]]]:
    """(motor name, servo ID, group) for each bus, in daisy-chain order."""
    left = [(f"left_arm_{j}", i + 1, "arm") for i, j in enumerate(ARM_JOINTS)]
    right = [(f"right_arm_{j}", i + 1, "arm") for i, j in enumerate(ARM_JOINTS)]
    head = [("head_motor_1", 7, "head"), ("head_motor_2", 8, "head")]
    base = [(w, 7 + i, "wheel") for i, w in enumerate(WHEELS)]
    return {"port1": left + head, "port2": right + base}


class Lbot(Robot):
    config_class = LbotConfig
    name = "lbot"

    def __init__(self, config: LbotConfig):
        super().__init__(config)
        self.config = config
        body_norm = MotorNormMode.DEGREES if config.use_degrees else MotorNormMode.RANGE_M100_100

        self.buses: dict[str, FeetechMotorsBus] = {}
        self.groups: dict[str, list[str]] = {"arm": [], "head": [], "wheel": []}
        self.bus_of: dict[str, str] = {}

        for port_key, motors in _bus_layout().items():
            spec = {}
            for name, motor_id, group in motors:
                if group == "wheel":
                    norm = MotorNormMode.RANGE_M100_100
                elif name.endswith("gripper"):
                    norm = MotorNormMode.RANGE_0_100
                else:
                    norm = body_norm
                spec[name] = Motor(motor_id, "sts3215", norm)
                self.groups[group].append(name)
                self.bus_of[name] = port_key
            calib = {k: v for k, v in self.calibration.items() if k in spec}
            self.buses[port_key] = FeetechMotorsBus(
                port=getattr(config, port_key), motors=spec, calibration=calib
            )

        self.cameras = make_cameras_from_configs(config.cameras)

    # ------------------------------------------------------------------ features
    @property
    def _motor_ft(self) -> dict[str, type]:
        pos = [f"{m}.pos" for m in self.groups["arm"] + self.groups["head"]]
        return dict.fromkeys(pos + ["x.vel", "y.vel", "theta.vel"], float)

    @property
    def _cameras_ft(self) -> dict[str, tuple]:
        return {k: (c.height, c.width, 3) for k, c in self.config.cameras.items()}

    @cached_property
    def observation_features(self) -> dict[str, type | tuple]:
        return {**self._motor_ft, **self._cameras_ft}

    @cached_property
    def action_features(self) -> dict[str, type]:
        return self._motor_ft

    # ---------------------------------------------------------------- connection
    @property
    def is_connected(self) -> bool:
        return all(b.is_connected for b in self.buses.values()) and all(
            c.is_connected for c in self.cameras.values()
        )

    @property
    def is_calibrated(self) -> bool:
        return all(b.is_calibrated for b in self.buses.values())

    def connect(self, calibrate: bool = True) -> None:
        if self.is_connected:
            raise DeviceAlreadyConnectedError(f"{self} already connected")

        for bus in self.buses.values():
            bus.connect()

        if self.calibration:
            # Saved calibration exists: push it to the servos.
            for bus in self.buses.values():
                bus.write_calibration({k: v for k, v in self.calibration.items() if k in bus.motors})
        elif calibrate:
            self.calibrate()

        for cam in self.cameras.values():
            cam.connect()

        self.configure()
        logger.info(f"{self} connected.")

    def calibrate(self) -> None:
        logger.info(f"Running calibration of {self}")
        calibration: dict[str, MotorCalibration] = {}

        for port_key, bus in self.buses.items():
            joints = [m for m in bus.motors if not m.startswith("base_")]
            wheels = [m for m in bus.motors if m.startswith("base_")]

            bus.disable_torque(joints)
            for m in joints:
                bus.write("Operating_Mode", m, OperatingMode.POSITION.value)

            input(f"[{port_key}] Move {joints[0]}..{joints[-1]} to the middle of their range, then press ENTER...")
            offsets = bus.set_half_turn_homings(joints)
            print(f"[{port_key}] Move every joint through its full range. Press ENTER to stop...")
            mins, maxes = bus.record_ranges_of_motion(joints)

            for m in wheels:  # continuous rotation
                offsets[m], mins[m], maxes[m] = 0, 0, 4095

            bus_calib = {
                m: MotorCalibration(
                    id=motor.id, drive_mode=0, homing_offset=offsets[m],
                    range_min=mins[m], range_max=maxes[m],
                )
                for m, motor in bus.motors.items()
            }
            bus.write_calibration(bus_calib)
            calibration.update(bus_calib)

        self.calibration = calibration
        self._save_calibration()
        print("Calibration saved to", self.calibration_fpath)

    def configure(self) -> None:
        cfg = self.config
        for bus in self.buses.values():
            bus.disable_torque()
            bus.configure_motors()
            for m in bus.motors:
                if m.startswith("base_"):
                    bus.write("Operating_Mode", m, OperatingMode.VELOCITY.value)
                    continue
                bus.write("Operating_Mode", m, OperatingMode.POSITION.value)
                bus.write("P_Coefficient", m, cfg.p_coefficient)
                bus.write("I_Coefficient", m, cfg.i_coefficient)
                bus.write("D_Coefficient", m, cfg.d_coefficient)
            bus.enable_torque()

    def setup_motors(self) -> None:
        """Assign servo IDs one at a time, from the end of each daisy chain."""
        for bus in self.buses.values():
            for m in reversed(list(bus.motors)):
                input(f"Connect the controller board to '{m}' only and press ENTER.")
                bus.setup_motor(m)
                print(f"'{m}' ID set to {bus.motors[m].id}")

    # --------------------------------------------------------------- base helpers
    # The base is a LeKiwi, so its omniwheel kinematics come straight from LeRobot's LeKiwi.
    def _body_to_wheel(self, x: float, y: float, theta_degps: float) -> dict[str, int]:
        """Body velocity (m/s, m/s, deg/s) -> raw wheel speed commands."""
        c = self.config
        return LeKiwi._body_to_wheel_raw(LeKiwi, x, y, theta_degps, c.wheel_radius, c.base_radius, c.max_wheel_raw)

    def _wheel_to_body(self, wheel_raw: dict[str, int]) -> dict[str, float]:
        """Raw wheel speeds -> body velocity (m/s, m/s, deg/s)."""
        c = self.config
        return LeKiwi._wheel_raw_to_body(LeKiwi, *(wheel_raw[w] for w in WHEELS), c.wheel_radius, c.base_radius)

    # ------------------------------------------------------------------- I/O
    def _read(self, register: str, motors: list[str]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for port_key, bus in self.buses.items():
            names = [m for m in motors if self.bus_of[m] == port_key]
            if names:
                out.update(bus.sync_read(register, names))
        return out

    def get_observation(self) -> dict[str, Any]:
        if not self.is_connected:
            raise DeviceNotConnectedError(f"{self} is not connected.")

        t0 = time.perf_counter()
        pos = self._read("Present_Position", self.groups["arm"] + self.groups["head"])
        wheel_vel = self._read("Present_Velocity", self.groups["wheel"])
        obs = {f"{m}.pos": v for m, v in pos.items()}
        obs.update(self._wheel_to_body(wheel_vel))
        logger.debug(f"{self} read state: {(time.perf_counter() - t0) * 1e3:.1f}ms")

        for key, cam in self.cameras.items():
            obs[key] = cam.async_read()
        return obs

    def send_action(self, action: dict[str, Any]) -> dict[str, Any]:
        if not self.is_connected:
            raise DeviceNotConnectedError(f"{self} is not connected.")

        goal = {k.removesuffix(".pos"): v for k, v in action.items() if k.endswith(".pos")}
        base = {k: action.get(k, 0.0) for k in ("x.vel", "y.vel", "theta.vel")}

        if self.config.max_relative_target is not None and goal:
            present = self._read("Present_Position", list(goal))
            goal = ensure_safe_goal_position(
                {m: (g, present[m]) for m, g in goal.items()}, self.config.max_relative_target
            )

        for port_key, bus in self.buses.items():
            part = {m: v for m, v in goal.items() if self.bus_of.get(m) == port_key}
            if part:
                bus.sync_write("Goal_Position", part)

        wheel_cmd = self._body_to_wheel(base["x.vel"], base["y.vel"], base["theta.vel"])
        self.buses["port2"].sync_write("Goal_Velocity", wheel_cmd)

        return {**{f"{m}.pos": v for m, v in goal.items()}, **base}

    def stop_base(self) -> None:
        self.buses["port2"].sync_write("Goal_Velocity", dict.fromkeys(self.groups["wheel"], 0), num_retry=5)

    def disconnect(self) -> None:
        if not self.is_connected:
            raise DeviceNotConnectedError(f"{self} is not connected.")
        self.stop_base()
        for bus in self.buses.values():
            bus.disconnect(self.config.disable_torque_on_disconnect)
        for cam in self.cameras.values():
            cam.disconnect()
        logger.info(f"{self} disconnected.")
