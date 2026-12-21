#!/usr/bin/env python3
"""软恢复射频: nmcli radio off/on + rfkill 循环"""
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


print("[1/3] nmcli radio wifi off ...")
print(run("nmcli radio wifi off 2>&1; sleep 3; nmcli radio wifi 2>&1"))

print("\n[2/3] rfkill block/unblock 循环 ...")
print(run("rfkill block wifi; sleep 2; rfkill unblock wifi; sleep 3; rfkill list wifi"))

print("\n[3/3] nmcli radio wifi on 并扫描 ...")
print(run("nmcli radio wifi on 2>&1; sleep 5; nmcli dev wifi rescan ifname wlan0 2>&1; sleep 10; nmcli dev wifi list ifname wlan0 2>&1 | head -8; iw dev wlan0 info | grep txpower"))

client.close()
print("\n=== 软恢复执行完毕 ===")
