"""Slow, torque-limited closure at an operator-confirmed taught grasp pose."""

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from lerobot.robots.so_follower.config_so_follower import SOFollowerRobotConfig
from lerobot.robots.so_follower.so_follower import SOFollower


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--additional-ticks", type=int, help="Bounded additional closure after the stopped lift")
    parser.add_argument("--reference-inspection", type=Path, help="Recent inspected pose after a supervised lift")
    parser.add_argument("--repeat-confirmed-grasp", action="store_true", help="Close toward the previously successful cloth-grip target")
    parser.add_argument("--closed-margin", type=int, choices=[0, 10, 20], default=20,
                        help="Keep this many ticks above the calibrated closed endpoint")
    args = parser.parse_args()
    if args.additional_ticks is not None and not 1 <= args.additional_ticks <= 120:
        parser.error("additional-ticks must be between 1 and 120")
    if args.repeat_confirmed_grasp and (args.additional_ticks is not None or not args.reference_inspection):
        parser.error("repeat-confirmed-grasp requires a fresh reference-inspection and no additional-ticks")
    if args.closed_margin != 20 and (args.additional_ticks is None or not args.reference_inspection):
        parser.error("A smaller closed margin requires bounded additional closure and a fresh inspection")
    root = Path(__file__).resolve().parent
    out = root / "run" / ("gripper_tighten.json" if args.additional_ticks else "gripper_close.json")
    if args.reference_inspection:
        if args.additional_ticks is None and not args.repeat_confirmed_grasp:
            parser.error("reference-inspection requires additional-ticks")
        out = root / "run" / f"gripper_resecure_{datetime.now():%Y%m%d_%H%M%S}.json"
    stop = root / "run" / "STOP"
    robot = SOFollower(SOFollowerRobotConfig(
        port="/dev/serial/by-id/usb-1a86_USB_Single_Serial_5B61033325-if00",
        id="so101_5B61033325", calibration_dir=root / "calibration", cameras={},
        disable_torque_on_disconnect=False,
    ))
    bus = robot.bus
    report = {"samples": [], "lift_verified": False}
    started = False
    try:
        bus.connect()
        if stop.exists() or not bus.is_calibrated:
            raise RuntimeError("Stop requested or calibration mismatch")
        for name in bus.motors:
            if bus.read("Torque_Enable", name, normalize=False) != 1:
                raise RuntimeError(f"{name}: holding torque is not enabled")
            if bus.read("Status", name, normalize=False) != 0:
                raise RuntimeError(f"{name}: motor fault")
        baseline = bus.sync_read("Present_Position", normalize=False)
        if args.additional_ticks or args.repeat_confirmed_grasp:
            reference_path = args.reference_inspection or root / "run/lift_stopped/inspection.json"
            reference = json.loads(reference_path.read_text())
            report["reference_inspection"] = str(reference_path)
            taught = {n: m["position"] for n, m in reference["motors"].items()}
        else:
            taught = json.loads((root / "run/teach_20261207_191708/meta.json").read_text())["final_raw"]
        if any(abs(baseline[n] - taught[n]) > 15 for n in baseline):
            raise RuntimeError("Arm is no longer at the demonstrated endpoint")
        report["before"] = baseline
        report["previous_torque_limit"] = bus.read("Torque_Limit", "gripper", normalize=False)
        # 150/1000 servo torque scale. Preserve this reduced cap during holding.
        bus.write("Torque_Limit", "gripper", min(150, report["previous_torque_limit"]), normalize=False)
        if bus.read("Torque_Limit", "gripper", normalize=False) > 150:
            raise RuntimeError("Torque cap did not apply")
        bus.write("Goal_Velocity", "gripper", 50, normalize=False)
        bus.write("Acceleration", "gripper", 5, normalize=False)
        cal = robot.calibration["gripper"]
        lower = cal.range_min + args.closed_margin
        report["closed_margin_ticks"] = args.closed_margin
        if args.repeat_confirmed_grasp:
            successful = json.loads((root / "run/gripper_resecure_20261207_193308.json").read_text())
            confirmed = json.loads((root / "run/grasp_result.json").read_text())
            if "error" in successful or confirmed["result"] != "bag_lifted_clear_of_cylinder":
                raise RuntimeError("No previously confirmed successful grasp")
            lower = max(lower, successful["final_goal"])
            report["repeat_target"] = lower
        goal = bus.read("Goal_Position", "gripper", normalize=False)
        if abs(goal - baseline["gripper"]) > 45:
            raise RuntimeError("Unexpected pre-existing gripper following error")
        if args.additional_ticks:
            lower = max(lower, goal - args.additional_ticks)
            report["additional_closure_limit_ticks"] = args.additional_ticks
        lag_started = None
        started = True
        begin = time.monotonic()
        while time.monotonic() - begin < 20:
            if stop.exists():
                raise RuntimeError("STOP file detected")
            positions = bus.sync_read("Present_Position", normalize=False)
            if any(abs(positions[n] - baseline[n]) > 20 for n in positions if n != "gripper"):
                raise RuntimeError("Arm moved during gripper closure")
            faults = {n: bus.read("Status", n, normalize=False) for n in bus.motors}
            if any(faults.values()):
                raise RuntimeError(f"Motor fault: {faults}")
            pos = positions["gripper"]
            lag = pos - goal
            report["samples"].append({"t": time.monotonic() - begin, "position": pos,
                                      "goal": goal, "lag": lag,
                                      "current_raw": bus.read("Present_Current", "gripper", normalize=False)})
            lag_limit = 40 if args.additional_ticks or args.repeat_confirmed_grasp else 20
            if lag >= lag_limit:
                if lag_started is None:
                    lag_started = time.monotonic()
                if time.monotonic() - lag_started >= (1.0 if args.additional_ticks or args.repeat_confirmed_grasp else 0.4):
                    report["result"] = "resistance_detected_contact_unverified"
                    break
                # Do not keep squeezing while checking sustained resistance.
            else:
                lag_started = None
                if goal <= lower:
                    report["result"] = "bounded_additional_closure_complete" if args.additional_ticks or args.repeat_confirmed_grasp else "closed_without_detected_resistance"
                    break
                goal = max(lower, goal - 4)
                bus.write("Goal_Position", "gripper", goal, normalize=False)
            time.sleep(0.1)
        else:
            raise RuntimeError("Closure timeout")
        report["final_goal"] = goal
        # Allow a soft bag to settle; keep the same torque cap and position goal.
        for _ in range(20):
            if stop.exists() or bus.read("Status", "gripper", normalize=False):
                raise RuntimeError("Stop or gripper fault during settling")
            time.sleep(0.1)
        report["after"] = bus.sync_read("Present_Position", normalize=False)
        report["final_current_raw"] = bus.read("Present_Current", "gripper", normalize=False)
        report["final_load_raw"] = bus.read("Present_Load", "gripper", normalize=False)
        print(json.dumps({k: v for k, v in report.items() if k != "samples"}, indent=2), flush=True)
    except BaseException as exc:
        report["error"] = str(exc)
        if started and bus.is_connected:
            # Stop further closure, without dropping the arm by disabling torque.
            try:
                pos = bus.read("Present_Position", "gripper", normalize=False)
                bus.write("Goal_Position", "gripper", pos, normalize=False)
            except Exception as freeze_error:
                report["freeze_error"] = str(freeze_error)
        raise
    finally:
        out.write_text(json.dumps(report, indent=2))
        if bus.is_connected:
            bus.disconnect(disable_torque=False)


if __name__ == "__main__":
    main()
