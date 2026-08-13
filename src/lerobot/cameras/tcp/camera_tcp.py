"""TCP camera: reads JPEG-encoded frames from a TCP server."""

import logging
import socket
import struct
import time
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from lerobot.utils.decorators import check_if_already_connected, check_if_not_connected
from lerobot.utils.errors import DeviceNotConnectedError

from ..camera import Camera
from ..configs import ColorMode
from .configuration_tcp import TCPCameraConfig

logger = logging.getLogger(__name__)


class TCPCamera(Camera):
    """Synchronous TCP camera.

    On each ``read()`` it sends ``b"get\\n"`` to the server and reads back a
    4-byte big-endian length prefix followed by JPEG bytes.
    """

    def __init__(self, config: TCPCameraConfig):
        super().__init__(config)
        self.config = config
        self.host = config.host
        self.port = config.port
        self.color_mode = config.color_mode
        self._sock: socket.socket | None = None
        self._connected = False

    def __str__(self) -> str:
        return f"TCPCamera({self.host}:{self.port})"

    @property
    def is_connected(self) -> bool:
        return self._connected and self._sock is not None

    @check_if_already_connected
    def connect(self, warmup: bool = True) -> None:
        logger.info(f"Connecting to {self}...")
        self._sock = socket.create_connection((self.host, self.port), timeout=5.0)
        self._sock.settimeout(5.0)
        self._connected = True
        logger.info(f"{self} connected.")
        if warmup and self.config.warmup_s > 0:
            try:
                self.read()
            except Exception:
                pass

    @staticmethod
    def find_cameras() -> list[dict[str, Any]]:
        raise NotImplementedError("Camera detection is not implemented for TCP cameras.")

    def _recv_exact(self, n: int) -> bytes:
        data = bytearray()
        while len(data) < n:
            chunk = self._sock.recv(n - len(data))
            if not chunk:
                raise ConnectionError(f"{self}: server closed the connection")
            data.extend(chunk)
        return bytes(data)

    @check_if_not_connected
    def read(self) -> NDArray[Any]:
        start = time.perf_counter()
        max_retries = 3
        last_exc: Exception | None = None

        target_h = getattr(self.config, "height", 480)
        target_w = getattr(self.config, "width", 640)

        for attempt in range(max_retries):
            try:
                self._sock.sendall(b"get\n")
                length_bytes = self._recv_exact(4)
                (length,) = struct.unpack(">I", length_bytes)
                jpg = self._recv_exact(length)

                # G2 server sends length=0 when no frame is available yet
                if length == 0 or len(jpg) == 0:
                    logger.debug(f"{self}: no frame (length=0), returning blank {target_h}x{target_w}")
                    img = np.zeros((target_h, target_w, 3), dtype=np.uint8)
                else:
                    img = cv2.imdecode(np.frombuffer(jpg, dtype=np.uint8), cv2.IMREAD_COLOR)
                    if img is None:
                        raise RuntimeError(f"{self}: failed to decode JPEG")

                # Resize to configured dimensions if needed (remote camera may differ)
                if img.shape[0] != target_h or img.shape[1] != target_w:
                    logger.debug(f"{self}: resizing {img.shape[0]}x{img.shape[1]} -> {target_h}x{target_w}")
                    img = cv2.resize(img, (target_w, target_h), interpolation=cv2.INTER_AREA)

                if self.color_mode == ColorMode.RGB:
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                dt_ms = (time.perf_counter() - start) * 1e3
                logger.debug(f"{self} read took {dt_ms:.1f}ms")
                return img

            except (ConnectionError, OSError, RuntimeError) as e:
                last_exc = e
                if attempt < max_retries - 1:
                    logger.warning(f"{self}: read attempt {attempt+1}/{max_retries} failed ({e}), reconnecting...")
                    try:
                        self._reconnect()
                    except (ConnectionError, OSError) as re_exc:
                        logger.warning(f"{self}: reconnect failed: {re_exc}")
                        time.sleep(0.2)
                else:
                    logger.error(f"{self}: all {max_retries} read attempts failed, returning blank frame")

        # All retries failed: return a blank frame so recording continues
        img = np.zeros((target_h, target_w, 3), dtype=np.uint8)
        return img

    def _reconnect(self) -> None:
        """Close the current socket (if any) and re-establish the connection."""
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = socket.create_connection((self.host, self.port), timeout=5.0)
        self._sock.settimeout(5.0)
        logger.info(f"{self} reconnected.")

    @check_if_not_connected
    def async_read(self, timeout_ms: float = 200.0) -> NDArray[Any]:
        return self.read()

    @check_if_not_connected
    def read_latest(self, max_age_ms: int = 5000) -> NDArray[Any]:
        return self.read()

    def disconnect(self) -> None:
        if not self.is_connected:
            raise DeviceNotConnectedError(f"{self} not connected.")
        try:
            self._sock.close()
        except OSError:
            pass
        self._sock = None
        self._connected = False
        logger.info(f"{self} disconnected.")
