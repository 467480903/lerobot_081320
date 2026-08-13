from dataclasses import dataclass

from ..config import TeleoperatorConfig


@TeleoperatorConfig.register_subclass("test1")
@dataclass
class Test1TeleopConfig(TeleoperatorConfig):
    """Configuration for the Test1 teleoperator (reads actions from the arm simulator)."""

    # Arm simulator connection (same as the test1 robot)
    arm_host: str = "127.0.0.1"
    arm_port: int = 9002
