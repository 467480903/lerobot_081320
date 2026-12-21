"""Capture the two task cameras and inspect SO-101 registers without motor writes.

Run from the repository root with the existing environment:
PYTHONNOUSERSITE=1 UV_CACHE_DIR=/tmp/lerobot-uv-cache uv run --no-project \
    /home/wxf/miniconda3/envs/lerobot0723/bin/python 1207/inspect_hardware.py
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import cv2
import scservo_sdk as scs

OUT = Path(__file__).resolve().parent / "run"
PORT = "/dev/serial/by-id/usb-1a86_USB_Single_Serial_5B61033325-if00"
CAMERAS = {
    "global": "/dev/v4l/by-id/usb-DE475C4A_P050303_SN0002_2K_USB_Camera_DE475C4A_P050303_SN0002-video-index0",
    "wrist": "/dev/v4l/by-id/usb-Sonix_Technology_Co.__Ltd._USB2.0_CAM1_USB2.0_CAM1-video-index0",
}
NAMES = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"]
# Register addresses from src/lerobot/motors/feetech/tables.py.
REGISTERS = {
    "range_min": (9, 2),
    "range_max": (11, 2),
    "homing_offset": (31, 2),
    "torque_enabled": (40, 1),
    "position": (56, 2),
    "voltage_raw": (62, 1),
    "temperature": (63, 1),
    "status": (65, 1),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calibration", type=Path, help="Check a specific saved calibration file")
    parser.add_argument("--output", type=Path, default=OUT, help="Directory for captured images and report")
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    result = {"timestamp": datetime.now(timezone.utc).isoformat(), "motor_writes": False, "cameras": {}}
    for name, device in CAMERAS.items():
        cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
        try:
            if not cap.isOpened():
                raise RuntimeError(f"Cannot open {device}")
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            for _ in range(15):
                ok, frame = cap.read()
                if not ok:
                    raise RuntimeError(f"Cannot read {device}")
            path = output / f"{name}.jpg"
            if not cv2.imwrite(str(path), frame):
                raise RuntimeError(f"Cannot save {path}")
            result["cameras"][name] = {"device": device, "image": str(path)}
        finally:
            cap.release()

    port = scs.PortHandler(PORT)
    packet = scs.PacketHandler(0)
    if not port.openPort():
        raise RuntimeError(f"Cannot open {PORT}")
    motors = {}
    try:
        for mid, name in enumerate(NAMES, 1):
            model, comm, error = packet.ping(port, mid)
            if comm != scs.COMM_SUCCESS or error or model != 777:
                raise RuntimeError(f"Unexpected motor response: {mid=}, {model=}, {comm=}, {error=}")
            row = {"id": mid, "model": model}
            for field, (address, size) in REGISTERS.items():
                read = packet.read1ByteTxRx if size == 1 else packet.read2ByteTxRx
                value, comm, error = read(port, mid, address)
                if comm != scs.COMM_SUCCESS or error:
                    raise RuntimeError(f"Read failed: {mid=}, {field=}, {comm=}, {error=}")
                if field == "homing_offset" and value & (1 << 11):
                    value = -(value & ((1 << 11) - 1))
                row[field] = value
            row["within_stored_limits"] = row["range_min"] <= row["position"] <= row["range_max"]
            motors[name] = row
    finally:
        # Close the serial port directly: do not enable OR disable motor torque.
        port.closePort()

    result["motors"] = motors
    result["matching_calibration_files"] = []
    directory = Path.home() / ".cache/huggingface/lerobot/calibration/robots/so_follower"
    fields = ["id", "homing_offset", "range_min", "range_max"]
    candidates = [args.calibration] if args.calibration else sorted(directory.glob("*.json"))
    for path in candidates:
        saved = json.loads(path.read_text())
        if all(saved.get(name, {}).get(field) == motors[name][field] for name in NAMES for field in fields):
            result["matching_calibration_files"].append(str(path))
    result["joints_outside_stored_limits"] = [
        name for name, row in motors.items() if not row["within_stored_limits"]
    ]
    # Matching joint calibration alone does not establish a collision-free grasp path.
    result["motion_authorized_by_this_check"] = False
    result["grasp_executed"] = False
    (output / "inspection.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
