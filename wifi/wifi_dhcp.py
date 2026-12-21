#!/usr/bin/env python3
"""检查 DHCP 与连接断开细节"""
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


print("===== DHCP 日志 =====")
print(run("journalctl --no-pager | grep -iE 'dhcp' | grep -iE 'wlan0|discover|offer|ack' | head -20"))

print("\n===== ip-config 阶段状态 =====")
print(run("journalctl -u NetworkManager --no-pager | grep -E 'wlan0.*(ip-config|IP Config|dhcp)' | head -15"))

print("\n===== 最近5分钟连接尝试 =====")
print(run("journalctl -u NetworkManager --no-pager --since '5 min ago' | grep -E 'wlan0' | tail -25"))

print("\n===== wpa_supplicant 最近事件 =====")
print(run("journalctl --no-pager --since '5 min ago' | grep wpa_supplicant | tail -20"))

client.close()
