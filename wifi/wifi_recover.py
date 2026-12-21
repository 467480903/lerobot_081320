#!/usr/bin/env python3
"""临时恢复: 清理 wpa_supplicant 冲突实例并触发重连 (不修改系统脚本)

注意: 下次重启后 rhino_wlan.sh 会再次引入冲突, 届时需重跑本脚本
"""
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


print("[1/4] 当前冲突实例 ...")
print(run("ps aux | grep wpa_supplicant | grep -v grep || echo '(仅剩1个或无)'"))

print("\n[2/4] 杀掉全部 wpa_supplicant, systemd 自动拉起 D-Bus 实例 ...")
print(run("systemctl stop wpa_supplicant; pkill -x wpa_supplicant; sleep 2; systemctl start wpa_supplicant; sleep 2; ps aux | grep wpa_supplicant | grep -v grep"))

print("\n[3/4] 触发 NetworkManager 对 wlan0 重连 ...")
print(run("nmcli device disconnect wlan0 2>/dev/null; sleep 1; nmcli device wifi list 2>&1 | head -8; nmcli device connect wlan0 2>&1"))

print("\n[4/4] 等待并验证连接 (15秒) ...")
time.sleep(15)
print(run("nmcli -t -f STATE,CONNECTION device show wlan0; ip addr show wlan0 | grep 'inet '; iw dev wlan0 link | head -4"))

client.close()
print("\n=== 临时恢复执行完毕 ===")
