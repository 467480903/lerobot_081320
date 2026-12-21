#!/usr/bin/env python3
"""追查成功连接后断开的原因及自动重连停止的原因"""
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


print("===== 21:58:44 成功连接后的所有 wlan0 日志 =====")
print(run("journalctl -u NetworkManager --no-pager --since '21:58:44' | grep -E 'wlan0|dhcp' | head -40"))

print("\n===== 21:58:44 后 wpa_supplicant/内核断开事件 =====")
print(run("journalctl --no-pager --since '21:58:44' | grep -iE 'wpa_supplicant|deauth|disconnect|beacon' | grep -v 'scan trigger' | head -20"))

print("\n===== NM autoconnect 状态 =====")
print(run("nmcli -f GENERAL.STATE,GENERAL.CONNECTION device show wlan0; nmcli -f connection.autoconnect,connection.autoconnect-retries-isomorphic connection show 'Minth-Robot' 2>/dev/null"))

client.close()
