"""Record manually guided joints after an operator has supported the arm.

No position targets are written. Torque is disabled and stays disabled.
Press Enter to finish; the operator must continue supporting the arm afterward.
"""

import json
import select
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from lerobot.robots.so_follower.config_so_follower import SOFollowerRobotConfig
from lerobot.robots.so_follower.so_follower import SOFollower


def main():
    root = Path(__file__).resolve().parent
    out = root / "run" / ("teach_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir()
    robot = SOFollower(SOFollowerRobotConfig(
        port="/dev/serial/by-id/usb-1a86_USB_Single_Serial_5B61033325-if00",
        id="so101_5B61033325", calibration_dir=root / "calibration", cameras={},
        disable_torque_on_disconnect=False,
    ))
    bus = robot.bus
    meta = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": "manual approach teaching; gripper stays open around bag at endpoint",
        "calibration": json.loads(robot.calibration_fpath.read_text()),
        "nominal_hz": 20, "complete": False, "torque_disabled": False,
        "position_commands_sent": False, "frames": 0,
    }
    try:
        bus.connect()
        if not bus.is_calibrated:
            raise RuntimeError("Calibration mismatch")
        meta["initial_raw"] = bus.sync_read("Present_Position", normalize=False)
        bus.disable_torque()
        torque = {n: bus.read("Torque_Enable", n, normalize=False) for n in bus.motors}
        if any(torque.values()):
            raise RuntimeError(f"Torque disable failed: {torque}")
        meta["torque_disabled"] = True
        (out / "meta.json").write_text(json.dumps(meta, indent=2))
        print(f"RECORDING: {out}\nAll six motors have torque OFF. Keep supporting the arm.", flush=True)
        start = time.monotonic()
        next_frame = start
        with (out / "trajectory.jsonl").open("x", buffering=1) as stream:
            while time.monotonic() - start < 300:
                if select.select([sys.stdin], [], [], 0)[0]:
                    if sys.stdin.readline() == "":
                        raise RuntimeError("Input closed; recording incomplete")
                    meta["complete"] = True
                    break
                position = bus.sync_read("Present_Position", normalize=False)
                outside = [n for n, p in position.items()
                           if not robot.calibration[n].range_min <= p <= robot.calibration[n].range_max]
                stream.write(json.dumps({"t": time.monotonic() - start,
                                         "raw": position, "outside_limits": outside}) + "\n")
                meta["frames"] += 1
                meta["final_raw"] = position
                if meta["frames"] % 100 == 0:
                    print(f"Recorded {meta['frames']} frames; outside limits: {outside}", flush=True)
                next_frame += 0.05
                now = time.monotonic()
                time.sleep(max(0, next_frame - now))
                if now - next_frame > 0.1:
                    next_frame = time.monotonic()
        if not meta["complete"]:
            meta["error"] = "Recording timed out after 300 seconds"
    except BaseException as exc:
        meta["error"] = str(exc)
        raise
    finally:
        if bus.is_connected:
            bus.disconnect(disable_torque=False)
        (out / "meta.json").write_text(json.dumps(meta, indent=2))
        print(f"Recording stopped. Continue supporting the arm. Metadata: {out / 'meta.json'}", flush=True)


if __name__ == "__main__":
    main()
