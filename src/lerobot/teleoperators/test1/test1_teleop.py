"""Test1 teleoperator: reads joint angles from the arm simulator (TCP 9002) as actions."""

import json
import logging
import socket
import time

from lerobot.types import RobotAction
from lerobot.utils.decorators import check_if_already_connected, check_if_not_connected

from ..teleoperator import Teleoperator
from .config_test1 import Test1TeleopConfig

logger = logging.getLogger(__name__)

JOINT_NAMES = [
    "joint_1", "joint_2", "joint_3", "joint_4",
    "joint_5", "joint_6", "joint_7", "gripper",
]


class Test1Teleop(Teleoperator):
    """Teleoperator that reads the current joint angles from the arm simulator as actions."""

    config_class = Test1TeleopConfig
    name = "test1"

    def __init__(self, config: Test1TeleopConfig):
        super().__init__(config)
        self.config = config
        self._sock: socket.socket | None = None
        self._is_connected = False
        self._last_action: dict[str, float] = {f"{j}.pos": 0.0 for j in JOINT_NAMES}

    # -- Feature contract ---------------------------------------------------

    @property
    def action_features(self) -> dict:
        return {f"{j}.pos": float for j in JOINT_NAMES}

    @property
    def feedback_features(self) -> dict:
        return {}

    # -- Connection state ---------------------------------------------------

    @property
    def is_connected(self) -> bool:
        return self._is_connected

    @property
    def is_calibrated(self) -> bool:
        return True

    @check_if_already_connected
    def connect(self, calibrate: bool = True) -> None:
        self._sock = socket.create_connection(
            (self.config.arm_host, self.config.arm_port), timeout=5.0
        )
        self._sock.settimeout(5.0)
        self._is_connected = True
        logger.info(
            f"Connected to arm simulator at {self.config.arm_host}:{self.config.arm_port}"
        )

    def calibrate(self) -> None:
        pass

    def configure(self) -> None:
        pass

    # -- I/O with simulator ------------------------------------------------

    def _recv_line(self, sock: socket.socket) -> str:
        buf = bytearray()
        while True:
            chunk = sock.recv(1)
            if not chunk:
                raise ConnectionError("Simulator closed the connection")
            if chunk == b"\n":
                break
            buf.extend(chunk)
        return buf.decode("ascii")

    def _reconnect(self) -> None:
        """Close the current socket (if any) and re-establish the connection."""
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = socket.create_connection(
            (self.config.arm_host, self.config.arm_port), timeout=5.0
        )
        self._sock.settimeout(5.0)
        logger.info(f"Reconnected to arm simulator at {self.config.arm_host}:{self.config.arm_port}")

    @check_if_not_connected
    def get_action(self) -> RobotAction:
        max_retries = 3
        for attempt in range(max_retries):
            try:
                self._sock.sendall(b"get\n")
                line = self._recv_line(self._sock)
                angles = json.loads(line)
                action = {f"{name}.pos": float(val) for name, val in zip(JOINT_NAMES, angles, strict=True)}
                self._last_action = action
                return action
            except (ConnectionError, OSError, json.JSONDecodeError, ValueError) as e:
                if attempt < max_retries - 1:
                    logger.warning(f"{self}: get_action attempt {attempt+1}/{max_retries} failed ({e}), reconnecting...")
                    try:
                        self._reconnect()
                    except (ConnectionError, OSError) as re_exc:
                        logger.warning(f"{self}: reconnect failed: {re_exc}")
                        time.sleep(0.2)
                else:
                    logger.error(f"{self}: all {max_retries} get_action attempts failed, returning last action")

        # All retries failed: return the last known action so recording continues
        return self._last_action

    @check_if_not_connected
    def send_feedback(self, feedback: dict) -> None:
        # No feedback channel for the simulator
        pass

    @check_if_not_connected
    def disconnect(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = None
        self._is_connected = False
        logger.info(f"{self} disconnected.")
