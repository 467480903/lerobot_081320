#!/usr/bin/env python3
"""追查谁在反复重启 NetworkManager/wpa_supplicant"""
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


print("===== NetworkManager 服务启停记录 =====")
print(run("journalctl -u NetworkManager --no-pager | grep -E 'Started|Stopped|Stopping|Starting|Deactivated|Main PID' | head -20"))

print("\n===== NM 进程切换时刻 =====")
print(run("journalctl -u NetworkManager --no-pager | grep -oE 'NetworkManager\\[[0-9]+\\]' | uniq -c"))

print("\n===== wpa_supplicant 进程切换时刻 =====")
print(run("journalctl --no-pager | grep -oE 'wpa_supplicant\\[[0-9]+\\]' | uniq -c | head"))

print("\n===== 谁在杀/启动 NM (audit/服务) =====")
print(run("journalctl --no-pager | grep -iE 'systemd.*networkmanager|systemd.*wpa' | head -20"))

print("\n===== 所有网卡看护类自定义服务 =====")
print(run("systemctl list-units --type=service --state=running | grep -viE 'systemd|dbus|ssh|journal|login|network$|NetworkManager'"))

client.close()
