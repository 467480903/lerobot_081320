"""Interactive SO-101 calibration with torque disabled and a register backup."""

import json
from dataclasses import asdict
from datetime import datetime
from functools import partial
from pathlib import Path

from lerobot.robots.so_follower.config_so_follower import SOFollowerRobotConfig
from lerobot.robots.so_follower.so_follower import SOFollower


def main():
    directory = Path(__file__).resolve().parent / "calibration"
    robot = SOFollower(
        SOFollowerRobotConfig(
            port="/dev/serial/by-id/usb-1a86_USB_Single_Serial_5B61033325-if00",
            id="so101_5B61033325",
            calibration_dir=directory,
            cameras={},
        )
    )
    try:
        # Connect only the bus; robot.connect() also configures/enables torque.
        robot.bus.connect()
        original = robot.bus.read_calibration()
        backup = directory / f"before_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with backup.open("x") as stream:
            json.dump({name: asdict(value) for name, value in original.items()}, stream, indent=2)
        print(f"Original motor calibration backed up to {backup}", flush=True)
        robot.bus.disable_torque()
        torque = {name: robot.bus.read("Torque_Enable", name, normalize=False) for name in robot.bus.motors}
        print(f"Torque state (all must be 0): {torque}", flush=True)
        if any(torque.values()):
            raise RuntimeError("Torque is not disabled on every motor")
        # Keep the long interactive recording phase from flooding the terminal.
        robot.bus.record_ranges_of_motion = partial(robot.bus.record_ranges_of_motion, display_values=False)
        robot.calibrate()
        if not robot.bus.is_calibrated:
            raise RuntimeError("Saved calibration does not match motor readback")
        print("Calibration verified against motor registers; torque remains disabled.", flush=True)
    finally:
        if robot.bus.is_connected:
            robot.bus.disconnect(disable_torque=True)


if __name__ == "__main__":
    main()
