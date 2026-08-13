lerobot-record \
  --robot.type=test1 \
  --robot.arm_host=10.42.1.101 \
  --robot.mirror_action_as_state=true \
  --teleop.type=test1 \
  --teleop.arm_host=10.42.1.101 \
  --robot.cameras='{
    global:  {type: tcp, host: 10.42.1.101, port: 9003, width: 640, height: 400, fps: 10},
    waist: {type: tcp, host: 10.42.1.101, port: 9004, width: 1280, height: 1056, fps: 10}
  }' \
  --dataset.repo_id=test/test1_G2_81 \
  --dataset.single_task="simulation" \
  --dataset.push_to_hub=false \
  --dataset.num_episodes=35 \
  --dataset.fps=10 \
  --display_data=true

