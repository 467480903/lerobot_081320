"""Open to the previously taught opening, keeping the arm's holding targets."""

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from lerobot.robots.so_follower.config_so_follower import SOFollowerRobotConfig
from lerobot.robots.so_follower.so_follower import SOFollower


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--reference-inspection", type=Path, help="Freshly inspected pose before release")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    robot = SOFollower(SOFollowerRobotConfig(
        port="/dev/serial/by-id/usb-1a86_USB_Single_Serial_5B61033325-if00",
        id="so101_5B61033325", calibration_dir=root / "calibration", cameras={},
        disable_torque_on_disconnect=False,
    ))
    bus = robot.bus
    report = {"completed": False, "samples": [], "intent": "open_for_manual_bag_reset"}
    started = False
    try:
        bus.connect()
        stop = root / "run/STOP"
        if stop.exists() or not bus.is_calibrated:
            raise RuntimeError("STOP or calibration mismatch")
        before = bus.sync_read("Present_Position", normalize=False)
        reference_path = args.reference_inspection or root / "run/before_reopen/inspection.json"
        reference = json.loads(reference_path.read_text())
        report["reference_inspection"] = str(reference_path)
        if any(abs(before[n] - reference["motors"][n]["position"]) > 10 for n in before):
            raise RuntimeError("Pose changed since inspection")
        body = [n for n in bus.motors if n != "gripper"]
        goals = {n: bus.read("Goal_Position", n, normalize=False) for n in body}
        for n in bus.motors:
            if bus.read("Torque_Enable", n, normalize=False) != 1 or bus.read("Status", n, normalize=False):
                raise RuntimeError(f"Motor not ready: {n}")
        target = json.loads((root / "run/teach_20261207_191708/meta.json").read_text())["final_raw"]["gripper"]
        cal = robot.calibration["gripper"]
        # Opening moves away from the closed endpoint, including after a valid
        # cloth-grip command at that calibrated endpoint.
        if not cal.range_min <= before["gripper"] < target <= cal.range_max - 20:
            raise RuntimeError("Invalid opening range")
        report.update(before=before, body_goals=goals, target=target)
        if not args.execute:
            print(json.dumps(report), flush=True)
            return
        started = True
        cap = bus.read("Torque_Limit", "gripper", normalize=False)
        bus.write("Torque_Limit", "gripper", min(cap, 150), normalize=False)
        bus.write("Goal_Velocity", "gripper", 50, normalize=False)
        bus.write("Acceleration", "gripper", 5, normalize=False)
        goal = before["gripper"]
        begin = time.monotonic()
        settled = None
        while time.monotonic() - begin < 25:
            positions = bus.sync_read("Present_Position", normalize=False)
            if stop.exists() or any(bus.read("Status", n, normalize=False) for n in bus.motors):
                raise RuntimeError("STOP or motor fault")
            if any(abs(positions[n] - before[n]) > 20 for n in body):
                raise RuntimeError("Arm shifted during release")
            error = goal - positions["gripper"]
            if abs(error) > 45:
                raise RuntimeError("Opening following error")
            report["samples"].append({"t": time.monotonic() - begin, "goal": goal, "actual": positions})
            if goal < target and error <= 25:
                goal = min(target, goal + 5)
                bus.write("Goal_Position", "gripper", goal, normalize=False)
            if goal == target and abs(error) <= 15:
                settled = settled or time.monotonic()
                if time.monotonic() - settled >= 1:
                    break
            else:
                settled = None
            time.sleep(0.1)
        else:
            raise RuntimeError("Opening did not settle")
        if bus.read("Goal_Position", "gripper", normalize=False) != target:
            raise RuntimeError("Goal readback mismatch")
        if any(bus.read("Goal_Position", n, normalize=False) != goals[n] for n in body):
            raise RuntimeError("Arm holding target changed")
        report.update(completed=True, after=bus.sync_read("Present_Position", normalize=False))
        print(json.dumps({k: v for k, v in report.items() if k != "samples"}, indent=2), flush=True)
    except BaseException as exc:
        report["error"] = str(exc)
        if started and bus.is_connected:
            position = bus.read("Present_Position", "gripper", normalize=False)
            bus.write("Goal_Position", "gripper", position, normalize=False)
        raise
    finally:
        if bus.is_connected:
            bus.disconnect(disable_torque=False)
        (root / "run" / f"gripper_open_{datetime.now():%Y%m%d_%H%M%S}.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
