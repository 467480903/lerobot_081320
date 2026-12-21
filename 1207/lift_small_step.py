"""Supervised, bounded shoulder lift at the current taught grasp (dry run by default)."""

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from lerobot.robots.so_follower.config_so_follower import SOFollowerRobotConfig
from lerobot.robots.so_follower.so_follower import SOFollower


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target", type=int, required=True)
    p.add_argument("--execute", action="store_true")
    p.add_argument("--shoulder-p", type=int, choices=[24, 32], help="Temporary shoulder P gain; torque and speed unchanged")
    p.add_argument("--grip-record", type=Path, help="Successful recent closure record to preserve")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--approach", action="store_true", help="Reverse the reviewed lift with gripper held open")
    mode.add_argument("--place", action="store_true", help="Lower the held bag along the reviewed path for release")
    p.add_argument("--grip-inspection", type=Path, help="Visually reviewed grip after cloth has settled")
    args = p.parse_args()
    descending = args.approach or args.place
    phase = "place" if args.place else ("approach" if args.approach else "lift")
    if args.place and (not args.grip_record or args.shoulder_p):
        p.error("Placing requires a closed-grip record and unchanged gains")
    root = Path(__file__).resolve().parent
    robot = SOFollower(SOFollowerRobotConfig(
        port="/dev/serial/by-id/usb-1a86_USB_Single_Serial_5B61033325-if00",
        id="so101_5B61033325", calibration_dir=root / "calibration", cameras={},
        disable_torque_on_disconnect=False,
    ))
    bus = robot.bus
    stop = root / "run/STOP"
    report = {"samples": [], "completed": False, "target": args.target}
    started = False
    gain_changed = False
    old_p = None
    try:
        bus.connect()
        if stop.exists() or not bus.is_calibrated:
            raise RuntimeError("STOP or calibration mismatch")
        before = bus.sync_read("Present_Position", normalize=False)
        goals = {n: bus.read("Goal_Position", n, normalize=False) for n in bus.motors}
        report.update(before=before, previous_goals=goals)
        joint = "shoulder_lift"
        previous = goals[joint]
        direction = 1 if descending else -1
        report["phase"] = phase
        # Shoulder-only adjustments, reviewed between short stages using both cameras.
        # The final bound is within the taught shoulder range (1772–1964), while
        # wrist/elbow targets stay fixed; this is not exact multi-joint replay.
        upper = 1866 if args.place else 1915
        valid_segment = (1776 <= previous < args.target <= upper) if descending else (1772 <= args.target < previous <= 1915)
        if not valid_segment:
            raise RuntimeError("Target outside reviewed shoulder segment")
        if abs(previous - args.target) > 30 or abs(before[joint] - previous) > 35:
            raise RuntimeError("Travel or initial tracking error too large")
        reference = dict(shoulder_pan=2194, elbow_flex=2171, wrist_flex=2876, wrist_roll=2073, gripper=1935)
        grip_goal = 1919
        if args.approach:
            if args.grip_record or args.shoulder_p:
                raise RuntimeError("Approach cannot change gains or use a closed-grip record")
            reference["gripper"] = 2302
            grip_goal = 2306
        if args.grip_record:
            grip = json.loads(args.grip_record.read_text())
            if "error" in grip or grip.get("result") not in (
                "bounded_additional_closure_complete", "resistance_detected_contact_unverified"
            ):
                raise RuntimeError("Closure did not complete")
            reference["gripper"] = grip["after"]["gripper"]
            grip_goal = grip["final_goal"]
            report["grip_record"] = str(args.grip_record)
        if args.grip_inspection:
            if args.approach or not args.grip_record:
                raise RuntimeError("Settled grip inspection requires a closed-grip record")
            inspected = json.loads(args.grip_inspection.read_text())
            settled_grip = inspected["motors"]["gripper"]["position"]
            if not grip_goal <= settled_grip <= reference["gripper"] + 12:
                raise RuntimeError("Unexpected grip opening in inspection")
            reference["gripper"] = settled_grip
            report["grip_inspection"] = str(args.grip_inspection)
        if any(abs(before[n] - v) > 12 for n, v in reference.items()):
            raise RuntimeError("Unexpected pose or grip change")
        if goals["gripper"] != grip_goal or bus.read("Torque_Limit", "gripper", normalize=False) > 150:
            raise RuntimeError("Unexpected grip setting")
        for n in bus.motors:
            if bus.read("Torque_Enable", n, normalize=False) != 1 or bus.read("Status", n, normalize=False):
                raise RuntimeError(f"Motor not ready: {n}")
        if bus.read("Goal_Velocity", joint, normalize=False) != 30:
            raise RuntimeError("Unexpected shoulder speed")
        print(json.dumps({k: v for k, v in report.items() if k != "samples"}), flush=True)
        if not args.execute:
            return
        started = True
        if args.shoulder_p is not None:
            old_p = bus.read("P_Coefficient", joint, normalize=False)
            expected_p = {24: 16, 32: 24}[args.shoulder_p]
            if old_p != expected_p or abs(before[joint] - previous) > 3:
                raise RuntimeError("Gain adjustment requires expected gain and settled holding pose")
            if bus.read("Lock", joint, normalize=False) != 1:
                raise RuntimeError("EEPROM must remain write-locked for temporary gain adjustment")
            report["previous_p"] = old_p
            gain_changed = True
            bus.write("P_Coefficient", joint, args.shoulder_p, normalize=False)
            if bus.read("P_Coefficient", joint, normalize=False) != args.shoulder_p:
                raise RuntimeError("Gain readback mismatch")
            for _ in range(10):
                if stop.exists() or bus.read("Status", joint, normalize=False):
                    raise RuntimeError("Fault/STOP during gain adjustment")
                if abs(bus.read("Present_Position", joint, normalize=False) - before[joint]) > 5:
                    raise RuntimeError("Unexpected motion during gain adjustment")
                time.sleep(0.1)
            report["temporary_p"] = args.shoulder_p
        goal = previous
        start = time.monotonic()
        next_change = start
        completed_at = None
        while time.monotonic() - start < 12:
            now = time.monotonic()
            actual = bus.sync_read("Present_Position", normalize=False)
            load = bus.read("Present_Load", joint, normalize=False)
            faults = {n: bus.read("Status", n, normalize=False) for n in bus.motors}
            if stop.exists() or any(faults.values()) or abs(load) > 250:
                raise RuntimeError(f"Stop/fault/load condition: {faults}, load={load}")
            if abs(actual[joint] - goal) > 35 or abs(actual[joint] - before[joint]) > 40:
                raise RuntimeError("Shoulder tracking/travel limit")
            if any(abs(actual[n] - before[n]) > 12 for n in reference):
                raise RuntimeError("Other joint or gripper shifted")
            report["samples"].append({"t": round(now - start, 3), "goal": goal,
                                      "actual": actual, "load": load})
            if direction * (args.target - goal) > 0 and now >= next_change:
                target = min(args.target, goal + 3) if descending else max(args.target, goal - 3)
                if abs(actual[joint] - target) <= 32:
                    bus.write("Goal_Position", joint, target, normalize=False)
                    if bus.read("Goal_Position", joint, normalize=False) != target:
                        raise RuntimeError("Goal readback mismatch")
                    goal = target
                    next_change = now + 0.4
            elif goal == args.target:
                if completed_at is None:
                    completed_at = now
                if now - completed_at >= 1:
                    report.update(completed=True, after=actual, final_goal=goal)
                    break
            time.sleep(0.1)
        if not report["completed"]:
            raise RuntimeError("No sufficient progress within time limit")
        print(json.dumps({k: v for k, v in report.items() if k != "samples"}), flush=True)
    except BaseException as exc:
        report["error"] = str(exc)
        if started and bus.is_connected:
            actual = bus.sync_read("Present_Position", normalize=False)
            bus.write("Goal_Position", "shoulder_lift", actual["shoulder_lift"], normalize=False)
            report["stopped_at"] = actual
            if gain_changed:
                bus.write("P_Coefficient", "shoulder_lift", old_p, normalize=False)
                report["restored_p"] = bus.read("P_Coefficient", "shoulder_lift", normalize=False)
        raise
    finally:
        if bus.is_connected:
            bus.disconnect(disable_torque=False)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        (root / "run" / f"small_{phase}_{stamp}.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
