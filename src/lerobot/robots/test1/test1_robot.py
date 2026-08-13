"""Test1 robot: 6-DOF arm + TCP cameras, for simulator integration testing."""

import json
import logging
import socket
import time
from functools import cached_property

from lerobot.cameras import make_cameras_from_configs
from lerobot.types import RobotAction, RobotObservation
from lerobot.utils.decorators import check_if_already_connected, check_if_not_connected

from ..robot import Robot
from .config_test1 import Test1RobotConfig

logger = logging.getLogger(__name__)

JOINT_NAMES = [
    "joint_1", "joint_2", "joint_3", "joint_4",
    "joint_5", "joint_6", "joint_7", "gripper",
]


class Test1Robot(Robot):
    """Robot that reads joints from a TCP arm simulator and images from TCP cameras."""

    config_class = Test1RobotConfig
    name = "test1"

    def __init__(self, config: Test1RobotConfig):
        super().__init__(config)
        self.config = config
        self._arm_sock: socket.socket | None = None
        self._is_connected = False
        self._last_action: dict[str, float] = {f"{j}.pos": 0.0 for j in JOINT_NAMES}
        self.cameras = make_cameras_from_configs(config.cameras)

    # -- Feature contract ---------------------------------------------------

    @property
    def _motors_ft(self) -> dict[str, type]:
        return {f"{j}.pos": float for j in JOINT_NAMES}

    @property
    def _cameras_ft(self) -> dict[str, tuple]:
        features: dict[str, tuple] = {}
        for cam_key, cam in self.cameras.items():
            features[cam_key] = (cam.height, cam.width, 3)
        return features

    @cached_property
    def observation_features(self) -> dict:
        return {**self._motors_ft, **self._cameras_ft}

    @cached_property
    def action_features(self) -> dict:
        return self._motors_ft

    # -- Connection state ---------------------------------------------------

    @property
    def is_connected(self) -> bool:
        return self._is_connected and all(cam.is_connected for cam in self.cameras.values())

    @property
    def is_calibrated(self) -> bool:
        return True

    @check_if_already_connected
    def connect(self, calibrate: bool = True) -> None:
        # Always open the arm connection: it is used to send actions to the arm.
        # In mirror mode, observation.state still mirrors the last action sent
        # (matching the training distribution); the connection is needed only
        # for send_action.
        self._arm_sock = socket.create_connection(
            (self.config.arm_host, self.config.arm_port), timeout=5.0
        )
        if self.config.mirror_action_as_state:
            logger.info(f"Connected to arm at {self.config.arm_host}:{self.config.arm_port} "
                        "(send-only; observation.state will mirror last sent action).")
        else:
            logger.info(f"Connected to arm at {self.config.arm_host}:{self.config.arm_port} "
                        "(observation.state read from arm).")

        for cam_key, cam in self.cameras.items():
            cam.connect()
            logger.info(f"Connected to camera '{cam_key}': {cam}")

        self._is_connected = True
        if calibrate:
            self.calibrate()

    def calibrate(self) -> None:
        pass

    def configure(self) -> None:
        pass

    # -- I/O with simulators ------------------------------------------------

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

    @check_if_not_connected
    def get_observation(self) -> RobotObservation:
        obs: dict = {}

        # Read joint angles: either from arm simulator, or mirror last sent action
        start = time.perf_counter()
        if self.config.mirror_action_as_state:
            for name in JOINT_NAMES:
                obs[f"{name}.pos"] = self._last_action[f"{name}.pos"]
        else:
            self._arm_sock.sendall(b"get\n")
            line = self._recv_line(self._arm_sock)
            angles = json.loads(line)
            for name, val in zip(JOINT_NAMES, angles, strict=True):
                obs[f"{name}.pos"] = float(val)
        dt_ms = (time.perf_counter() - start) * 1e3
        logger.debug(f"{self} read arm state: {dt_ms:.1f}ms")

        # Capture images from cameras
        for cam_key, cam in self.cameras.items():
            start = time.perf_counter()
            obs[cam_key] = cam.read_latest()
            dt_ms = (time.perf_counter() - start) * 1e3
            logger.debug(f"{self} read {cam_key}: {dt_ms:.1f}ms")

        return obs

    @check_if_not_connected
    def send_action(self, action: RobotAction) -> RobotAction:
        angles = [float(action[f"{j}.pos"]) for j in JOINT_NAMES]
        sent = {f"{j}.pos": float(a) for j, a in zip(JOINT_NAMES, angles, strict=True)}
        # Cache the last sent action so get_observation() can mirror it in mirror mode
        self._last_action = sent

        # Always send the action to the arm (so it actually moves).
        # In mirror mode, the next observation.state will mirror this sent action.
        cmd = "set " + json.dumps(angles) + "\n"
        self._arm_sock.sendall(cmd.encode("ascii"))
        reply = self._recv_line(self._arm_sock)
        if reply.strip() != "ok":
            logger.warning(f"Arm replied: {reply!r}")
        return sent

    @check_if_not_connected
    def disconnect(self) -> None:
        if self._arm_sock is not None:
            try:
                self._arm_sock.close()
            except OSError:
                pass
        self._arm_sock = None
        for cam in self.cameras.values():
            try:
                if cam.is_connected:
                    cam.disconnect()
            except Exception:
                pass
        self._is_connected = False
        logger.info(f"{self} disconnected.")
