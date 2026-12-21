#!/usr/bin/env python3
"""查 rhino_wlan.sh 的 wpa_supplicant 启动逻辑与 STA 配置"""
import paramiko

HOST, USER, PASSWORD = "10.42.1.101", "agi", "1"

client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
client.connect(HOST, username=USER, password=PASSWORD, timeout=15)


def run(cmd, timeout=30):
    full = f"sudo -S -p '' bash -c {cmd!r}"
    stdin, stdout, stderr = client.exec_command(full, timeout=timeout)
    stdin.write(PASSWORD + "\n")
    stdin.flush()
    return stdout.read().decode(errors="replace").strip()


print("===== rhino_wlan.sh 中 wpa_supplicant 相关 =====")
print(run("grep -n -B3 -A8 'wpa_supplicant' /etc/systemd/rhino_wlan.sh | head -50"))

print("\n===== /data/wifi/wpa-sta.conf =====")
print(run("cat /data/wifi/wpa-sta.conf 2>/dev/null | grep -vE '^\\s*#'"))

print("\n===== rhino_wlan.sh 完整流程(后半) =====")
print(run("sed -n '100,200p' /etc/systemd/rhino_wlan.sh | grep -vE '^\\s*#|^\\s*$'"))

client.close()
