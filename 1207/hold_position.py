"""Enable SO-101 holding at measured positions; never commands a grasp trajectory.

The operator must support the arm during enable. After enable, closing this
process leaves holding torque ON to avoid dropping an unsupported arm.
"""

import json
import time
from pathlib import Path

from lerobot.robots.so_follower.config_so_follower import SOFollowerRobotConfig
from lerobot.robots.so_follower.so_follower import SOFollower


def main():
    root = Path(__file__).resolve().parent
    robot = SOFollower(SOFollowerRobotConfig(
        port="/dev/serial/by-id/usb-1a86_USB_Single_Serial_5B61033325-if00",
        id="so101_5B61033325", calibration_dir=root / "calibration", cameras={},
        disable_torque_on_disconnect=False,
    ))
    bus = robot.bus
    enabled = []
    log_path = root / "run" / "hold_position.json"
    state = {"enabled": enabled, "intent": "hold_measured_position_only"}
    try:
        bus.connect()
        if not bus.is_calibrated:
            raise RuntimeError("Calibration mismatch")
        for name in bus.motors:
            if bus.read("Torque_Enable", name, normalize=False) != 0:
                raise RuntimeError(f"{name}: torque was already enabled")
            if bus.read("Operating_Mode", name, normalize=False) != 0:
                raise RuntimeError(f"{name}: not in position mode")
            if bus.read("Status", name, normalize=False) != 0:
                raise RuntimeError(f"{name}: motor fault")
        initial = bus.sync_read("Present_Position", normalize=False)
        for name, pos in initial.items():
            cal = robot.calibration[name]
            if not cal.range_min + 10 <= pos <= cal.range_max - 10:
                raise RuntimeError(f"{name}: position too close to calibrated limit")
        state["before"] = initial
        goals = {}
        for name in bus.motors:
            pos = bus.read("Present_Position", name, normalize=False)
            if abs(pos - initial[name]) > 20:
                raise RuntimeError(f"{name}: moved during enable; keep supporting arm")
            # Bound any correction speed even though the requested displacement is zero.
            bus.write("Goal_Velocity", name, 60, normalize=False)
            bus.write("Acceleration", name, 5, normalize=False)
            bus.write("Goal_Position", name, pos, normalize=False)
            if bus.read("Goal_Position", name, normalize=False) != pos:
                raise RuntimeError(f"{name}: goal readback mismatch")
            if abs(bus.read("Present_Position", name, normalize=False) - pos) > 10:
                raise RuntimeError(f"{name}: moved before enable; keep supporting arm")
            bus.enable_torque(name)
            enabled.append(name)
            goals[name] = pos
            state["goals"] = goals
            log_path.write_text(json.dumps(state, indent=2))
        max_error = 0
        for _ in range(30):
            positions = bus.sync_read("Present_Position", normalize=False)
            max_error = max(max_error, max(abs(positions[n] - goals[n]) for n in goals))
            faults = {n: bus.read("Status", n, normalize=False) for n in goals}
            if any(faults.values()) or max_error > 35:
                raise RuntimeError(f"Hold verification failed: {max_error=}, {faults=}; support arm")
            time.sleep(0.1)
        state.update(after=positions, max_error_ticks=max_error, hold_verified=True,
                     torque={n: bus.read("Torque_Enable", n, normalize=False) for n in goals})
        if not all(v == 1 for v in state["torque"].values()):
            raise RuntimeError("Not all motors report enabled torque")
        log_path.write_text(json.dumps(state, indent=2))
        print(json.dumps(state, indent=2), flush=True)
        print("HOLD VERIFIED. Torque remains ON after serial disconnect.", flush=True)
    except BaseException as exc:
        state["error"] = str(exc)
        log_path.write_text(json.dumps(state, indent=2))
        print(f"STOP: {exc}. Enabled motors: {enabled}. Keep supporting the arm.", flush=True)
        raise
    finally:
        if bus.is_connected:
            bus.disconnect(disable_torque=False)


if __name__ == "__main__":
    main()
