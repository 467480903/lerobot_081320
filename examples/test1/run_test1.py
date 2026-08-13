"""Demo: connect Test1Robot to the arm + camera simulators and run one observation.

Usage:
    # Terminal 1
    python examples/test1/arm_simulator.py
    # Terminal 2
    python examples/test1/camera_simulator.py
    # Terminal 3
    python examples/test1/run_test1.py
"""

from lerobot.cameras.tcp import TCPCameraConfig
from lerobot.robots import make_robot_from_config
from lerobot.robots.test1 import Test1RobotConfig


def main():
    config = Test1RobotConfig(
        cameras={
            "camera": TCPCameraConfig(
                host="127.0.0.1",
                port=9003,
                width=640,
                height=400,
                fps=30,
            ),
        },
    )
    robot = make_robot_from_config(config)
    print(f"[demo] created robot: {robot.name}")
    robot.connect()
    print(f"[demo] connected: {robot.is_connected}")

    obs = robot.get_observation()
    print("[demo] observation keys:", list(obs.keys()))
    for k, v in obs.items():
        if k.endswith(".pos"):
            print(f"  {k} = {v}")
        else:
            print(f"  {k}: shape={v.shape} dtype={v.dtype} min={v.min()} max={v.max()}")

    action = {f"joint_{i+1}.pos": 85.0 for i in range(6)}
    sent = robot.send_action(action)
    print(f"[demo] sent action, robot replied with: {sent}")

    robot.disconnect()
    print("[demo] done")


if __name__ == "__main__":
    main()
