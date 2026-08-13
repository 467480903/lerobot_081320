from dataclasses import dataclass, field

from lerobot.cameras import CameraConfig

from ..config import RobotConfig


@RobotConfig.register_subclass("test1")
@dataclass
class Test1RobotConfig(RobotConfig):
    """Configuration for the Test1 robot (6-DOF arm + TCP cameras)."""

    # Arm simulator connection
    arm_host: str = "127.0.0.1"
    arm_port: int = 9002

    # When True, observation.state mirrors the last action sent (instead of reading
    # from the arm simulator). The robot still opens its own arm connection so it
    # can send actions. Use this to keep the observation distribution aligned with
    # training data collected under mirror mode (state == last action), while
    # still delivering actions to the arm.
    mirror_action_as_state: bool = False

    # Cameras (standard LeRobot camera config dict).
    # Each entry maps a camera name to a CameraConfig subclass (e.g. tcp, opencv, ...).
    cameras: dict[str, CameraConfig] = field(default_factory=dict)
