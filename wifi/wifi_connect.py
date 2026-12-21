#!/usr/bin/env python3
"""直接激活已保存的 WiFi 连接并诊断扫描为空的原因"""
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


print("===== wlan0 射频状态 =====")
print(run("iw dev wlan0 info | grep -E 'type|txpower|channel'"))

print("\n===== 触发扫描并等待 12 秒 =====")
print(run("nmcli dev wifi rescan ifname wlan0 2>&1; sleep 12; nmcli dev wifi list ifname wlan0 2>&1"))

print("\n===== iw 原生扫描结果 =====")
print(run("iw dev wlan0 scan 2>&1 | grep -E '^BSS|SSID:' | head -20"))

print("\n===== 直接激活 Minth-Robot =====")
print(run("nmcli connection up 'Minth-Robot' 2>&1"))
time.sleep(8)
print(run("nmcli -t -f STATE,CONNECTION device show wlan0; ip addr show wlan0 | grep 'inet '"))

print("\n===== 最近 NM 日志 =====")
print(run("journalctl -u NetworkManager --no-pager --since '2 min ago' | tail -15"))

client.close()
