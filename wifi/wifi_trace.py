#!/usr/bin/env python3
"""追查 wlan0 从连接成功到失效的过程"""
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


print("===== NetworkManager 完整历史（wlan0 状态变化）=====")
print(run("journalctl -u NetworkManager --no-pager | grep -E 'wlan0.*(state change|Activation|disconnect|failed)' | head -40"))

print("\n===== 内核 40s 后 wlan 断开相关日志 =====")
print(run("dmesg | grep -E 'wlan:' | awk -F']' '$1+0 > 40' | grep -viE 'shadow_register|hif_|target' | head -40"))

print("\n===== 断开原因 (reason code) =====")
print(run("journalctl --no-pager | grep -iE 'deauth|disassoc|reason=' | head -15"))

client.close()
