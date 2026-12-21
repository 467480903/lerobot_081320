#!/usr/bin/env python3
"""验证多 wpa_supplicant 实例冲突与当前 wlan0 状态"""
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


print("===== wpa_supplicant 全部进程及启动参数 =====")
print(run("ps aux | grep wpa_supplicant | grep -v grep"))

print("\n===== 各进程的父进程 =====")
print(run("for p in $(pgrep wpa_supplicant); do echo \"PID $p 父进程: $(ps -o ppid=,cmd= -p $(ps -o ppid= -p $p | tr -d ' ') | head -1)\"; done"))

print("\n===== wlan0 当前实时状态 =====")
print(run("iw dev wlan0 link; ip addr show wlan0 | grep inet"))

print("\n===== NetworkManager 当前认为的状态 =====")
print(run("nmcli device show wlan0 | grep -E 'STATE|CONNECTION|IP4'"))

client.close()
