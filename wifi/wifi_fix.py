#!/usr/bin/env python3
"""修复: 清理 wpa_supplicant 冲突, 恢复 NetworkManager 对 wlan0 的管理

故障链:
  1. systemd 启动 wpa_supplicant.service (D-Bus 模式, NetworkManager 使用)
  2. rhino_wlan.sh 启动时 killall wpa_supplicant, 再启动自己的裸 wpa_supplicant
     (配置文件 /data/wifi/wpa-sta.conf 为空, 无有效网络)
  3. systemd 自动重启被杀的 wpa_supplicant -> 两个实例同时抢 wlan0
  4. NetworkManager 连接成功后被另一实例/killall 打断 (reason=3 本端发起)
  5. NM autoconnect 惩罚后放弃 -> wlan0 disconnected 不再重连

修复:
  a. 备份并修改 rhino_wlan.sh, 跳过 open_sta (交给 NetworkManager)
  b. 杀掉所有 wpa_supplicant, 让 systemd 只保留 D-Bus 实例
  c. 重启 NetworkManager 触发重连
"""
import sys
import time

import paramiko

HOST, USER, PASSWORD = "10.42.1.101", "agi", "1"

client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
client.connect(HOST, username=USER, password=PASSWORD, timeout=15)


def run(cmd, timeout=60):
    full = f"sudo -S -p '' bash -c {cmd!r}"
    stdin, stdout, stderr = client.exec_command(full, timeout=timeout)
    stdin.write(PASSWORD + "\n")
    stdin.flush()
    return stdout.read().decode(errors="replace").strip()


if "--check" in sys.argv:
    print("===== 当前 wpa_supplicant 进程 =====")
    print(run("ps aux | grep wpa_supplicant | grep -v grep"))
    print("\n===== wlan0 状态 =====")
    print(run("iw dev wlan0 link; nmcli -t -f STATE,CONNECTION device show wlan0"))
    client.close()
    sys.exit(0)

print("[1/5] 备份 rhino_wlan.sh ...")
print(run("cp /etc/systemd/rhino_wlan.sh /etc/systemd/rhino_wlan.sh.bak.$(date +%s) && ls -la /etc/systemd/rhino_wlan.sh.bak.* | tail -1"))

print("\n[2/5] 修改 rhino_wlan.sh: 跳过 open_sta ...")
# 把 open_sta 的调用点注释掉 (保留函数定义, 只跳过执行)
print(run("sed -i 's|^    open_sta \\$STA_CONFIG_FILE|    # open_sta \\$STA_CONFIG_FILE  # disabled: conflicts with NetworkManager|' /etc/systemd/rhino_wlan.sh && grep -n 'open_sta \\$STA_CONFIG_FILE\\|disabled: conflicts' /etc/systemd/rhino_wlan.sh"))

print("\n[3/5] 杀掉所有 wpa_supplicant, 恢复单一 D-Bus 实例 ...")
print(run("systemctl stop wpa_supplicant; pkill -x wpa_supplicant; sleep 2; systemctl start wpa_supplicant; sleep 2; ps aux | grep wpa_supplicant | grep -v grep"))

print("\n[4/5] 重启 NetworkManager 触发重连 ...")
print(run("systemctl restart NetworkManager; sleep 12"))

print("\n[5/5] 验证连接状态 ...")
print(run("nmcli -t -f STATE,CONNECTION device show wlan0; ip addr show wlan0 | grep 'inet '; iw dev wlan0 link | head -5"))

client.close()
print("\n=== 修复脚本执行完毕 ===")
