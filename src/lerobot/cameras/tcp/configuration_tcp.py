from dataclasses import dataclass

from ..configs import CameraConfig, ColorMode

__all__ = ["TCPCameraConfig", "ColorMode"]


@CameraConfig.register_subclass("tcp")
@dataclass
class TCPCameraConfig(CameraConfig):
    """Configuration for a camera that streams JPEG frames over TCP.

    Protocol: client sends ``b"get\\n"``; server replies with a 4-byte
    big-endian unsigned int length, followed by that many JPEG bytes.
    """

    host: str = "127.0.0.1"
    port: int = 9003
    color_mode: ColorMode = ColorMode.RGB
    warmup_s: int = 0

    def __post_init__(self) -> None:
        self.color_mode = ColorMode(self.color_mode)

        if self.port <= 0 or self.port > 65535:
            raise ValueError(f"`port` must be between 1 and 65535, but {self.port} is provided.")

        if not self.host:
            raise ValueError("`host` cannot be empty.")
