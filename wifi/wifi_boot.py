#!/usr/bin/env python3
"""验证机器是否在反复重启"""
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


print("===== journalctl 启动记录 (list-boots) =====")
print(run("journalctl --list-boots | tail -15"))

print("\n===== 当前 boot 与当前时间 =====")
print(run("uptime; date; cat /proc/uptime"))

print("\n===== 内核崩溃/OOM/panic 检查 =====")
print(run("journalctl --no-pager -p err -b | tail -15; dmesg | grep -iE 'oom|panic|oops|BUG' | tail -10"))

print("\n===== 上次关机记录 =====")
print(run("last -x reboot shutdown | head -10"))

client.close()
