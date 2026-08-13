#!/bin/bash
# ACT 训练脚本 - G2 机器人 test1 数据集（低显存版本）
# 数据集: test/test1_multi_20260729_112718
# 5 episodes, 1800 frames, 8 joints (7 arm + 1 gripper), 2 cameras (front + global)
# GPU: 8GB (RTX 4060 Laptop)
# 优化: batch_size=2, dim_model=256, chunk_size=20, use_amp=true

cd /home/wxf/lerobot/lerobot

# 激活 conda 环境
source /home/wxf/miniconda3/etc/profile.d/conda.sh
conda activate lerobot0723

# 减少显存碎片
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True

# 训练
lerobot-train \
  --dataset.repo_id=test/test1_multi_20260729_112718 \
  --policy.type=act \
  --policy.repo_id=test/act_g2_test1 \
  --policy.push_to_hub=false \
  --output_dir=outputs/act_g2_test1 \
  --job_name=act_g2_test1 \
  --policy.device=cuda \
  --policy.dim_model=256 \
  --policy.dim_feedforward=1600 \
  --policy.n_encoder_layers=4 \
  --policy.n_decoder_layers=1 \
  --policy.chunk_size=20 \
  --policy.n_action_steps=20 \
  --policy.use_vae=true \
  --policy.use_amp=true \
  --batch_size=2 \
  --num_workers=2 \
  --log_freq=50 \
  --save_freq=5000 \
  --env_eval_freq=0 \
  --eval_steps=0 \
  --steps=20000 \
  --wandb.enable=false
