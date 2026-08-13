lerobot-rollout \
  --policy.path=/home/wxf/lerobot/lerobot/mbu0731/ \
  --robot.type=test1 \
  --robot.arm_host=10.42.1.101 \
  --robot.mirror_action_as_state=true \
  --robot.cameras='{
    global: {type: tcp, host: 10.42.1.101, port: 9003, width: 640, height: 400, fps: 10},
    waist:  {type: tcp, host: 10.42.1.101, port: 9004, width: 1280, height: 1056, fps: 10}
  }' \
  --task="simulation" \
  --duration=30 \
  --fps=10
