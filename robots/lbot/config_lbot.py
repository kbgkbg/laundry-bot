"""Configuration for lbot, the bimanual mobile robot used in laundry-bot.

Hardware: two SO-101 follower arms, a 2-DoF head and a LeKiwi 3-omniwheel base,
all Feetech STS3215 servos daisy-chained on two serial buses.
"""

from dataclasses import dataclass, field

from lerobot.cameras.configs import CameraConfig
from lerobot.robots.config import RobotConfig


@RobotConfig.register_subclass("lbot")
@dataclass
class LbotConfig(RobotConfig):
    # Bus 1: left arm (ID 1-6) + head (ID 7-8)
    port1: str = "/dev/ttyACM0"
    # Bus 2: right arm (ID 1-6) + base wheels (ID 7-9)
    port2: str = "/dev/ttyACM1"

    disable_torque_on_disconnect: bool = True

    # Clamp each position step to this many units (None = no clamp).
    max_relative_target: int | None = None

    # Cameras are passed on the command line (--robot.cameras=...).
    cameras: dict[str, CameraConfig] = field(default_factory=dict)

    # False keeps the RANGE_M100_100 normalization our datasets were recorded with.
    use_degrees: bool = False

    # Position-loop gains for arm and head servos (STS3215 default P is 32;
    # lowered to reduce shaking under load).
    p_coefficient: int = 16
    i_coefficient: int = 0
    d_coefficient: int = 43

    # Base geometry (LeKiwi defaults)
    wheel_radius: float = 0.05
    base_radius: float = 0.125
    max_wheel_raw: int = 3000
