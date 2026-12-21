"""Reverse only the final taught approach, preserving the closed gripper target.

Defaults to dry run; --execute is required for motor writes. This is a local
supervised demonstration tool, not a collision planner or general grasp policy.
"""

import argparse
import json
import time
from pathlib import Path


def plan_segment(rows, from_time, to_time):
    if not 54 <= to_time < from_time <= 57:
        raise ValueError("Only the reviewed final approach (54–57 seconds) is allowed")
    start = min(range(len(rows)), key=lambda i: abs(rows[i]["t"] - from_time))
    end = min(range(len(rows)), key=lambda i: abs(rows[i]["t"] - to_time))
    names = [n for n in rows[0]["raw"] if n != "gripper"]
    path = [{n: rows[start]["raw"][n] for n in names}]
    for row in rows[end:start][::-1]:
        previous = path[-1]
        goal = {n: row["raw"][n] for n in names}
        steps = max(abs(goal[n] - previous[n]) for n in names)
        for i in range(1, steps + 1):
            path.append({n: round(previous[n] + (goal[n] - previous[n]) * i / steps) for n in names})
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-time", type=float, default=56.8)
    parser.add_argument("--to-time", type=float, default=55.0)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    directory = root / "run/teach_20261207_191708"
    meta = json.loads((directory / "meta.json").read_text())
    rows = [json.loads(line) for line in (directory / "trajectory.jsonl").read_text().splitlines()]
    if not meta["complete"] or any(row["outside_limits"] for row in rows):
        raise RuntimeError("Teaching incomplete or contains out-of-range points")
    cal = json.loads((root / "calibration/so101_5B61033325.json").read_text())
    if cal != meta["calibration"]:
        raise RuntimeError("Calibration changed since teaching")
    path = plan_segment(rows, args.from_time, args.to_time)
    for point in path:
        for n, p in point.items():
            if not cal[n]["range_min"] + 10 <= p <= cal[n]["range_max"] - 10:
                raise RuntimeError(f"Unsafe stored joint limit: {n}")
    report = {"from_time": args.from_time, "to_time": args.to_time,
              "start": path[0], "end": path[-1], "steps": len(path),
              "minimum_duration_s": len(path) * 0.05, "max_step_ticks": 1,
              "gripper_target_unchanged": True, "executed": False}
    print(json.dumps(report, indent=2), flush=True)
    if not args.execute:
        return
    from lerobot.robots.so_follower.config_so_follower import SOFollowerRobotConfig
    from lerobot.robots.so_follower.so_follower import SOFollower
    robot = SOFollower(SOFollowerRobotConfig(
        port="/dev/serial/by-id/usb-1a86_USB_Single_Serial_5B61033325-if00",
        id="so101_5B61033325", calibration_dir=root / "calibration", cameras={},
        disable_torque_on_disconnect=False,
    ))
    bus = robot.bus
    begun = False
    stop = root / "run/STOP"
    try:
        bus.connect()
        if stop.exists() or not bus.is_calibrated:
            raise RuntimeError("STOP or calibration mismatch")
        grip = json.loads((root / "run/gripper_close.json").read_text())
        if grip.get("result") != "resistance_detected_contact_unverified":
            raise RuntimeError("No recorded gripper contact")
        tightened = root / "run/gripper_tighten.json"
        if tightened.exists():
            grip = json.loads(tightened.read_text())
            if "error" in grip or grip.get("result") not in (
                "bounded_additional_closure_complete", "resistance_detected_contact_unverified"
            ):
                raise RuntimeError("Additional gripper closure did not complete")
        for n in bus.motors:
            if bus.read("Torque_Enable", n, normalize=False) != 1 or bus.read("Status", n, normalize=False):
                raise RuntimeError(f"Motor not ready: {n}")
        if bus.read("Goal_Position", "gripper", normalize=False) != grip["final_goal"]:
            raise RuntimeError("Gripper target changed")
        current = bus.sync_read("Present_Position", normalize=False)
        if any(abs(current[n] - path[0][n]) > 15 for n in path[0]):
            raise RuntimeError("Current pose differs from taught segment start")
        # Blend the small measured holding error to the first taught sample.
        first = path[0]
        count = max(abs(current[n] - first[n]) for n in first)
        lead = [{n: round(current[n] + (first[n] - current[n]) * i / count) for n in first}
                for i in range(1, count + 1)]
        for n in first:
            bus.write("Goal_Velocity", n, 30, normalize=False)
            bus.write("Acceleration", n, 5, normalize=False)
        begun = True
        report["motion_started"] = True
        report["samples"] = []
        for index, point in enumerate(lead + path):
            if stop.exists():
                raise RuntimeError("STOP file detected")
            actual = bus.sync_read("Present_Position", normalize=False)
            if any(abs(actual[n] - point[n]) > 35 for n in point):
                report["failed_target"] = point
                report["failed_actual"] = actual
                raise RuntimeError("Arm following error exceeded 35 ticks")
            if index % 10 == 0:
                faults = {n: bus.read("Status", n, normalize=False) for n in bus.motors}
                if any(faults.values()):
                    raise RuntimeError(f"Motor fault: {faults}")
            bus.sync_write("Goal_Position", point, normalize=False)
            time.sleep(0.05)
            wait_start = time.monotonic()
            while True:
                actual = bus.sync_read("Present_Position", normalize=False)
                error = {n: actual[n] - point[n] for n in point}
                if max(abs(v) for v in error.values()) <= 12:
                    break
                if stop.exists() or time.monotonic() - wait_start > 2 or max(abs(v) for v in error.values()) > 35:
                    report["failed_target"] = point
                    report["failed_actual"] = actual
                    raise RuntimeError(f"Joint did not settle: {error}")
                if any(bus.read("Status", n, normalize=False) for n in bus.motors):
                    raise RuntimeError("Motor fault while waiting for position")
                time.sleep(0.05)
            report["samples"].append({"index": index, "goal": point, "actual": actual})
        time.sleep(0.5)
        report.update(executed=True, after=bus.sync_read("Present_Position", normalize=False))
        print(json.dumps({k: v for k, v in report.items() if k != "samples"}, indent=2), flush=True)
    except BaseException as exc:
        report["error"] = str(exc)
        if begun and bus.is_connected:
            try:
                actual = bus.sync_read("Present_Position", normalize=False)
                bus.sync_write("Goal_Position", {n: actual[n] for n in path[0]}, normalize=False)
            except Exception as freeze_error:
                report["freeze_error"] = str(freeze_error)
        raise
    finally:
        if bus.is_connected:
            bus.disconnect(disable_torque=False)
        (root / "run" / f"reverse_{args.from_time}_{args.to_time}.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
